---
name: kubernetes-security
description: Kubernetes security best practices for workloads, RBAC, service accounts, secrets, network policy, admission control, supply chain, API server hardening and audit logging. Use when writing or reviewing Kubernetes manifests or Helm charts, designing RBAC or service accounts, setting up GitOps (Argo CD) or automation that talks to the API, handling secrets in a cluster, choosing network policies, enabling audit logging, or hardening a cluster such as a kind or production cluster. Companion to `advanced-secure-programming` (protocol and design level) and `python-app-guidelines` (line-level hygiene).
---

# Kubernetes Security

## Purpose

Practical, defaults-first guidance for securing Kubernetes clusters and the workloads on them.
The goal is that the secure choice is the default in a manifest, and that a mistake shows up
in review or admission, not in an incident. Each section states the rule, why it matters, and
how to apply it. Prefer the rule over a one-off fix.

## Workload hardening (securityContext)

Apply to every pod, including one-off Jobs and hook Jobs:

- `runAsNonRoot: true` and an explicit numeric `runAsUser`.
- `allowPrivilegeEscalation: false`.
- `capabilities: { drop: ["ALL"] }`. Add back a single capability only with a written reason.
- `readOnlyRootFilesystem: true`. If the app needs a writable path, mount an `emptyDir` on that
  path only.
- `seccompProfile: { type: RuntimeDefault }` at pod or container level.
- No `privileged: true`, no `hostNetwork`, `hostPID`, `hostIPC`, and no `hostPath` mounts
  unless the workload is a node-level agent and the reason is documented.
- Pin images by digest (`image@sha256:...`) or at least an exact tag. Never `:latest`.
- Set resource `requests` and `limits` (memory at minimum), so one workload cannot starve the node.
- Set `automountServiceAccountToken: false` on the pod spec when the workload does not call the
  Kubernetes API. Default-mounted tokens are a common escalation path after a container compromise.

Pod Security Standards: enforce `restricted` on application namespaces, `baseline` at most on
system namespaces that need it. Use the namespace labels
`pod-security.kubernetes.io/enforce` (and `warn`/`audit` while migrating).

## Service accounts and RBAC

- **One ServiceAccount per workload.** Never reuse `default`, and never share a ServiceAccount
  between unrelated components.
- **Least privilege by verb, resource, and namespace.** Prefer a `Role` (namespaced) over a
  `ClusterRole`. Use a `ClusterRole` only when the same permission is needed in many namespaces,
  and bind it with a `RoleBinding` where possible to limit the scope.
- **No wildcards** in `verbs`, `resources`, or `apiGroups` outside documented cluster-admin bindings.
- **Avoid `cluster-admin`** for anything automated. If a controller needs broad rights, write the
  exact list of verbs and resources it uses, and review that list.
- **Dangerous permissions to flag in review:** `create` on `pods/exec`, `pods/attach`,
  `pods/portforward`; `get`/`list` on `secrets` cluster-wide; `create` on `rolebindings` or
  `clusterrolebindings` (lets the holder grant themselves rights); `impersonate`; `escalate`
  and `bind` verbs; write access to `nodes` or `mutatingwebhookconfigurations`.
- **Check effective rights** before you trust a manifest: `kubectl auth can-i --list --as=system:serviceaccount:<ns>:<sa>`.

## Human vs machine identity

- Automation never uses a human admin account. A human admin user, or a bootstrap admin
  password, must not appear in a Job, a CI variable, or a container's env.
- Give each machine caller its own identity: a ServiceAccount for in-cluster API calls, or a
  confidential OAuth2 client with `client_credentials` for calls to an identity provider.
- The machine identity gets only the roles its single task needs. If it needs a role that
  allows granting roles to itself (for example `manage-users` in Keycloak), treat that as a
  privilege boundary and document the reason.
- Prefer short-lived credentials (token exchange, projected service-account tokens with
  `expirationSeconds`) over long-lived static secrets.

## Secrets

- **Never put a secret in a command line, an env var that gets logged, a Helm value in plain
  text in git, or a container image.** Command lines are recorded in kubectl history, container
  logs, and sometimes CI logs. Pass secrets via `secretKeyRef` or a mounted file.
- **Do not log request or response bodies** from code that handles credentials. Log the
  exception type, not the payload. A `HTTP 400` log line is fine. A printed request body is not.
- **Generate and store secrets outside git**, then sync them into the cluster. The pattern used
  here is External Secrets Operator with a `ClusterSecretStore` backed by a password manager, and
  a generator (`Password`) for values that need no human input.
- **Rotate after exposure.** If a secret appeared in logs, history, a chat, or a commit, rotate it.
  Deleting the log line is not rotation.
- **Encrypt etcd at rest** (`EncryptionConfiguration` with `aescbc` or KMS). Without it, anyone
  who reads etcd reads every Secret.
