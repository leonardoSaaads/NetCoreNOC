# 565. The README shows the product working, for five minutes, on the page itself

Release: v0.31.0

- **Context**: the README carried a five-second GIF and a link to a one-minute video
  (#479). GitHub does not play a video file of the repository inside a README, so what a visitor saw
  was the five seconds, of a console three redesigns old: no installation, no failover, no Broker,
  no team, one agent. Beside it, two documents had outlived their purpose: a plan for Kubernetes that
  is built, and a page of *open* findings where 106 of 116 entries were closed.
- **Decision**:
  - **One film, in the page** (`docs/media/film.webp`): an animated WebP, which GitHub shows
    since August 2025, plays in the README without a click. It follows one night: a fibre is cut and
    450 traps become one situation (the first five seconds), then the installation, the Broker, the
    NOC. A visitor who asks their system for less motion sees a still (`film-poster.webp`). It is
    kept under 10 MB: GitHub sent a 12 MB one as a plain download, without its image type.
  - **Everything in it is the product running**, on a simulated network with invented names. The
    numbers are measured: 3,000 traps sent and 3,000 stored with the leader killed under load; 450
    traps, 76 alarms, one situation; the case worked by an open model (gpt-oss 20B) on the same
    machine. What is not real time is said: the waits are cut, and the past week behind the KPIs
    was simulated with a scripted model.
  - **What the small model could not do is in the film, not hidden.** On four CPUs it took two
    hours and several runs: it left tier 1 unsolved, and once at tier 2 it named a lease it did not
    have. It finished when the team gave it a routine that reads both ends in one call (#492), and
    its customer update blamed one end until a person corrected it. The lab's model server wrote the
    header of each tool call and showed a lease by a short name, since the model garbled both. That
    is the case for routines with a small model, for a short lease name in the product, and for a
    person before the customer.
  - **What made it stays outside the repository**, as #479 decided: a page drawn at exact instants
    by a browser, encoded with FFmpeg. No tool of it is a dependency or a file here.
  - **A finding leaves `docs/findings.md` when it is closed** (amends #197, which kept the entry).
    Ten are open; the others are read with the command at the top of that page. Five of those marked
    open were already repaired, checked against the code: F56, F99, F100, F116 and F123.
  - **A plan leaves `docs/plans/` when it is built**; the folder's page keeps what is open.
- **Rejected**: the video as a link (a click almost nobody makes); a video dragged into the README
  editor, which does get a player, but lives outside the repository, is limited to 10 MB on a free
  plan, and only a person signed in can upload it; AVIF, five times smaller, which GitHub does not
  list as supported.
