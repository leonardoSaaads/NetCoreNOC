# NetCoreNOC Helm chart

The appliance on Kubernetes (ADR #542): a StatefulSet of two pods (a leader and a standby that
takes over when it stops), a CloudNativePG cluster of three instances with a synchronous replica
and continuous backups, traps through a UDP load balancer that keeps each device's address, and
the console through Gateway API, by an internal and an external way in.

- How to install, with what the cluster needs first: [`docs/install.md`](../../../docs/install.md#kubernetes).
- Every value, and the situation it is for: [`values.yaml`](values.yaml). Helm checks yours against
  [`values.schema.json`](values.schema.json), so a misspelt value fails the install.
- Failover, restore and resizing: [`docs/runbook.md`](../../../docs/runbook.md).
- A cluster on a laptop (kind), with every dependency: [`deploy/helm/lab`](../lab/README.md).

The chart never generates a secret: the two key files and the database role's password come from
External Secrets or from Secrets you create.
