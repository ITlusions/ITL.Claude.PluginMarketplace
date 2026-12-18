---
name: pulumi-kind-lifecycle
description: Pulumi (Python) lifecycle for local kind clusters with Cilium, cert-manager and a Cilium ClusterMesh, including the preview, up and destroy order, stuck Helm uninstall recovery and state fixes, plus design best practices. Use for pulumi up, preview or destroy on kind stacks, Helm release problems with Cilium, or tearing down a local mesh.
---

# Pulumi kind lifecycle

Use this skill for anything involving Pulumi, kind, Helm (Cilium, cert-manager) and the ClusterMesh.

## Repositories and stacks

- `ITL.Pulumi.Iac/itl-platform-kind`: project `itl-iac-platform-kind`. Creates the kind clusters with a `command:local:Command` resource (`kind-cluster`). Destroying a stack here deletes the cluster.
- `ITL.Pulumi.Iac/itl-core`: project `itl-iac-core`. Installs Cilium, cert-manager and the Keycloak tenant on a cluster. Reads the platform stack through a `StackReference` (`itl-iac-platform-kind`).
- Mesh stacks: `high-secure-management-mgmt` (mesh id 5), `identity-keycloak` (6), `workload-website` (3), `connectivity-hub` (7). Other stacks (`corp-app`, `online-app`, ...) have no mesh.
- Kubeconfig context per cluster: `kind-itl-<stack>`.

## Session setup (every session)

Run Pulumi and Helm from PowerShell, not the Bash tool. Set these variables first:

```powershell
$h = "$env:USERPROFILE\.itl-helm"
$env:HELM_CACHE_HOME = $h
$env:HELM_CONFIG_HOME = $h
$env:HELM_DATA_HOME = $h
$env:HELM_REPOSITORY_CACHE = "$h\repository"
$env:HELM_REPOSITORY_CONFIG = "$h\repositories.yaml"
$env:PULUMI_CONFIG_PASSPHRASE_FILE = "$env:USERPROFILE\.pulumi-itl-kind-passphrase"
```

Without the Helm variables the chart lookup fails with `no cached repo found` (it points to `istio-index.yaml`). Never print the contents of the passphrase file.

## Workflow order

1. `pulumi stack select <stack>`, then always `pulumi preview --diff` first.
2. Run `pulumi up --yes --skip-preview` only after a clean preview. Apply the four mesh stacks one at a time and check each one.
3. After a Cilium values change, restart the DaemonSet explicitly. A changed config map is not always picked up by the agents: `kubectl --context <ctx> -n kube-system rollout restart ds/cilium`.
4. Verify with `cilium-dbg status` in an agent pod. Expect `ClusterMesh: 3/3 remote clusters ready`.

Destroy order: itl-core stacks first (the Helm releases), then itl-platform-kind (the clusters). The reverse does not work, because the platform stacks are the source of the kubeconfig.

## Cilium settings in effect

- `clustermesh.apiserver.service`: NodePort 32379 on the control-plane IP.
- `clustermesh.apiserver.tls.auto.method: certmanager`, with `certManagerIssuerRef` pointing to the ClusterIssuer `itl-mesh-ca-issuer`.
- `clustermesh.apiserver.tls.auto.server.extraIpAddresses`: the cluster's own node IP. Without it in the server certificate SAN, the remote etcd handshake fails with `tls: bad certificate`.
- No per-remote TLS values: all members share the workload CA (`itl-mesh-ca`). The `clusters[].tls` values are deprecated when the CA is shared.
- `encryption: {enabled: true, type: wireguard}` is on. Node encryption is off. Verify with `cilium-dbg status` showing `Encryption: Wireguard`.
- Remote clusters identify each other with the label `io.cilium.k8s.policy.cluster=<clustername>`. Use that label in CCNPs.

## Destroy: Helm release stuck in uninstalling (known issue)

Symptom: `failed to delete release: cilium-<hash>` or `Resources: 2 errored`. Cause: Pulumi deletes the Gateway API CRDs while the Cilium release is still uninstalling. The release stays in status `uninstalling` with no history.

Recovery, in this order:
1. Check the state: `helm list -A --kube-context <ctx> --uninstalling --failed --pending`.
2. Uninstall the release directly: `helm uninstall <release> -n kube-system --kube-context <ctx> --no-hooks --timeout 120s`. Only do this when the release is in `uninstalling`.
3. Remove the Pulumi state item, and only once the release is gone: `pulumi state delete --force <urn> --yes`, with the URN `urn:pulumi:<stack>::itl-iac-core::kubernetes:helm.sh/v3:Release::cilium`.
4. Retry the destroy, then destroy the platform stack.

Do not remove state items while the release still exists. That leaves resources behind.

## Confirm before a destroy

