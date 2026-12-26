# 331. One container per NE, measured against the alternative

Release: v0.17.0

- **Decision** (decision 11): one process — one container under compose — per simulated host.
- **Reason**: the maintainer's stated need is **two different hosts**, and `trap_replay.Sender` can
  already send from two source addresses in one process, so the cheap option was available and was
  rejected on three counts. One process means one crash takes both NEs down; one `--collector` flag
  points both at the same appliance, so "half the estate is pointed somewhere else" is untestable; and
  killing one NE — the most obvious thing to do in a lab — is not a thing you can do.
- **The measured cost of the choice**: two extra Python processes, about 30 MB resident, and a second
  `Dockerfile`. The NE image carries `pysnmp` and nothing else — **no new dependency**, since the
  appliance already requires it — and copies no `src/`, so directive 7 holds at the image layer too.
- **The failure this choice exposed, which is the real find**: `Sender.socket_for` binds its source
  under `contextlib.suppress(OSError)`, so an unbindable address **silently falls back to the default
  local address**. Correct for a load generator; fatal for a lab whose entire claim is two sources,
  because the console then shows one device and nothing says why. Each agent therefore binds its own
  address up front and exits non-zero if it cannot.
- **Measured**: `SELECT DISTINCT ip FROM device` after a run returns `127.0.0.2` and `127.0.0.3` —
  two rows, from the database rather than from a log line.
