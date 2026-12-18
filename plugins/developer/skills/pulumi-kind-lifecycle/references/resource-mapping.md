# Resource mapping: cloud hierarchy to Pulumi and Kubernetes

A generic reference for mapping a cloud hierarchy (management groups, subscriptions, resource groups) to the resources a Pulumi program creates on a local kind cluster and in the cloud. Use it as a template: fill in the tables for your own tenant, then keep the tables next to the Pulumi code.

## 1. Hierarchy levels

| Cloud concept | Local kind equivalent | Pulumi implementation |
|---|---|---|
| Tenant or root | Not represented | Project-level configuration |
| Management group | A folder or grouping key in your layout file | Grouping key, not a Pulumi resource |
| Subscription | A kind cluster (the isolation boundary) | One stack per cluster |
| Resource group | The cluster itself, or a namespace inside it | Logical name in the resource URN |
| Resource | Kubernetes object or Helm release | Pulumi resource from the Kubernetes provider |

Management groups and subscriptions are often only a naming and policy boundary. On kind they have no direct equivalent, so keep them in your layout file and in the naming rules.

## 2. Naming pattern

Pick one pattern and apply it everywhere. A workable default:

| Concept | Pattern | Example |
|---|---|---|
| Group | key in the layout file | `platform` |
| Zone | key in the layout file | `edge` |
| Cluster | `name` under a zone | `ingress` |
| Stack | `<zone>-<cluster>` | `edge-ingress` |
| Kind cluster | `<prefix>-<stack>` | `dev-edge-ingress` |
| Project | `<org>-<layer>`, fixed once stacks exist | `acme-core` |
| Cloud resource group | `rg-<workload>-<env>-<region>-<instance>` | `rg-edge-dev-weu-001` |
| Logical name in code | `<type>-<zone>-<cluster>` | `rg-edge-ingress` |

Rules that hold for any pattern:
- The layout file is the single source of truth for zone and cluster names. Do not type them again in code.
- Names are lowercase with hyphens only.
- Renaming a stack, project or deployed resource either replaces it or creates a new URN. Plan the rename or use aliases.

## 3. Pulumi resource types

| Purpose | Pulumi resource type | Notes |
|---|---|---|
| Create a local kind cluster | `command:local:Command` | Create and delete commands. Destroying the stack deletes the cluster |
| Export a kubeconfig for other stacks | `command:local:Command` or an output | Consumers read it with `StackReference` |
| Cloud resource group | `azure-native:resources:ResourceGroup` | Verify the provider token against a live stack before use |
| Helm release | `kubernetes:helm.sh/v3:Release` | Pin the chart version and repository |
| Certificate issuer | `kubernetes:cert-manager.io/v1:ClusterIssuer` | Often one bootstrap issuer and one for the shared CA |
| CRDs | `kubernetes:apiextensions.k8s.io/v1:CustomResourceDefinition` | Apply before any consumer; delete after them |
| Cross-stack reference | `pulumi.StackReference` | Reads outputs only, never shared state |

## 4. Resources created outside Pulumi

Document these even when Pulumi does not create them, so the design stays complete.

| Resource | Kind | Role | Typical manager |
|---|---|---|---|
| Workload or mesh CA | `kubernetes.io/tls` Secret | Shared trust anchor | Imported, or issued by cert-manager |
| Root CA | Not in any cluster | Offline, public certificate only | Offline ceremony |
| Network policy | `CiliumClusterwideNetworkPolicy` or `CiliumNetworkPolicy` | Restricts traffic | Applied by GitOps or Helm, not by ad-hoc `kubectl` |
| Service export annotation | `service.cilium.io/shared`, `service.cilium.io/global` | Controls cross-cluster export | Helm chart or manifest |
| Database cluster | Operator custom resource (for example CloudNativePG) | Stateful data with PVCs | Operator |
| Application sync | `argoproj.io/v1alpha1` `Application` | Continuous delivery per cluster | GitOps repository |

## 5. Design checklist

Before you add a stack, answer these:
1. Which group, zone and cluster does it belong to, and what is its logical name?
2. Which other stacks does it read with `StackReference`, and which outputs?
3. Which resources does it create, and which of them are stateful (databases, PVCs, certificates)?
4. Which policies and exports apply, and where are they defined: Pulumi, Helm or GitOps?
5. What is the delete order, and does a CRD or webhook need to outlive a release?
6. What does a teardown need, and is a preflight check possible?

## 6. Common gaps

- **Mesh or network identifiers kept outside the layout file.** Put them in the layout file, or the single source of truth is split.
- **Policies applied with ad-hoc commands.** A chart upgrade can overwrite them. Move them into the chart or GitOps repository.
- **Stacks that outlive their cluster.** After a zone is removed from the layout, its stacks remain until you remove them. List stacks against clusters regularly.
- **Unverified provider tokens.** Check the token against a live stack before you build on it.
- **Exceptions to the naming pattern.** Kind resources and tool-required names often do not follow the pattern. Document each exception and why it is kept.

## 7. Change rules

- Change a zone or cluster name only in the layout file.
- Do not rename a project or a stack that has state. Create a new one and migrate with aliases.
- Check URNs with `pulumi stack --show-urns` before changing code that affects them.
- Keep the cloud name and the logical name separate. Changing the cloud name replaces the resource. Changing the logical name needs an alias.
