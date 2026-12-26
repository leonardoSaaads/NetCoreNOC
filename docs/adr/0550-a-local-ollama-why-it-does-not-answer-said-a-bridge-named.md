# 550. A local Ollama: why it does not answer, said; a bridge named for the firewall

Release: v0.31.0

- **Context**: the owner's Ollama answered AnythingLLM in a container and not NetCoreNOC.
  AnythingLLM (`docker run`, the default bridge) reaches the host through `docker0`; NetCoreNOC's
  Compose network is a user-defined bridge, `br-` and twelve characters, and its packets reach the
  host on that interface. A host firewall that lets only `docker0` through to 11434 — a common
  NixOS line for such apps — drops them: reproduced in the lab, the default-bridge container got
  Ollama's answer and the appliance a timeout. An Ollama on 127.0.0.1 refuses both. "Connect
  Ollama" said only "No Ollama answered". On Kubernetes a pod has no `host.docker.internal`.
- **Decision**: the probe says **why** each address did not answer (`llm_http._why`: a timeout is
  something dropping the connection, a refusal is nothing listening there), and the console says
  what to change for the cause (`providers.ollama_cause`: `firewall` with the rule for NixOS, ufw
  and firewalld; `loopback` with `OLLAMA_HOST=0.0.0.0` for systemd and NixOS, and that Ollama has
  no password). The Compose network's bridge is named `netcorenoc0`
  (`com.docker.network.bridge.name`), so a firewall rule names it and survives the network being
  made again. The chart's `ollama.address` makes a Service `ollama` (no selector, one
  EndpointSlice) leading to the machine Ollama runs on — the name Connect Ollama already tries —
  and, with egress restricted, lets the pods reach it. The k3s installer fills it in when an
  Ollama on the node listens beyond loopback, and every installer warns about one that does not.
- **Consequences**: Compose v5 recreates the network on the next `up` (tested); its address range
  is kept. Ollama's own host check lets `host.docker.internal` and a Service name through when it
  listens beyond loopback (`allowedHostsMiddleware`, read in its source). Tests:
  `tests/api/agents/test_noc_ollama_native.py`; the chart's objects rendered in CI and probed from a
  pod in the kind lab.
