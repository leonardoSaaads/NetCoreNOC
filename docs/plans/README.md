# What is open

A specification for something not built yet goes in this folder, as **measurements and open
questions**. It leaves when it is built: the reason stays in the
[decision log](../adr/DECISIONS.md), the instructions in the pages people use, and the file in git
([`record.md`](../record.md) says at which commit).

No plan is open today. These items are what the built ones left behind:

| Open | Where it stands |
|---|---|
| **A managed cluster** (EKS, GKE or AKS), with both ways in tested | needs an account at a provider; three nodes of your own are tested ([`install.md`](../install.md)) |
| **A day of traffic with a hand-over every hour** | an hour with one every 10 minutes is measured: 18 000 of 18 000 traps ([the lab](../../deploy/helm/lab/README.md)) |
| **The zone drill, repeated** | two of 7 500 traps were lost while the first zone drained (#543). A stop that lost traps is fixed since (#563); the drill has not been run again |
| **A Kubernetes minor version upgrade under traffic** | needs a cluster that offers one; nodes drained and restarted one at a time are tested |
| **The offline reports as a Job** | site training already runs in its own pod (#558); `engine/report/` still runs in the appliance |
| **Agents that change a device** | every command is read-only (#462, #463). Writing needs an approval or a change window, and a way back |
| **A scoped editor who keeps credentials** | whether they see only the credentials inside their scope |
| **The vault learning a credential from a sign-in that worked** | #457 |