- Always show `pulumi destroy --preview-only` first.
- For a database, PVC or CNPG cluster (for example the Keycloak DB on identity): ask for confirmation and offer a backup, even in a test environment.
- When destroying clusters, state which clusters are removed and which stay. Other kind clusters (`kind get clusters`) stay unless the user names them.

## Common mistakes

- `pulumi config set` with a value that starts with `-----BEGIN` or `-`: use `--` before the key.
- Config keys with two colons (`meshTls:<cluster>:<field>`) are invalid. Use `meshTls:<cluster>-<field>`.
- `helm list --all` does not exist in this Helm version. Use `--uninstalling --failed --pending`.
- `helm show values` and `helm template` fail without the Helm variables above.
- A preview with one update per stack is the expected change. More than one update, or any delete, is a signal to stop and investigate.

## Best practices and design

General guidelines for Pulumi programs that manage kind clusters and Helm releases. They apply beyond this specific ITL setup.

### Layer separation

- **One stack per layer, one project per responsibility.** The cluster (platform) changes rarely. The add-ons (core) change often. Separate stacks keep a small Helm change away from the cluster.
- **Depend through `StackReference`, not shared state.** The core stack reads only the outputs it needs (kubeconfig, cluster name).
- **No Helm charts or manifests in the Pulumi repo** when they also live in a GitOps or chart repo. Pulumi manages the releases; the chart source lives elsewhere.

### Ordering and dependencies

- Set explicit `depends_on` on any release that needs CRDs or webhooks from another release (for example cert-manager before the ClusterIssuer, Gateway API CRDs before Cilium).
- Think about the **delete order**, which is the reverse of the create order. A CRD that disappears while a release is still running blocks the uninstall.
- Use `pulumi.ResourceOptions(delete_before_replace=True)` only when you know why. For Helm releases with CRDs the default is usually the safest choice.

### Helm releases

- **Pin the chart version** (`version=...`) and the repository. Never use "latest" without a version.
- **Keep values in code, not in manual `helm upgrade` runs.** The Pulumi state is the single source of truth.
- **Set an explicit timeout.** On a slow cluster, a short timeout is the most common cause of a failing release.
- **Verify after `up`**, not only that Pulumi reports success. A release can show `deployed` while the agents are not healthy (see the WireGuard config-map drift).

### Configuration and secrets

- **Use `pulumi.Config()` with a namespace** (the project name or a fixed prefix). Keys containing a colon do not get the project prefix.
- **Store secrets as Pulumi secrets** (`require_secret`), never as plain text in a values file or commit.
- **Keep the passphrase file outside the repo**, and reference it through `PULUMI_CONFIG_PASSPHRASE_FILE` instead of inlining it.
- **Do not put private keys in Pulumi state** if the cluster also holds them. Let cert-manager issue them and keep only the public CA in state.

### Stack design

- **One stack per environment and per cluster.** Names like `<role>-<name>` make the intent visible.
- **Feature flags per stack** (for example `meshEnabled`) instead of separate code paths. The code stays one piece.
- **Two phases for a new cluster**: first the cluster and the base add-ons (CNI, CRDs), then the dependent layer (mesh, ingress). This prevents missing CRDs on the first run.

### Destroy and cleanup

- **Always run `preview-only` first** and read the list of deletes before you confirm.
- **Destroy in dependency order**, not both stacks at once.
- **Choose deliberately between `destroy` and `stack rm`.** `destroy` removes resources. `stack rm` removes only the state reference.
- **Plan for stuck resources.** A teardown script with a preflight check (releases in `uninstalling` or `failed`) avoids the manual recovery described above.

### Safety and testability

- **Treat the dry run as the default.** Use `preview` in CI for every change, and run `up` only with approval.
- **Data-deleting steps require confirmation**: databases, PVCs and CNPG clusters. A backup is part of the procedure, not an option.
- **Test policies separately** in a test namespace before applying them to a production cluster. An overly broad CCNP can cut off a whole namespace.
- **Validate with a server-side dry run** (`kubectl apply --dry-run=server`) before applying any manifest that sits outside Pulumi.

### Documentation

- Record which clusters belong to each stack, their mesh ids, and which policies exist. This prevents a new team member from destroying the wrong stack.
- Record exceptions and manual interventions in the repo, not only in chat. That makes a later repeat possible.

## References

- `references/resource-mapping.md`: a generic template that maps a cloud hierarchy (management groups, subscriptions, resource groups) to local kind clusters and Pulumi resources, with a naming pattern, a design checklist and common gaps.

## Operating rules

- Do not run `pulumi destroy` without a preview and confirmation.
- Do not run manual `helm upgrade` on a stack that Pulumi manages. Change the values in Pulumi and run `pulumi up`.
- Do not edit state (`pulumi state delete`) outside the recovery pattern above.
- Never print secrets, private keys or passphrases.