- **Mount secrets as files when the app supports it**, so they do not show up in `kubectl describe`
  or `/proc/*/environ`.

## Network policy

- Start every application namespace with a **default-deny** ingress and egress `NetworkPolicy`,
  then allow the specific flows. A CNI that ignores NetworkPolicy gives no protection, so verify
  the CNI enforces it.
- Allow ingress only from the namespace of the gateway or ingress controller, and only on the
  container port.
- Allow egress only to the services the workload calls, including DNS (port 53 to kube-dns).
- Test a policy by trying the forbidden flow, not only the allowed one.

## Admission control and policy

- Enforce policy at admission, not in review alone. Use Pod Security admission for the basics,
  and a policy engine (Kyverno, Gatekeeper, or ValidatingAdmissionPolicy) for the rest:
  no privileged pods, required labels, image registry allow-list, no `latest` tag, required
  resource limits.
- Scan manifests before they reach the cluster: `kubeconform` for schema, `kubescape` or `trivy
  config` for misconfigurations. Run them locally before a push, not only in CI.
- Validate webhook `failurePolicy`. `Fail` is the secure default for policy webhooks. If a controller
  such as Istio rewrites `failurePolicy` or `caBundle`, that is drift to review, not ignore.

## Supply chain

- Pin third-party GitHub Actions and images by SHA or digest. Renovate or Dependabot updates them.
- Verify image signatures or provenance (cosign or Sigstore) where the registry supports it.
- Helm charts from outside the org: pin the version, and vendor or review the templates before use.
- Keep every library, chart, and image version update in its own commit, separate from code
  adaptation, so a rollback is one revert.

## API server and cluster hardening

- **OIDC for humans.** Configure `--oidc-issuer-url`, `--oidc-client-id`, `--oidc-groups-claim`,
  and `--oidc-username-claim`. The groups claim must be a top-level claim (a client-role mapper
  that writes `groups`), because the API server cannot read nested `resource_access` claims.
- **Disable anonymous auth** (`--anonymous-auth=false`) unless a probe requires it.
- **Enable audit logging** with a policy:
  - `Metadata` level for `secrets` (who read or changed a secret, never its content).
  - `None` for high-volume noise such as `events`.
  - `Metadata` or `Request` for RBAC and auth changes.
  - Keep logs on the host or ship them off-cluster, and set a retention (`--audit-log-maxage`).
- Keep the kind or dev cluster close to production: the same OIDC and audit settings, so
  problems show up before production.

## Argo CD and GitOps

- Argo CD reads from git only. No secret values in git; use External Secrets or sealed secrets.
- Use `ignoreDifferences` only for fields a controller legitimately changes (such as `caBundle`
  on webhook configs), and scope it to the exact JSON path. Do not hide drift in general.
- Hook Jobs (`PostSync`) should use `hook-delete-policy: BeforeHookCreation` and a bounded
  `backoffLimit`. A stuck hook blocks the whole sync; check for finalizers before deleting one.

## Ingress and TLS

- Terminate TLS at the gateway, use a certificate per hostname (or a SAN certificate covering
  them all), and redirect HTTP to HTTPS.
- Do not expose an identity provider or admin UI without authentication in front of it.
  Check that the route really reaches the intended backend, not a neighbour.

## Audit and detection

- Keep an audit trail for: secret reads, RBAC changes, admin-API calls, and identity-provider
  admin events (enable Keycloak `eventsEnabled` and `adminEventsEnabled`).
- Test the audit trail: after a deliberate test (read a secret, change a role), confirm the
  event appears in the log.

## Review checklist

Use this list when reviewing a manifest or chart:

1. Does every pod have a `securityContext` with `runAsNonRoot`, `drop: ALL`, `seccompProfile`, and
   `allowPrivilegeEscalation: false`?
2. Is `automountServiceAccountToken: false` set when the workload does not call the API?
3. Does the workload have its own ServiceAccount, and does the RBAC match its exact needs?
4. Is any secret passed in an argument, a plain env value, or a git file?
5. Is the image pinned by digest or exact tag, and from an allowed registry?
6. Is there a default-deny NetworkPolicy plus the specific allow rules?
7. Are requests and limits set?
8. Does the change add a wildcard, a `cluster-admin` binding, or a privileged flag?
9. Can the new identity grant itself more rights? If yes, document the reason or remove the right.
10. Will the change show up in the audit log?

## Anti-patterns seen in practice

- A hook Job that uses an admin user's password from a Secret, instead of its own confidential client.
- A test pod started with a password on the command line (it ends up in the logs).
- A Keycloak client CR expected to grant service-account roles; the role grant must be done by a
  bootstrap step with a permission to grant it, not by a field that only exists in status.
- Istio or another controller rewriting a webhook `failurePolicy` from `Fail` to `Ignore`: the
  drift hides a disabled policy check.
- Default ServiceAccount tokens mounted into pods that never call the API.
