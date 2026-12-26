# 300. CPU, memory and storage are three stdlib reads, not a dependency

Release: v0.16.5

- **Decision**: `engine/operate/resources.py` samples the host directly — `/proc/stat` differenced
  for CPU, the cgroup's `memory.current`/`memory.max` (falling back to `/proc/meminfo`) for memory,
  `os.statvfs` on the database's directory for storage — and `/api/stats` carries the current
  reading plus three two-hour series.
- **Reason**: #289 refused these on the ground that *"the alternative to showing four true numbers
  is not 'read what is there', it is 'add a source'"*. **That premise was wrong and this release
  measured it**: all three are readable with the standard library, so the runtime dependency count
  is still **five** and there is still no `psutil`.
- **cgroup first**: v0.16.4's compose file caps the container at 512 MiB (#298). Inside it,
  `/proc/meminfo` reports the **host's** 16 GiB, so a panel reading it would report 15 GiB free
  while the kernel prepares to OOM-kill the process. Each reading names its source.
- **What #289 keeps**: never invent a number. A metric the host will not give up renders `—` and
  says "not measured", never `0%`, and a gap in a series **breaks** the sparkline rather than being
  drawn through. Both are guarded by DOM tests over a fixture derived from the sampler itself.
- **Trade-off**: a supervised 30-second loop and a 240-sample ring per metric — about 6 kB of
  process memory, lost on restart. A durable series needs a table and a migration, and a two-hour
  window does not justify one.
- **Measured**: panel text **320 characters → 157**; 49 words of qualifier prose → three meters.
