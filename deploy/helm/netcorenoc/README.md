# NetCoreNOC Helm chart

The appliance on Kubernetes (ADR #542): a StatefulSet of two pods (a leader and a standby that
takes over when it stops), a CloudNativePG cluster of three instances with a synchronous replica
and continuous backups, traps through a UDP load balancer that keeps each device's address, and
the console through Gateway API, by an internal and an external way in.

- How to install, with what the cluster needs first: [`docs/install.md`](../../../docs/install.md#kubernetes).
- Every value, and the situation it is for: [`values.yaml`](values.yaml). Helm checks yours against
  [`values.schema.json`](values.schema.json), so a misspelt value fails the install.
- Failover, restore and resizing: [`docs/runbook.md`](../../../docs/runbook.md).
- A cluster on a laptop (kind or k3d), with every dependency: [`deploy/helm/lab`](../lab/README.md).
- One command that installs the operators, the platform objects, the Secrets and this chart, on a
  cluster or on k3s: [`deploy/install`](../../install/README.md) (ADR #547).

Each way in (`gateway.internal`, `gateway.external`) is a `Gateway` with an HTTPS listener and, when
`httpRedirect` is true (the internal one's default), a port-80 listener whose only route redirects
to HTTPS — which Let's Encrypt's HTTP-01 challenge also needs. Any Gateway API implementation
serves them; the lab's is Envoy Gateway.

The chart never generates a secret: the two key files and the database role's password come from
External Secrets or from Secrets you create.
