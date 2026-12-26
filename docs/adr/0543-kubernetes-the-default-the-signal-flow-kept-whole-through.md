# 543. Kubernetes the default; the signal flow kept whole through a pod, a node or the database going

Release: v0.31.0

- **Context**: the owner's third round on the Kubernetes branch: **Kubernetes as the default
  option**, documented in the README; the whole signal flow tested in the lab — traps, the
  buffer, the database, a situation confirmed and escalated to the NOC, the NOC's agent on Gemini
  3.5 Flash-Lite — with pods failing while the Broker works and while the NOC works a case; and
  the items ADR #540 left open (three hosts in production; rotation and the retention deletes are
  ADRs #544 and #545) and stage 3 of `docs/plans/kubernetes.md` at `0006424`.
- **Decision**:
  1. **Kubernetes is the default installation** (`README.md`, [`docs/install.md`](../install.md),
     Kubernetes first); Compose stays the single-host path, and nothing in either is removed.
  2. **A run cut by its leader's stop is resumed.** Seen in the lab: a mention's run cut by the
     leader's pod going away was ended at the takeover and never answered. `end_interrupted` now
     returns the runs it ended, and `agent_loop.resume_interrupted` queues each one again on its
     case 5 s later (`TAKEOVER_RESUME_S`), within the hour's limit (ADR #520) and never on a
     resolved case. The resumed run is told its last one was cut and reads its own posts on the
     feed, so it carries on instead of posting again.
  3. **A run the database's failover cut is recorded and resumed.** A storage error under a run
     (`STORAGE_ERRORS`) ends it `failed` with a resume 10 s later (`DB_RESUME_S`); its outcome waits
     for a writable primary up to 120 s, backing off from 1 s to 8 s and replacing the lost
     connection. Before, the outcome was lost and the run stayed `running` until its time limit.
  4. **A stopping appliance stops its runs first** (`agent_loop.stop_runs`): its pod deleted, an
     upgrade or a hand-over cancels them, waits up to 5 s, and only then closes the store. Before,
     a run met the store already closed, recorded `AssertionError` as its failure, and the next
     leader — seeing a run that had ended — never resumed it. Cancelled, a run stays `running`;
     the next leader's takeover ends it and resumes it (2).
  5. **The database away answers 503, not 500** (`api/app.py`): a request that meets a failover
     gets `Retry-After: 5`, `Cache-Control: no-store` and one warning line, instead of a 500 and a
     traceback in the log. Any other error is still a 500.
  6. **A BGP session is its peer, an OSPF adjacency its neighbour** (`ingest/instance.py`, split
     from `receiver.py` at the 400-line guard). The instance was the first varbind's value —
     `bgpPeerState` is `idle` for every session — so the lab's three sessions down were one alarm,
     which the first recovery cleared. The rows of RFC 4273's `bgpPeerEntry`, Cisco's
     `cbgpPeer2Entry`, Juniper's `jnxBgpM2PeerEntry` and RFC 4750's `ospfNbrEntry` are now named by
     their index. `bgpEstablished` and `bgpBackwardTransition` (and the vendors' notification
     names) are a clear pair (`trappack.CLEAR_SWAPS`): a session coming back no longer opens an
     alarm of its own.
  7. **The chart**: `extraVolumes` and `extraVolumeMounts` (an egress proxy's CA, for the AI
     providers behind it; never a key file). The keys Secret stays **immutable**: a rotation
     deletes it and External Secrets writes it again ([runbook §7](../runbook.md)).
  8. **Production on three nodes** ([`docs/install.md`](../install.md)): etcd with mutual TLS,
     Secrets encrypted at rest through KMS v2, a hardware watchdog on each node and the kubelet's
     systemd watchdog — what the lab could not have — and CloudNativePG's isolation check with
     `failoverDelay` 0 beside the appliance's 60 s watchdog. A node gone for good: the
     `node.kubernetes.io/out-of-service` taint, then a local-volume instance rebuilt
     ([runbook §8](../runbook.md#a-node-that-is-gone-for-good)).
  9. **Releases and CI**: the release workflow lints and packages the chart beside the wheel;
     pushing it to an OCI registry is opt-in, and installing **by digest** is documented. A CI job,
     `kind` (`deploy/helm/lab/ci.sh`, `values-ci.yaml`), installs the chart into kind in three zones
     with Calico enforcing the policies, checks the leader serves and the policies refuse and let
     through what they must, and deletes the leader's pod: the standby must lead within 30 s.
  10. **Measured** in the lab ([`deploy/helm/lab/README.md`](../../deploy/helm/lab/README.md)):
     three `helm upgrade`s under 1 200, 750 and 1 500 traps through a broker proxy — none dropped;
     the leader deleted four times while the agent answered a mention and once while it worked an
     escalated case — each run ended and resumed (one not: the hour's three resumptions), and the
     case finished; the database primary deleted while the agent worked the case — recorded,
     resumed 10 s later, finished; the console open meanwhile — 503s only; a worker powered off and
     tainted — its pods deleted 10 s after the taint, ready 20 s after it came back; each zone
     drained in turn under 5 traps a second — 7 498 of 7 500 counted, two consecutive traps lost
     inside the appliance while the first zone drained, not explained yet; an hour's soak with a
     hand-over every 10 minutes and the primary deleted once — 18 000 of 18 000 counted, memory
     flat; the chart installed from a registry by digest, a wrong digest refused. No case opened
     twice and no agent post repeated after a resume.
- **Lesson**: a CloudNativePG switchover waits for the old primary's last WAL to reach the archive.
  With the object store in the cluster, draining the node that held both the primary and the
  store's only volume deadlocked: the store's pod could not move (local volume), so the archive
  failed and the switchover waited for it. The store goes outside the cluster, or on nodes never
  drained with the database's ([runbook §8](../runbook.md)).
- **Rejected**: resuming every cut run without the hour's limit (a run that stops the appliance
  would loop); a `preStop` sleep long enough for a run to end (runs take minutes, and a drain or
  an upgrade would wait for them); a 503 for every error (it would hide bugs); keeping the value
  as the instance and special-casing BGP per vendor (the index is what the MIB says names the row).
- **Consequences**: `engine/noc/agent_loop.py`, `engine/operate/takeover.py`,
  `store/standby.py`, `api/app.py`, `api/agents/agent_tools.py`; `ingest/instance.py` (new),
  `receiver.py`, `known_oids.py`, `trappack.py`; the chart's `values.yaml`, `values.schema.json`,
  `statefulset.yaml` and `externalsecrets.yaml`; `deploy/helm/lab/ci.sh` and `values-ci.yaml`;
  `.github/workflows/ci.yml` (the `kind` job) and `release.yml` (the packaged chart);
  `README.md`, `docs/install.md`, `runbook.md`, `operate.md`, `configure.md`, `troubleshoot.md`.
  Tests: `tests/api/agents/test_noc_resume.py`, `tests/api/core/test_reliability.py`,
  `tests/ops/test_takeover.py`, `tests/store/test_standby.py`, `tests/ingest/test_receiver.py`,
  `test_trappack.py`, `tests/correlation/test_scenarios.py`. No migration; the src and behaviour
  pins move.
