# Open findings

Every finding this project has issued and not closed. Five bullets each: what it is, how to
reproduce it, what the reproduction printed, why it matters or what would repair it, and its
disposition.

The series is continuous and is never renumbered. **F1–F55, F57, F59 and F60 are closed** — the
reviews that issued and closed them are at commit `3ecf237` (see [`record.md`](record.md)). From
v0.15.0 a finding is an entry here rather than a section in a per-release security review; the
reason is [decision #197](adr/DECISIONS.md).

A finding **issued and closed by the same release** keeps its entry, marked so in its disposition:
the entry is where the reproduction and the measurement live, and deleting it the moment the fix
lands would throw away the only record of what the guard could not see. F64 is the first.

Run every command below from the repository root with the virtualenv active.

---

## F56 — a malformed corpus file hangs `eval/harness.py` rather than failing it

- **What**: a scenario missing its `truth` key raises `KeyError` at `eval/harness.py:233`, prints a
  traceback, and never exits. `run_scenario` leaves the `Engine.run()` task alive and
  `asyncio.run`'s shutdown waits on it. In CI that is an indefinite hang, not a red build.
- **Reproduce**: copy any `eval/corpus/*.json` to a scratch directory, delete one event's `truth`
  key, point the harness at it. **It does not terminate** — the reproduction is the hang, so run it
  under `timeout 30`.
- **Measured**: traceback printed, exit code never returned; `timeout` is what ends it.
- **Repair**: one `finally` that cancels the task.
- **Disposition**: open, unfixed. Offline tooling, so the blast radius is a person's afternoon.
  Issued in the v0.14.0 review.

## F58 — a storm defeats `MIN_EDGE_N` for every NE in the window

- **What**: `Learner.observe_pairs` deposits mass on the pair between the new alarm's NE and **every
  distinct other NE currently in the window**, so a large enough burst clears the `MIN_EDGE_N = 5.0`
  gate that is supposed to mean *"this pair has been seen together enough times to trust"*.
- **Reproduce**: see F61's command, which measures both branches.
- **Measured**: in a storm, 52 arrivals across two NEs clear the gate at weight `STORM_DAMPING`.
- **Repair**: unknown. `STORM_DAMPING` damps the pair mass and not the marginals, and the fix has to
  decide what the guard is counting.
- **Disposition**: open, unfixed, and **its stated scope is wrong — see F61.** Issued in the v0.14.0
  review; not fixed there because the trap path was byte-identical for that whole release, and not
  fixed here because v0.15.0 changes no `src/`.

## F61 — F58's scope is stated backwards, and the case that matters is the ordinary one

- **What**: `SECURITY-REVIEW-0.14.0.md` §3.2 says the guard *"holds for every ordinary pair and is
  defeated only by a storm."* Measured, both halves are wrong. It is defeated by **6** ordinary
  alarms, not 52 — `STORM_DAMPING` does not apply below `STORM_ALARMS`, so each arrival deposits
  1.0 rather than 0.1. And clearing it *in a storm* yields an entity affinity of **0.000000**,
  because the damping applies to the pair mass while `observe_activation` leaves the marginals
  undamped, so the NPMI is driven to zero. Clearing it in ordinary traffic yields **0.833**, rising
  to 0.93 by fourteen alarms.
- **Reproduce**:
  ```sh
  python -c "
  from netcorenoc.engine.correlate.learn import Learner, MIN_EDGE_N
  def n_to_defeat(storm):
      lr, win = Learner(), []
      for i in range(1, 400):
          it = (7, 101 if i % 2 else 202)
          lr.observe_activation(it); lr.observe_pairs(it, list(win), storm); win.append(it)
          if lr.E.pair_mass(101, 202) >= MIN_EDGE_N:
              return i, lr.entity_affinity(101, 101, 202, 202)
  print('ordinary', n_to_defeat(False), 'storm', n_to_defeat(True))"
  ```
- **Measured**: `ordinary (6, 0.8333333333333334) storm (52, 0.0)`. The control — the arrival before
  each crossing — gives `0.0` in both branches, so the numbers are the guard's and not the probe's.
- **Why it matters**: a fix scoped to storms would address the branch that **cannot move a
  grouping**, and leave the branch that produces a 0.83 affinity term untouched. F58's own quoted
  figures (`5/6, 6/7, 7/8, 8/9`, largest `34/35` "beside a pair mass of 34.000") are the *undamped*
  branch: affinity is exactly `m/(m+1)` there, and an integer pair mass is only reachable at weight
  1.0. F58 measured ordinary traffic and described a storm.
- **Disposition**: open, issued not fixed. v0.15.0 changes no `src/`. The next release that touches
  the correlator owns it, and should decide what `MIN_EDGE_N` is counting before changing either
  number.

## F62 — the discrimination floor's decision half rests on one row of data

- **What**: `shadow_admission.verdict` refuses a scorer that links every probe or no probe. Over the
  frozen 256-row background of `PREREGISTRATION-0.14.0.md` §3, the champion links **255** and leaves
  **one** unlinked. Remove that row and the incumbent fails the floor it is itself the reference for.
- **Reproduce**:
  ```sh
  python -c "
  from netcorenoc.engine.correlate.scoring import AdditiveScorer
  from netcorenoc.engine.evaluation.shadow_admission import admission, probe_features, verdict
  p = probe_features(); a = lambda ps: admission(AdditiveScorer(), ps, budget_ratio=1e9, probes=ps)
  print('full', verdict(a(p), a(p))[0], a(p)['probes_linked'], a(p)['probes_unlinked'])
  print('minus row 0', verdict(a(p[1:]), a(p[1:]))[0])"
  ```
- **Measured**: `full True 255 1` / `minus row 0 False`. Sweeping all 256 single-row deletions: **1
  of 256** refuses, and it is row 0. Row 0 scores `0.00817` against a threshold of `0.5`; the next
  closest row is `0.1137` away, so no other row could take over the role. Controls: the full set
  admits the champion (or every deletion would refuse), and a constant scorer is refused on the same
  set (or the check would be unreachable).
- **Why it matters**: the property holds by one row of the background rather than by any line of
  code, and the background is frozen by a pre-registration hash — so the guard is *stable*, and
  stable is not the same as *grounded*.
- **Disposition**: open, issued not fixed. Widening the background is a change to a pre-registered
  artefact and belongs in a new pre-registration, not in a patch.

## F63 — the admission speed check compares one order statistic against itself

- **What**: `verdict` refuses on `challenger.p99_us > champion.p99_us * budget_ratio`, with both
  measured in the same process moments apart. p99 over 256 samples is the 254th sorted timing, so it
  is set by whichever call was interrupted rather than by the code.
- **Reproduce**: run `admission(AdditiveScorer(), probes, budget_ratio=r, probes=probes)` twice and
  take the ratio of the two `p99_us`, repeatedly. Found while sweeping F62.
- **Measured**: over 250 paired runs of the **same class** at the production ratio (10.0): 0
  refusals, ratio min `0.25`, median `1.01`, max `3.66`. At `budget_ratio=3.0` the F62 sweep produced
  **7 speed refusals in 256** paired runs, none of which reproduced on re-measurement. Control: a
  scorer with a 200 µs sleep is refused at 10.0, so a speed refusal is reachable.
- **Why it matters**: the headroom between the observed noise (3.66×) and the production budget (10×)
  is a factor of 2.7, it is a property of the machine rather than of the model, and nothing measures
  or pins it. A slower CI runner narrows it.
- **v0.15.1 adds a consequence F63 did not record: it makes a byte-frozen gate intermittently red.**
  `test_shadow.py::test_the_report_is_deterministic_across_two_runs` compares two renderings of the
  shadow report with the two measured durations blanked. The **admission verdict is not blanked**,
  and it flips:

      -           False
      +            True
      - - speed: p99 23.952us over the budget 21.990us (10.0x the champion's 2.199us)

  A champion measured at 2.199 µs puts the budget at 21.99 µs, and the challenger's p99 came in at
  23.952 µs — a refusal at the production ratio, which F63's own sweep did not produce in 250 paired
  runs. **Measured**: 1 failure in 60 runs on the v0.15.1 tree and **4 in 60 on the v0.15.0 tree it
  was built from**, so the package move neither caused it nor changed it; 60 report pairs rendered
  in a single interpreter produced no difference at all, which is why it had not been seen.
- **Disposition**: **the finding is open; its intermittent test is fixed in v0.15.2.** The finding
  itself stands — a median or a repeated-measures comparison would be a behaviour change to the
  promotion gate, and this release changes no promotion behaviour. What v0.15.2 removes is the
  *flap*: `test_shadow.py`'s two rendering comparisons take a `pinned_scoring_clock` fixture that
  pins `time.perf_counter_ns` for the 256 timed `score()` calls, so `p99_us` stops being a coin
  toss between two identical scorers. `verdict()` still computes the refusal from the real values.
  **Measured on this tree**: 1 failure in 60 runs before (*"speed: p99 32.182us over the budget
  28.140us"*), **0 in 60 after**. Two things are deliberately not pinned:
  `test_the_report_measures_timings_that_are_real` stays on the real clock, because a synthetic
  counter would make the one test that asserts the timings are measurements vacuous; and
  `test_the_pinned_clock_does_not_hide_a_refusal_that_is_real` is the control — a scorer that reads
  the pinned counter forty extra times per call is still refused on speed, so the two tests above
  are not green because the check became unreachable.

## F64 — the citation guard could not see inside an f-string, and it cost a decision entry

- **What**: `tests/test_documentation.py::_python_citations` filtered `token.type in (COMMENT,
  STRING)`. **PEP 701 (Python 3.12) moved f-strings out of `tokenize.STRING`** into
  `FSTRING_START` / `FSTRING_MIDDLE` / `FSTRING_END`, so from the day this project moved to 3.12
  every citation written inside an f-string was invisible to the guard that asserts a cited decision
  still resolves — and to the measurement v0.15.0 used to decide which entries nothing cited.
- **Reproduce**:
  ```sh
  python -c "
  import sys, pathlib, tempfile; sys.path.insert(0, 'tests')
  import test_documentation as td
  d = pathlib.Path(tempfile.mkdtemp())
  for label, src in {
      'CONTROL  plain string': 'DOC = \"a string citing #176\"',
      'CONTROL  comment     ': '# a comment citing #176',
      'TREATMENT f-string   ': 'X = 1\nDOC = f\"citing #176 {X}\"',
  }.items():
      p = d / (label.split()[1] + label.split()[0] + '.py'); p.write_text(src)
      print(label, '->', sorted(td._python_citations(p)))"
  ```
- **Measured**, before the fix: `CONTROL plain string -> [176]`, `CONTROL comment -> [176]`,
  `TREATMENT f-string -> []`. Widening the filter over the whole tree surfaced exactly **one**
  previously invisible citation — `#176` in `tests/test_security_ui.py`, in the f-string that builds
  a failure message — and it did not resolve: v0.15.0 had deleted that entry, on the measurement
  this blind spot corrupted.
- **Why it matters**: the class, not the instance. A guard written against one version of a language
  keeps reporting green after the language moves the thing it reads. The question that finds this is
  *"what can my guard not see?"*, and it is not the question a passing test asks.
- **Disposition**: **closed in v0.15.1** (#215). The filter is widened, the tokens are resolved by
  `getattr` so the reader still works on an interpreter that predates PEP 701, decision #176 is
  restored, and `test_the_citation_reader_sees_comments_and_strings_and_nothing_else` gained an
  f-string case beside the two controls that always passed.

## F65 — 67 prose references still name a module by its pre-v0.15.1 import path

- **What**: v0.15.1 moved 56 modules and rewrote every import that names one. It did **not** rewrite
  the module paths written in prose — docstrings, comments and assertion messages — because prime
  directive 1 for that release is that a move changes a file's imports and nothing else, and the
  content census is what proves it did. So `varbind_profile.py`'s docstring still says
  *"the other axis is `netcorenoc.shaping.scope`"* when the module is now
  `netcorenoc.crosscutting.shaping.scope`, and 66 more like it.
- **Reproduce**:
  ```sh
  python -c "
  import io, pathlib, re, tokenize
  moved = re.compile(r'netcorenoc\.(correlate|learn|scoring|capture|labels|census|incidents|seal|'
                     r'shadow|promotion|judge|training|challenger|attribution|receiver|events|'
                     r'known_oids|audit|auth|rbac|shaping|settings|runtime|logsetup|maintenance|'
                     r'gaps|engine_base|preview|severity|rootcause|bias|agreement)\b')
  n = 0
  for root in ('src', 'tests', 'eval', 'tools'):
      for p in sorted(pathlib.Path(root).rglob('*.py')):
          if '__pycache__' in p.parts: continue
          for t in tokenize.tokenize(io.BytesIO(p.read_bytes()).readline):
              if t.type in (tokenize.COMMENT, tokenize.STRING): n += len(moved.findall(t.string))
  print(n)"
  ```
- **Measured**: **50** — 44 in `src/`, 5 in `tests/`, 1 in `eval/`, 0 in `tools/`. None is an
  import: `mypy --strict` passes over 214 files and the suite is green, so every one of them is a
  sentence rather than a dependency. *(v0.15.2 corrects this bullet: it said 67, and the command
  above prints 50 on the tree it was written against — see F70.)*
- **Why it matters**: it is the same shape as the `docs/gates/…` citations `record.md` covers, and
  it has the same defence — no guard can see it. `test_documentation.py` checks decision numbers and
  Markdown links; nothing checks that a module path in a docstring resolves. The honest options are
  a guard that reads them (which would then have to be kept green through every future move) or a
  reading rule stated once. This release proposes neither and measures the size of the problem.
- **Disposition**: **closed in v0.15.2** (#229): a reading rule in [`record.md`](record.md), stated
  once, rather than a guard that every future move would have to be kept green through. Rewriting
  the docstrings inside the move release would have forfeited the census — the one property that
  made the move reviewable — to fix references that `git log --follow` already resolves.

## F66 — a startup failure hangs the appliance instead of exiting

- **What**: any exception between `Store.open()` and the end of `runner.run` leaves the store open,
  and `aiosqlite`'s connection worker thread is **not a daemon** — so the process prints a traceback
  and then never exits, ignoring `SIGTERM`. Two paths reach it: a failure before the `try:`
  (`start_receiver`), and a failure inside it, because the `finally:` re-awaits the same tasks and
  the already-failed one re-raises at `runner.py:224`, skipping the drain, the final maintenance
  pass and `store.close()`. Under `Restart=on-failure` (the systemd unit) and
  `restart: unless-stopped` (the compose file) a hung process is never restarted.
- **Reproduce**: start the appliance with something ordinary wrong, send `SIGTERM`, and measure.
  ```sh
  # TREATMENT — anything already on the HTTP port
  python -c "import socket,time;s=socket.socket();s.bind(('127.0.0.1',8097));s.listen(1);time.sleep(600)" &
  NETCORENOC_DB=/tmp/f66.db NETCORENOC_HTTP_PORT=8097 \
    timeout --signal=TERM --kill-after=20 12 python -m netcorenoc.main; echo "rc=$?"
  # CONTROL — a refusal the design intends, which must exit at once
  NETCORENOC_API_TOKEN=x timeout --signal=TERM --kill-after=20 12 python -m netcorenoc.main; echo "rc=$?"
  ```
- **Measured**: four treatments — HTTP port in use, trap port in use, `NETCORENOC_HTTP_PORT=99999`,
  `NETCORENOC_ALLOWLIST=not-a-cidr` — all `rc=137` after **32.0 s**, i.e. they survived `SIGTERM`
  and needed `SIGKILL`. `NETCORENOC_TLS_CERT` set without `NETCORENOC_TLS_KEY` is a fifth. Controls:
  `NETCORENOC_API_TOKEN=x` exits `rc=1` in **0.5 s**; a clean start takes `SIGTERM` and exits in
  12.1 s. A direct measurement shows the cause: an open `aiosqlite` connection leaves
  `Thread-1 (_connection_worker_thread) daemon=False alive=True` after `asyncio.run` returns.
- **Disposition**: **fixed in v0.15.2** (#225). `run()` closes the store on every exit path and the
  `finally:` no longer re-raises a task's exception before the cleanup it guards.

## F67 — every per-term link row is clipped at 390 px, and the pair is what is lost

- **What**: `.linkrow` is a non-wrapping flex row — score, three fixed-pixel term bars, then the two
  alarm names the link is between. At a phone width the names run past the row's box, which has no
  `overflow-x` and no scrollable ancestor, so they are clipped and unreachable. A row reading
  `0.65 T 0.30 A 0.00 E 0.35` with no pair is a decomposition of nothing.
- **Reproduce**: sign in, open a situation, and measure `.linkrow` and `.linkpair` at both widths —
  `scratchpad/clip.mjs` in the v0.15.2 build, or by hand in any browser's device toolbar at 390 px.
- **Measured**: at 390x844, all **30** rows overflow by **51 px** and all **30** `.linkpair` boxes
  fall right of the viewport, `scrollableAncestor: null`, page `scrollWidth == clientWidth == 390`
  (so the page does not scroll to them either). Control at 1440x900: overflow **0 px**, **0** boxes
  off-screen. The three term numbers stay on screen in both.
- **Why it matters**: it is the opposite of what `plans/v0.15.2-console.md` §2 predicted. The
  per-term contributions are **not** hidden on a phone — they render in `#work`, and the panel the
  breakpoint hides never held them. What the breakpoint costs is nothing; what the row costs is the
  identity of the pair.
- **Disposition**: **fixed in v0.15.2** (#220): the row wraps below the breakpoint.

## F68 — a wrong allowlist is invisible: no log line, no warning, no rendered counter

- **What**: `receiver.denied` is the only evidence an operator has that their allowlist is refusing
  their equipment. It is served by `/api/stats`, rendered by no screen, and logged nowhere; and the
  `warnings` channel only fires when the allowlist is **empty**, so a wrong one is quieter than no
  one at all. The appliance receives traffic, produces nothing, and says nothing.
- **Reproduce**: two appliances, same traps, allowlists that differ only in whether they match.
  ```sh
  # CONTROL
  NETCORENOC_ALLOWLIST=127.0.0.0/8  ... python -m netcorenoc.main
  # TREATMENT
  NETCORENOC_ALLOWLIST=10.99.0.0/16 ... python -m netcorenoc.main
  # then, into each: python tools/trap_replay.py eval/corpus/fiber_cut.json --port <port> --time-scale 0
  ```
- **Measured**: control `{received: 8, accepted: 8, denied: 0}`, 2 devices, 8 alarms. Treatment
  `{received: 8, accepted: 0, denied: 8}`, **0 devices, 0 alarms, `warnings: []`**. Log lines
  emitted while the traps arrived: **0 in both arms**.
- **Disposition**: **fixed in v0.15.2** (#222, #227): the counters reach the Overview, and a
  non-zero `denied` raises an operator warning — a counter read on the maintenance pass, never a
  line per packet (principle 4).

## F69 — five environment variables fail with a traceback that never names them

- **What**: `Settings.from_env` calls `int()` and `float()` on `NETCORENOC_TRAP_PORT`,
  `NETCORENOC_HTTP_PORT`, `NETCORENOC_RETENTION_DAYS` and `NETCORENOC_AUDIT_RETENTION_DAYS`, and
  `parse_allowlist` calls `ip_network` on `NETCORENOC_ALLOWLIST`. Each raises a bare `ValueError`
  through 20 lines of traceback that names the value and never the variable. Setting a documented
  variable to empty — which `.env.example` invites, since every line in it is an assignment an
  operator edits — is one of the cases.
- **Reproduce**: `NETCORENOC_RETENTION_DAYS= python -m netcorenoc.main`, and the same for the other
  four; control with `NETCORENOC_API_TOKEN=x`, which is designed to refuse.
- **Measured**: `ValueError: could not convert string to float: ''` /
  `ValueError: invalid literal for int() with base 10: 'abc'` /
  `ValueError: 'not-a-cidr' does not appear to be an IPv4 or IPv6 network`. The control prints
  *"NETCORENOC_API_TOKEN (and the legacy OPTICORR_API_TOKEN) was removed in v0.3.0. Unset it and
  issue a named service token instead…"* — the project already knows how to do this.
- **Disposition**: **fixed in v0.15.2** (#226).

## F70 — F65's own reproduction command does not produce F65's number

- **What**: F65 records **67** pre-v0.15.1 module paths in prose, *"49 in `src/`, 17 in `tests/`"*.
  Run verbatim on the tree it was written against, its command prints **50**.
- **Reproduce**: the code block in F65, unmodified.
- **Measured**: **50** — `src` 44, `tests` 5, `eval` 1, `tools` 0 — and the same at `3e5e874`,
  `44a1893` and `aac8fca`, so no commit in that range moved it. F65's per-directory split is what
  fails first: `tests/` is 5, not 17.
- **Why it matters**: the class, not the instance. A finding's measurement is the part a later
  release acts on, and this one would have sized a repair against a number nothing produces —
  *incrementing a number is not measuring it*, one document over.
- **Disposition**: **closed in v0.15.2**. F65's figure is corrected in place and the reading rule
  #229 chooses is stated once, so the count stops being a number anyone has to maintain.

## F71 — the console tells an operator to read a file that was deleted three releases ago

- **What**: the Network graph screen renders, to the operator, *"Naming that is deliberate: see
  `docs/gates/v0.13.0-phase-6.md`."* `docs/gates/` was deleted in v0.15.0. The reading rule in
  `record.md` resolves such a citation for someone with the repository; it cannot help someone
  looking at a screen. `.env.example` and `docker-compose.yml` name `docs/security/operations.md`
  the same way, and `SECURITY.md`'s link text says `docs/security/` while the link goes to
  `docs/security.md`.
- **Reproduce**: `grep -rn 'docs/gates/\|docs/security/' src/netcorenoc/ui/ .env.example docker-compose.yml`
  then `test -d docs/gates || echo ABSENT`.
- **Measured**: 1 operator-visible citation (`graph.js:167`), 2 in shipped configuration files, 3 in
  console source comments, and all four directories absent.
- **Disposition**: **fixed in v0.15.2** for the operator-visible one and the two configuration
  files; the source comments are covered by the reading rule (#229).

## F72 — the timeline caption describes two encodings the timeline does not have

- **What**: `views/timeline.js` tells the operator *"Raise marks sit above the axis in the alarm
  colour and carry a triangular glyph in the table"* and *"Both encodings are present so neither
  colour nor shape is load-bearing alone."* The table's `raise / clear` column renders the bare
  string and no glyph; the drawing places every mark on its device's row rather than above or below
  an axis; and `circle.tl-raise` and `circle.tl-clear` differ **only** in `fill`.
- **Reproduce**: `grep -n 'tl-raise\|tl-clear' src/netcorenoc/ui/style.css` and read the `kind` cell
  in `views/timeline.js`.
- **Measured**: the two rules differ in one declaration each, both `fill`. The word *raise* or
  *clear* does appear in the table, which is the accessible equivalent — so the fact is reachable
  and only the caption is wrong.
- **Disposition**: **fixed in v0.15.2**: the caption says what is actually encoded.

## F73 — `flake.nix` declares version 0.1.0, and the release check does not read it

- **What**: `flake.nix` builds `netcorenoc` with `version = "0.1.0"`. `tools/release_check.py`
  compares `pyproject.toml`, `src/netcorenoc/__init__.py` and `CHANGELOG.md` — three of the four
  places this repository writes its version down.
- **Reproduce**: `grep -n 'version' flake.nix` beside `python tools/release_check.py`.
- **Measured**: `flake.nix:16: version = "0.1.0";` while the check prints *"all sources agree on
  version 0.15.1"*. Fifteen releases apart, and green.
- **Disposition**: **fixed in v0.15.2** (#230): the version is corrected and the check reads four
  files, with a test that goes red when a fifth declaration appears unchecked.

## F74 — no release tag reachable from this repository except v0.12.0

- **What**: `docs/record.md` resolves every deleted document through commit `3ecf237` and cites tag
  `v0.14.0-gate0` as carrying a pre-registration hash *"in the tag's own annotation, independently
  of any file"*. No such tag exists locally or on the remote.
- **Reproduce**: `git tag -l` and `git ls-remote --tags origin`.
- **Measured**: local tags: **none**. Remote: `v0.12.0` only. Every cited **commit** resolves —
  `3ecf237`, `553b827`, `6b1c73a`, `78faace`, `4aed642` are all present in a full 207-commit
  history — so the reading rule itself is sound and only the tag claim is not.
- **Disposition**: open, not fixable from a build environment: a tag has to be pushed by the
  maintainer. The commands are in `HANDOFF.md`. Recorded here so the claim in `record.md` is not
  read as verified.

## F75 — an admin can store an allowlist that stops the appliance starting

- **What**: `POST /api/config` wrote `config.allowlist` into `meta`, audited it, answered
  `200 {"status":"saved"}` — and only then handed it to the live receiver, where `parse_allowlist`
  refuses it. The stored value **overrides the environment**, so the next boot could not start; and
  the Settings screen that would undo it is served by the appliance that will not start. The only
  way back was editing SQLite by hand.
- **Reproduce**: sign in as admin, `POST /api/config` with `{"allowlist": "not-a-cidr",
  "retention_days": 7}`, read `meta`, then ask what the next boot's `parse_allowlist` would do.
  Control: the same request with `10.0.0.0/8`.
- **Measured**: treatment — `POST -> 200`, `stored config.allowlist: 'not-a-cidr'`, *"next boot: the
  receiver would REFUSE"*. Control — `POST -> 200`, `stored: '10.0.0.0/8'`, *"next boot: the
  receiver would START"*.
- **Why it matters**: admin-only, so not a privilege boundary — but it is a one-request, irreversible
  denial of service on the appliance's own console, reachable by a typo in a text box.
- **Disposition**: **fixed in v0.15.2** (#226): `ConfigIn` parses the allowlist before the write, so
  a refused value is a 422 naming the entry and nothing is stored. A database written by an older
  version is handled too — the startup refusal names the stored row and prints the SQL that clears
  it.

## F76 — a corpus scenario fails its own stated requirement completely, and the aggregate hides it

- **What**: `eval/corpus/dual_incident.json` describes itself as *"Two unrelated incidents overlap
  in time on disjoint NEs; **must stay separate**."* They do not. A real appliance fed its sixteen
  traps over a real UDP socket at their real 0.3 s gaps puts **all sixteen in one situation** inside
  five seconds, merging both ground-truth incidents; the other three situations it formed are
  absorbed and left with zero members. It is F61's arithmetic arriving at the product —
  `MIN_EDGE_N` is cleared by **six** ordinary alarms, after which the entity-affinity term links
  network elements that have nothing to do with each other.
- **Reproduce**: `python -m pytest tests/test_operation.py` drives it end to end. For the offline
  half, which is where the gate looks:
  ```sh
  python -c "
  import asyncio, sys, pathlib; sys.path[:0] = ['eval', 'tools']
  import harness
  out = asyncio.run(harness.run_scenario(pathlib.Path('eval/corpus/dual_incident.json')))
  print(harness._score(out['scored']))"
  ```
- **Measured**: this scenario alone scores `pairwise_f1 0.636`, **`ari 0.000`**, **`over_merge_rate
  1.000`**, `under_merge_rate 0.000`. Every scored alarm carries `pred_sit dual_incident:sit1` while
  its `truth_sit` is `incident_A` for two devices and `incident_B` for the other two. `make eval`
  over the whole corpus reports `pairwise_f1 1.0000` and `over_merge_rate 0.0312`, and passes.
- **Why it matters**: the numbers are not in disagreement — they are differently weighted. The
  aggregate is pair-weighted and `pon_dying_gasp` contributes 1 051 of the corpus's events, so a
  16-event scenario at `over_merge_rate 1.0` moves it by a rounding error. **A gate whose
  aggregate can absorb a scenario that fails totally is a gate that cannot see a scenario.** The
  frozen hash is doing its job; what is missing is a per-scenario floor, and inventing one is a
  change to a gated artefact rather than a patch.
- **Disposition**: **CLOSED in v0.18.0**, and the pinned test was replaced by the purity
  assertion its own failure message named —
  `tests/test_operation.py::test_no_situation_carries_members_of_two_ground_truth_incidents`.

  **The fix is not the one this entry expected, and measuring is how that was found.** A stronger
  threshold for a merge cannot work here: the seven cross-incident links scored 0.5857 to 0.7243
  and the twenty-five within-incident links scored 0.6161 to 0.7684 — overlapping, with one pair
  either side of the boundary at 0.7134 and 0.7131. Nor was it *"one weak bridge"*: there were
  **seven**, so no connected-component rule about bridge counts would have separated them either.

  What separates them is in the trap. Incident A is `1.3.6.1.4.1.1271.*` and incident B is
  `1.3.6.1.4.1.2636.*`, disjoint at the enterprise arc, and `scoring.cross_subtree_elements` now
  withholds the *learned* cross-element affinity term from a pair on two different elements in
  two different subtrees. That is `same_oid_root`, registered in `PREREGISTRATION-0.9.0.md` §2.3
  in v0.9.0 and unimplemented for nine releases because it needed an edit to `correlate.py`,
  whose bytes were pinned until this release's brief withdrew the pin (see F135).

  Measured: this scenario `pairwise_f1` 0.6364 → **1.0000**, `ari` 0.0000 → **1.0000**,
  `over_merge_rate` 1.0000 → **0.0000**; the other nine scenarios do not move on any metric and
  `under_merge_rate` stays 0.0000 on all ten. `make eval`'s hash moved `c2e8a0ce…` → `c75b42aa…` (the intermediate `ecab6c45…`, before the baseline was re-cut, is recorded here because the printed table carries the baseline's own numbers, so the re-cut moves the hash a second time)
  and the baseline was re-cut with its reason. **F58/F61 stay open**: `MIN_EDGE_N` is still
  cleared by six ordinary alarms, and this release narrows where that arithmetic is *believed*
  rather than fixing the arithmetic.

  **The limitation, stated**: no corpus scenario contains a ground-truth incident spanning two
  enterprise subtrees on different elements, so the corpus cannot show this gate's cost. The
  nearest measurement is that thirty recurrences of the same genuine cross-vendor pair produce
  `entity_affinity = 0.0000` and a total of 0.4652 against a 0.5 threshold — it does not link
  today either, so the gate removes no capability that currently works. Class affinity is not
  gated, which leaves such a pair a route to linking. **The missing scenario is a real gap in the
  corpus and is not closed here.**

## F77 — the network graph pushed three of its four nodes off the canvas

- **What**: three defects on the one screen no test executes. (1) A node's radius is
  `7 + 2.5 * sqrt(active_alarms)` with **no ceiling**, so a device carrying a storm grows without
  bound — and past `forceCollide(26)`'s own radius, which the layout then reasons with wrongly.
  (2) The force simulation had **no centring force** at all: charge repels at -220, link pulls only
  where an edge exists, collide only pushes apart, and nothing pulled toward the middle. (3) The
  SVG has no `viewBox`, so a node outside the box is simply gone rather than scaled back in.
- **Reproduce**: point a browser at the Network graph of an appliance carrying a busy device and
  read every `circle`'s `r` and whether its box is inside `#graphwrap`.
- **Measured**, on a 1 172 x 460 panel with four devices and ~1 400 active alarms:

  | | radii (px) | nodes on canvas |
  |---|---|---|
  | before | 12, 12, **62.96**, **80.70** | **1 of 4** |
  | + radius capped at 24 | 12, 12, 24, 24 | 1 of 4 |
  | + a centring force | 12, 12, 24, 24 | 3 of 4 |
  | + clamped to the box on each tick | 12, 12, 24, 24 | **4 of 4** |

  The largest circle covered **3.79 %** of the canvas and now covers **0.34 %**. Each step was
  measured on its own, which is how the second and third causes were found — capping the radius
  alone changed nothing about the ejection.
- **Why it matters**: it is the screen whose entire purpose is the relationships between elements,
  and an operator saw one circle. It is also the screen the DOM harness substitutes a recording
  double for, so **no assertion in this repository could have seen it** — `graph.js` says so in its
  own first paragraph, and this is what that sentence costs.
- **Disposition**: **fixed in v0.15.2**. Still not covered by any test, for the reason `graph.js`
  states; the measurement above is the evidence, and a browser is what produced it.

## F78 — MIGRATION.md's own row count has been one behind since v0.15.0

- **What**: the sentence an upgrading operator reads first — *"Six of nineteen have an action; the
  rest are start-the-new-binary"* — sits above a table of **twenty** rows.
- **Reproduce**: parse the table rather than counting by eye, and compare against the sentence:

  ```sh
  python - <<'PY'
  import re, pathlib
  t = pathlib.Path("MIGRATION.md").read_text(encoding="utf-8")
  rows = [l for l in t.splitlines() if re.match(r"^\|\s*v\d+\.\d+\.\d+\s*→", l)]
  print(re.search(r"(\w+) of (\w+) have an action", " ".join(t.split())).group(0), "vs", len(rows))
  PY
  ```
- **Measured**: the same probe run over **every commit that has ever touched the file** agrees at
  each one from v0.5.0, where the sentence was written, until `47157c0` (*release: v0.15.0 — the
  repository*), which added the twentieth row and left the sentence at nineteen. One commit, named
  by bisect rather than by guess.
- **Why it matters**: on its own, a wrong number in a sentence. What it demonstrates is that
  **a release that adds a row does not re-read the paragraph above it** — and this release adds a
  row too. A count nobody recomputes is a count that drifts once per release.
- **Disposition**: **fixed in v0.15.2**, along with the row this release owes. Not guarded by a
  test: the guard would have to know how many rows *ought* to exist, which is the same problem.
  Stated here so the next release knows the sentence is one it has to change.

## F79 — the sole admin can demote itself and permanently lock the appliance

- **What**: two independent defects that compose into a lockout. (1) `POST /api/users/{uid}/role`
  checks that the user exists and nothing else, so an admin may set its own role to `viewer` while
  it is the only admin; the same hole is in `DELETE /api/users/{uid}`, which refuses only
  *self*-deletion. (2) `auth.bootstrap_admin` guards on `count_users() > 0` — **users, not
  admins** — so once any non-admin account exists, a restart never re-bootstraps.
- **Reproduce**: boot a clean appliance; create a second non-admin user (**the control** — it must
  succeed, or a later refusal would be the endpoint being broken rather than the guard working);
  demote the sole admin; then **restart the process**. Both halves are needed: without the restart
  this is a bad interaction, not a lockout.
- **Measured**, by execution on the v0.15.2 tree:

  ```
  CONTROL   POST /api/users  viewer u2        -> 200 {"id":2,"username":"u2","role":"viewer"}
  TREATMENT POST /api/users/1/role  viewer    -> 200 {"status":"role changed"}
  GET /api/users  (same session)              -> 401 authentication required
  GET /api/me     (same session)              -> 401 authentication required
  POST /api/login admin                       -> 200 role="viewer"
  GET /api/users  as that principal           -> 403 insufficient role
  -- restart, same database --
  bootstrap_admin returned a password         -> False
  users in the database    [('admin','viewer'), ('u2','viewer')]
  ENABLED ADMINS REMAINING -> 0     count_users() = 2   <- what bootstrap_admin guards on
  ```

  The role change revokes the caller's sessions, which is correct in itself and is what turns a
  recoverable mistake into an immediate one: the operator is signed out mid-gesture.
- **Why it matters**: there is no CLI recovery command, and a restart does not help. The only
  remedy on the shipped tree is deleting the database — every situation, every learned entity,
  every audit row and the whole feedback dataset. The maintainer has lost an environment to it.
- **Disposition**: **fixed in v0.15.3** (#233, #234). Both halves: a last-enabled-admin invariant
  refused server-side wherever that could stop being true, and `bootstrap_admin` re-guarded on the
  quantity it always meant.

## F80 — the account screen runs 2 443 px off a 390 px phone

- **What**: `.kv` is `grid-template-columns: max-content 1fr`, and the account screen puts the
  principal's whole capability list in one `<dd>` of it. `max-content` is the *unwrapped* width of
  the longest row, so the grid is sized to the capability list laid end to end and the column never
  wraps. Thirty elements sit outside the viewport with no scrollable ancestor.
- **Reproduce**: sign in as admin at 390x844 in a real browser, go to `#/account`, and read the
  bounding box of every element against `document.documentElement.clientWidth`.
- **Measured**, Chromium at 390x844:

  | role | view | elements outside the viewport | worst right edge |
  |---|---|---|---|
  | admin | `account` | **30** | **2 833 px** (viewport 390) |
  | viewer | `account` | 10 | 2 833 px |
  | admin | `timeline` | 6 | left **−9 px** (y-axis labels clipped) |
  | admin | `promotion` | 1 | 489 px (a 64-hex run id) |

  `document.scrollWidth` equals `clientWidth` on every one of them, so **the page does not scroll
  and the content is simply unreachable** — the same shape as F67, on a screen F67 did not look at.
- **Why it matters**: it is the screen V.3 puts the two-factor and recovery declarations on, and
  the screen an operator opens to change their password on the device in their hand.
- **Disposition**: **fixed in v0.15.3** (#237). Not visible to the DOM harness, which has no
  layout: found by a browser, as F67 and F77 were.

## F81 — every interactive control in the top bar is below the touch-target floor

- **What**: the theme button measures **29x23**, the density button **30x23**, the identity link
  **32x19**, and the situation permalink **18x17** — at every width, phones included. Three to five
  controls per view are under 24 px on their short edge.
- **Reproduce**: at any width, measure `getBoundingClientRect()` of every `button`, `a[href]`,
  `input`, `select` and `[tabindex]:not([tabindex="-1"])`.
- **Measured**: 3 controls under 24 px on the leanest view, 5 on `overview` and `labelling`; the
  count is identical at 1440, 820 and 390 px, so nothing about the narrow layout addresses it.
- **Why it matters**: the accessibility floor v0.13.0 set is about *keyboard* reach and it holds.
  Pointer reach was never measured, and this product is now claimed to work on a phone.
- **Disposition**: **fixed in v0.15.3** (#236). One of the four controls — density — was removed
  rather than resized (#235).

## F82 — the account screen told the operator the opposite of what the route does

- **What**: after a successful `POST /api/password` the console rendered *"Password changed. Other
  sessions are unaffected."* The route calls `store.revoke_user_sessions(principal.user_id)`, which
  deletes **every** session that account holds — the caller's included — and its own return value
  says `"password changed; sign in again"`. The console overwrote a true sentence with its negation.
- **Reproduce**: open two sessions for one account, change the password from one, and ask `/api/me`
  from both.
- **Measured**:

  ```
  before: changer /api/me -> 200      other /api/me -> 200
  POST /api/password      -> 200 {"status":"password changed; sign in again"}
  after:  changer /api/me -> 401      other /api/me -> 401
  ```

- **Why it matters**: it is small in blast radius and large in what it says about how a caption gets
  written. `tests/test_auth.py::test_password_change_revokes_all_sessions` has asserted **both**
  sessions die since v0.2.0 — the suite knew, the route's own return string knew, and the screen
  said the opposite for three releases. A caption is not covered by a test that asserts the
  behaviour it describes, and nothing else was ever going to look.
- **Disposition**: **fixed in v0.15.3**, in the same commit as V.2's password surface. Found by
  reading the route while wiring the strength meter, then confirmed by execution rather than filed
  from the reading.

## F83 — the timeline's y axis had thirty pixels for a device name

- **What**: `timeline.js` used one constant, `PAD = 30`, for all four sides of the SVG.
  `d3.axisLeft` draws its tick labels to the **left** of the axis it is translated to, so every
  device name had 30 px and needed about 55.
- **Reproduce**: open the Timeline in a browser at any width and read the bounding box of every
  `text` under `g.axis` against the viewport.
- **Measured**, Chromium: `127.0.0.2` and `127.0.0.3` both at **x = −9**. At 390x844 that is six
  elements outside the viewport with `document.scrollWidth == clientWidth`, so the page did not
  scroll and the axis could not be read at all. After `PAD_LEFT = 82` and a clipped tick label:
  **zero**, at 1440, 820 and 390 px.
- **Why it matters**: the y axis is what makes the drawing a per-device timeline rather than a
  scatter of dots. It is also **the second d3 screen defect this project has found by looking**,
  after F77's three — and like those, no assertion in this repository could have seen it, because
  the DOM harness substitutes a recording double for d3 and has no layout at all.
- **Disposition**: **fixed in v0.15.3** (#246). Still not covered by a test, for the reason
  `graph.js` and `timeline.js` both state in their own first paragraphs; the measurement above is
  the evidence.

## F84 — the threshold a situation's links had to clear was never served

- **What**: `views/situations.js` has passed `threshold=${detail.threshold}` to "Why these were
  grouped" since v0.13.0. `GET /api/situations/{sid}` has never returned that key. The screen's
  own docstring lists *"the threshold the sum had to clear"* among the three things it provides.
- **Reproduce**: read the payload rather than the code — `curl` the route on a live appliance and
  look for the key.
- **Measured**: nineteen keys returned, `threshold` not among them. The rendered sentence was
  *"Every pair below scored above the link threshold."* — grammatical, complete-looking, and
  missing the only number that makes it checkable. The value lives in `scorer_config.threshold`
  and the situation row already names its configuration in `scorer_config_id`, so nothing had to
  be computed: it had to be joined.
- **Why it matters**: principle 2 is that an operator can check the grouping rather than trust it.
  A score of `0.55` with no threshold beside it is a number to trust. It also silently disarmed
  v0.15.3's own redesign, whose summary is built on the **margin** over that threshold — the
  screen would have shipped saying "the threshold was not reported" on every situation.
- **Disposition**: **fixed in v0.15.3** (#247), reading the configuration the situation names
  rather than the active one. Found in a browser: the missing value degraded to a sentence that
  read correctly, which is the failure mode a code review does not catch and a screen does.

## F85 — the container's console was missing five modules, and every test was green

- **What**: `[tool.setuptools.package-data]` listed one glob per directory level — `ui/*.js`,
  `ui/app/*.js`, `ui/app/views/*.js`. v0.15.3 added `ui/app/views/parts/` (#239) and did not add a
  fourth line, so a wheel built the way the **Dockerfile** builds one carried the console minus
  five modules. The container's first page load raised five
  `RuntimeError: File at path … does not exist`, for `why.js`, `verdict.js`, `facts.js`,
  `model.js` and `retention.js`.
- **Why nothing caught it, which is the larger half.** `package-data` is not the only thing that
  decides a wheel's contents: setuptools runs `egg_info` during every build, and
  `include_package_data` then ships whatever `SOURCES.txt` ends up naming. **Two different files
  will each complete a wheel that `package-data` leaves incomplete, and the container has
  neither:**

  1. **`MANIFEST.in`, whose `graft src` names every file under `src/`.** The Dockerfile copies
     `pyproject.toml README.md LICENSE` and `src/` — *not* `MANIFEST.in`. So it is absent from the
     image build and present in **every** build done in this repository, a clean clone and CI's
     included. This is the mask that mattered, and the first draft of this finding missed it.
  2. **`src/netcorenoc.egg-info/SOURCES.txt`**, left by `pip install -e` and excluded by
     `.dockerignore`. Redundant with the first on a developer's machine; sufficient on its own.

  So **every wheel built here was right and the one the container ran was wrong**, and v0.15.3's
  own delivery check — install the wheel, boot it, fetch all 45 declared assets — passed at 45/45
  while measuring a wheel no container can build.

  And a third mask, independent of those two: **the guard that exists for exactly this used the
  wrong matcher.** `test_all_ui_assets_are_covered_by_package_data_globs` matched with `fnmatch`,
  whose `*` crosses `/`. Setuptools expands package-data with `glob`, whose `*` stops at a
  separator.

- **Reproduce**, as a 2x2 over the two completing files, with v0.15.3's globs held fixed. The
  Dockerfile's `COPY` list decides the first column and `.dockerignore` the second, so the last
  row is the container and the first three are every machine this project is developed on:

  ```
  MANIFEST.in  src/*.egg-info | ui/app/views/parts/*.js in the wheel   UI files
  True         True           | 5/5                                    50
  True         False          | 5/5                                    50
  False        True           | 5/5                                    50
  False        False          | 0/5                                    45   <- the container
  ```

  With `ui/**/*` in place all four rows are 5/5 and 50 files. **The first attempt at this
  reproduction copied `MANIFEST.in` into the context and came out green**, which is the same
  mistake as the one being investigated and is why the guard now asserts the file's absence
  instead of merely arranging it.

- **Blast radius, measured on the same globs rather than assumed.** `pip install .` from a source
  checkout: 50/50, the checkout has `MANIFEST.in`. `pip install` of the sdist: 50/50 — the sdist
  excludes `MANIFEST.in` but carries the `SOURCES.txt` that `graft src` produced, which completes
  the wheel built from it. **Only the image build has neither**, so the container was the only
  affected install and every other one was correct under v0.15.3.

  And the matcher, directly:

  ```
  fnmatch("ui/app/views/parts/why.js", "ui/*.js")  -> True     <- what the guard believed
  glob("ui/*.js")                                  -> 1 file, none of them under parts/
  UI files setuptools would not ship: the five under ui/app/views/parts/
  ```

- **Why it matters**: this is **F12 again**, in the same file, guarded by a test written for F12.
  F12 was *"a built wheel shipped only index.html"*; the fix was a glob per level, and a glob per
  level is a rule that must be re-obeyed every time the tree grows — which is the same shape as
  the defect. It also says something sharper about verification: `make qa` was green at 1637
  tests, the release's own artefact check was green at 45/45, and both were measuring a wheel the
  container never builds.
- **Disposition**: **fixed in v0.15.4** (#251). One recursive glob replaces the per-level list; the
  matcher now expands globs the way setuptools does, through one function both it and its
  guard-on-a-guard call, so reverting it turns both red; and a new guard **builds a wheel from a
  Docker-shaped context and looks inside it**, which is the only one of the three that does not
  depend on reasoning about globs at all. That context is now derived from the Dockerfile's own
  `COPY` lines rather than a hand-written list, and refuses to run if either completing file is in
  it — the one way this guard could go quiet is somebody making its context "more realistic".

  `MANIFEST.in` keeps `graft src`: an sdist that could not rebuild the wheel would be the worse
  defect. What had to change is that the *guard* builds without it.

## F86 — the reveal button ate the password field, and the card's own CSS did it

- **What**: on the sign-in card the password input rendered **18 px wide (5 % of the row)** while
  the reveal button took **100 %**, and the two sat 8 px out of vertical alignment. An operator
  could not see the password as they typed it.
- **Cause**: `.login-card input` and `.login-card button` — element selectors, descendant
  combinator — written when the card held exactly one input and one submit button, so "every
  button in this card" and "the card's submit button" were the same set. v0.15.3 composed a
  `PasswordInput` into the card: an input and a reveal button nested in `.pw-field > .pw-row`. The
  descendant selector reached them. `width: 100%` on an item that is also `flex: none` is a base
  size with **shrink factor 0**, so the button claimed the whole row and refused to give any back;
  `.pw-row input`'s `flex: 1` (basis 0) collapsed to nothing beside it. The 8 px was `margin-top`
  on the button against `margin-bottom` on the input, neither intended for a row.
- **Measured** in Chromium at two widths, before and after:

  ```
                 input     button   misaligned   spellcheck
  before  1440   18 px     330 px      8 px        "true"
  before   390   18 px     308 px      8 px        "true"
  after   1440  298 px      28 px      0 px        "false"
  after    390  276 px      28 px      0 px        "false"
  ```

- **Why it matters, beyond the screen**: the stylesheet said the opposite of what it did. The
  comment above `.pw-row` read *"the input keeps the full width the login card gives it"* — an
  intention the CSS never delivered, sitting four lines from the rule that broke it. And the shape
  is **F85's, in CSS**: a rule whose meaning silently widens every time the tree beneath it grows.
  `>` says what it always meant and keeps saying it when the card grows again.
- **Disposition**: **fixed in v0.15.5** (#252). `.login-card > input` / `.login-card > button`; the
  reveal button carries `order: -1` so the icon sits to the left of the field as asked, while
  staying **after** the input in the markup — tabbing out of the username box has to land in the
  password box, not on a toggle. Guarded by
  `test_no_card_styles_a_bare_element_it_does_not_own`, which is scoped to containers that compose
  other components: a leaf styling its own single control is not the defect.

## F87 — one click in three did nothing, and the control never said what it was

- **What**: the theme control took two clicks to change the theme, and its label was wrong the
  whole time.
- **Two independent causes**, and the second is the one that made the first unreadable:

  1. **Three states, two appearances.** The ring was `dark -> light -> system -> dark`. "system"
     is not an appearance, it is a deferral, and it always resolves to one of the two beside it —
     so one transition in every three was a no-op on screen. No ordering of three states over two
     appearances avoids this.
  2. **The control never re-rendered.** `TopBar` read the theme from a **cookie**, which Preact
     cannot observe, and relied on `forceRepaint()` to nudge it. That helper called
     `store.setConnection(store.get().connection)` — passing the setter its own current value, and
     `setConnection` returns early when the value is unchanged. It published nothing. The icon and
     the label were frozen at first render; the only thing moving was `data-theme`, which `apply()`
     writes straight to the document root, never through the framework. The helper also stamped a
     `data-theme-tick` attribute that **nothing has ever read** — not the CSS, not a test.

- **Measured**, six clicks in Chromium at `prefers-color-scheme: light`:

  ```
  before   click 1 dark   click 2 light   click 3 light  <- dead   ... label: "Theme: system." throughout
  after    click 1 dark   click 2 light   click 3 dark            label tracks the state, every click
  ```

- **Disposition**: **fixed in v0.15.5** (#252). The control is a toggle: `nextTheme` returns
  whichever appearance the operator is **not** looking at, resolving "system" through
  `prefers-color-scheme` first. It is now a class component holding its own state — Preact core is
  vendored without hooks (ADR #174), so state means a class — and `forceRepaint` and its unread
  attribute are deleted. `system` remains the default an absent cookie means, and its icon still
  shows until the first click; it is no longer a stop on the ring, and returning to it means
  clearing `ncn_theme`. **That is a deliberate loss**: three states need a menu, and a menu is a
  design decision rather than a bug fix.

## F88 — the password field asked the browser to spell-check the password

- **What**: `<input type="password" … spellcheck="true">` in the shipped DOM, on both password
  fields and the username field, while every source file said `spellcheck="false"`.
- **Cause**: `spellcheck` is an IDL **boolean**. Preact assigns the property, and the non-empty
  string `"false"` is truthy, so the property became `true` and the attribute reflected `"true"` —
  the exact opposite of what the source said. Only `spellcheck=${false}`, the boolean, renders
  `spellcheck="false"`.
- **Why it matters**: spell-checking a password field means some browser builds send its contents
  to a remote spell-check service. It is also the flattest possible illustration of this
  repository's recurring lesson: **the source and the artefact disagreed, and reading either alone
  could not tell you.** It was visible in the served HTML for two releases.
- **Disposition**: **fixed in v0.15.5** (#252), and guarded by
  `test_no_enumerated_dom_attribute_is_passed_as_the_string_false`, which names `draggable` and
  `contenteditable` alongside it because they carry the identical trap.

## F89 — the second move out of a situation records its event and loses its label

- **What**: `feedback` is `UNIQUE (situation_id, verdict)` (F36). A `move` writes its negative half
  through `engine.apply_feedback` as a `split` carrying the departed alarm, so the **first** move
  out of a situation inserts a label and every later one inserts nothing. The gesture is recorded
  in full — `situation_event`, both membership snapshots, the confidence, the provenance — and the
  corpus grows by one row where the operator made two assertions.
- **Measured** (`tests/test_lifecycle.py`, two moves out of one situation):

  ```
  gesture 1   situation_event +1   feedback +1   feedback_id recorded on the event
  gesture 2   situation_event +1   feedback +0   feedback_id NULL
  ```

- **Why it matters**: `asserting_bags` is the quantity this release exists to move, and it counts
  labels. A busy operator restructuring one storm five times contributes one asserting bag, not
  five, so the census under-counts exactly the population that works hardest.
- **Disposition**: **FIXED in v0.16.1**, and by answering the question rather than by dropping the
  index. `PREREGISTRATION-0.16.1.md` §2, ratified before the repair, registers a bag's identity as
  `(situation_id, verdict, bag_key)` where `bag_key` is a digest over the member **set**; migration
  `0015` adds the column and widens the index. The second move now records its own label, and the
  same reproduction with the bag left **unchanged** between the two posts still records one — so
  F36's measured defect (N identical posts, N learning effects) stays fixed exactly where F36
  measured it. Both directions are in `tests/test_bag_identity.py`. The bound traded away is named
  in the amendment rather than discovered later: the cap on one situation's influence moves from
  *two applications* to *one per verdict per distinct membership*.

## F90 — the judge reconstructs the marked set positionally, from live membership

- **What**: `engine/evaluation/promotion_metrics.py::_asserting_bags` rebuilds the operator's
  marked set as `members[:excluded_reconciled]` — the first *n* alarm ids of the situation's
  **current** membership — while the ids the operator actually marked are stored, verbatim, in
  `feedback_exclusion`. Its docstring states the premise that would make this sound
  (*"the positions are the first `excluded_reconciled` members the server itself reconciled"*);
  `Exclusion.marked_positions` returns the positions where the marked ids **occur**, which is not a
  prefix and was never claimed to be. Second half of the same defect: the bag is read from
  `situation_alarm` (live) rather than `feedback_member(source='server')` (the snapshot the label
  was captured against), and `store.situation_members` has no `ORDER BY` while this reader has
  `ORDER BY alarm_id`, so the two orders are not even the same order.
- **Reproduce**: one bag of eight, two members marked, once high and once low. The control is the
  low case — if it disagreed too, the probe would be measuring the harness.

  ```
  PROBE   bag [1..8]  operator marked [7, 8]   judge reconstructed [1, 2]   agree False
  CONTROL bag [1..8]  operator marked [1, 2]   judge reconstructed [1, 2]   agree True
  ```

- **Why it matters**: `AssertingBag.marked` is the input to `asserted_negative_respected_rate`, the
  fourth named quantity of `PREREGISTRATION-0.10.0.md` §2.6(d) and an input to the promotion gate.
  A wrong marked set does not make that quantity noisy — it makes it a measurement of **different
  pairs than the operator asserted**, and it will read as a rate rather than as an error. It has
  been invisible since v0.9.1 for the reason this release exists: `asserting_bags = 0`, so nothing
  has ever reached it. **v0.16.0 is what makes it reachable.**
- **Disposition**: **FIXED in v0.16.1**, under `PREREGISTRATION-0.16.1.md` §1, ratified first. The
  bag is `feedback_member(source='server')` ordered by `position`; the marked set is
  `store.reconciled_marks` — `feedback_exclusion ∩ that snapshot` — which is the same expression
  `reconciliation_drift` recomputes the stored count from, so the count and the set cannot drift
  apart. Re-measured after the repair: **overlap 12 of 12**, and the control (the same bag marked
  low) agrees as it did before, which is what distinguishes a repaired judge from a broken probe.
  The residual limitation — that *which* members a scoped labeller could not observe was never
  recorded — is **F93**, not this.

## F91 — the behaviour record drops a route it cannot address, without saying so

- **What**: `tests/behaviour_identity.py::_request` substitutes path parameters from the seeded
  database and then `if "{" in concrete: return` — the route is skipped with **no line in the
  record**. The harness already has a mechanism for naming what it does not drive (`NOT_DRIVEN`
  writes a `not-driven` line); this branch bypasses it.
- **Measured**, `tests/fixtures/behaviour-identity.txt` as shipped:

  ```
  admin      100 rows
  editor      99 rows      missing: DELETE /api/tokens/{tid}
  viewer      99 rows      missing: DELETE /api/tokens/{tid}
  anonymous   99 rows      missing: DELETE /api/tokens/{tid}
  ```

  Only `admin` can mint a token, so for the other three principals `self.token_id` is `None`, the
  path stays unfilled, and the route leaves no trace.
- **Why it matters**: the record's whole claim is *every route × four principals*. For this route it
  covers one, and the gap is indistinguishable from a route that does not exist. **An
  authorization change on `DELETE /api/tokens/{tid}` for a viewer, an editor or an anonymous caller
  would not move this file** — which is the one thing the record is for. The failure is the shape
  Appendix B names: a guard that stopped guarding, and a count that reads as coverage.
- **Disposition**: **FIXED in v0.16.1**, in its own commit and before any other diff in that
  release, so the three lines it adds are attributable to it and to nothing else. The branch now
  appends `not-driven (unfilled: tid)` rather than returning, and the record moved from
  `33fe1bc0b3193dcf694843c9305e93a085151114df82fe3f3c6ddf9cb2992f05` to
  `9b5a6e75d4d141e86b8fb28a07c65d78cdebd94b63058e0608dcb8e3283499d3` by **exactly three lines**,
  one per principal that cannot mint a token — which is the measurement above, arriving as a diff.
  The entry is kept, per this file's own rule: it is where the reproduction lives.

## F92 — the promotion-path guard names four modules, and the path has five

- **What**: `tests/test_simulation.py::test_no_promotion_path_module_mentions_a_ground_truth_field`
  scans a hand-written tuple — `promotion.py`, `judge.py`, `shadow_cv.py`, `evaluation_folds.py` —
  and calls it *"the four modules the gate actually reads"*. It is not:
  `engine/evaluation/promotion_metrics.py` computes all four of the named quantities the gate reads
  and is not scanned. The list has been hand-maintained since v0.14.0 and a module added to the
  promotion path afterwards joins it only if somebody remembers.
- **Measured**, as this release's eighth mandatory injection. The same defect, injected twice:

  ```
  promotion_metrics.py  + "# situation_key, the generator's own truth key"   3 passed  <- not seen
  promotion.py          + "Injected: situation_key, …"                        1 failed  <- seen
  ```

- **Why it matters**: the guard exists because the simulator knows every event's correct
  `situation_key`, and a label the machine produced may not judge the machine
  (`PREREGISTRATION-0.14.0.md` §1). Its companion, `test_no_runtime_module_can_reach_the_simulator`,
  parses the whole tree and is unaffected — so an *import* is still caught everywhere. What escapes
  is the case this second test exists for: a truth field copy-pasted into a promotion-path module
  that imports nothing.
- **Disposition**: **FIXED in v0.16.1**, by deriving rather than by adding a filename.
  `promotion_path_modules()` walks out from `api/learning/promotion.py` — the module that computes
  the derived inputs and returns the verdict — and keeps every `engine/evaluation/` module the
  import graph reaches. Four became **seven**: `promotion_metrics.py`, `shadow_assertions.py` and
  `shadow_eval.py` join the original four, and a module added to the path afterwards joins without
  anyone remembering.
- **Why the walk stops at `engine/evaluation/`**, measured rather than assumed: the unrestricted
  transitive closure from the entry point is **112 modules**, and four of them mention `entity_key`
  legitimately — `store/entities.py` and three `engine/operate/` modules, where an entity key is a
  real domain concept and not the simulator's truth field. A guard over that set could never be
  green, which is exactly why the original was hand-written. The boundary is named in the test and
  the 112 is the reason it exists.
- A companion guard asserts the derivation is non-empty and names `promotion.py` and
  `promotion_metrics.py` by hand — the vacuity trap `test_the_preregistration_exists` exists for,
  applied to a walk that could silently return the empty set.

## F93 — which members a scoped labeller could not see is a count, so the judge picks the pair set

- **What**: `AssertingBag.hidden` needs alarm **ids**; the corpus stores only two counts —
  `scope_redacted_members` (how many the labeller could not observe) and
  `excluded_reconciled_out_of_scope` (how many of the *marks* were about one of those). The
  identities were deliberately never stored: `LabelScope.hidden_members` is transient by
  construction (v0.9.2, DECISIONS #137). So any reader has to *choose* which members were hidden,
  and `observable_pairs()` then enumerates a pair set that depends on the choice.
- **Reproduce**: a six-member bag, two marks, three hidden, one mark blind — §10's own measured
  case. The registered count is `(m − b) · ((n − m) − (h − b)) = 2`; the *identities* of those two
  pairs are not determined by anything stored, and two readers choosing differently would compute
  the same denominator over different numerators.
- **Measured**, on the reconstruction v0.16.1 replaced: it took the **last `h` members** of the
  bag as hidden, which puts zero hidden members inside the marked set whatever
  `excluded_reconciled_out_of_scope` records — so it computed `m · (n − m − h)` and agreed with
  the registered expression only where that column was 0. v0.16.1's `_hidden` honours `b` and the
  count is now exact; the selection is still arbitrary.
- **Why it matters**: `asserted_negative_respected_rate` is `kept / len(pairs)`. The denominator
  is now right for every row. The numerator counts pairs whose ends were **chosen** rather than
  recorded, so on a bag with a restricted scope the rate is one of several defensible values. It
  is a smaller error than F90 — the pairs are all genuinely `marked × rest` — and it is not zero.
- **Disposition**: open, and **not repaired by inventing a column**. Recording the hidden ids is a
  schema change to `0011`'s evidence boundary and an analytical decision about whether a redaction
  may leave a per-member trace on a label row — the redaction deliberately carries no alarm id
  (F47), and a table that recorded which ids were withheld would be the same disclosure written
  down. It belongs to a release that owns the evidence boundary, with a plan.

## F94 — MIGRATION.md has no row for the release that changed the state machine

- **What**: the upgrade table ends at `v0.15.4 → v0.15.5`. v0.16.0 added migration `0014`, renamed
  every situation status an operator sees (`open | closed | merged` → `new | open | resolved`) and
  rewrote `resolution` for every historical row — and the one document an operator reads before
  upgrading says nothing about it.
- **Reproduce**:
  ```sh
  grep -c '^| v' MIGRATION.md          # 25
  grep -n 'v0.16.0' MIGRATION.md       # nothing in the table
  ```
- **Measured**: 25 rows, the last naming v0.15.5, against a tree at v0.16.0 with fifteen
  migrations. The prose above the table — *"Two of twenty-five ask you to do something"* — was
  arithmetically correct, which is why nothing looked wrong: **the count matched the rows, and the
  rows were a release behind.**
- **Why it matters**: this is F78 recurring one release later, and F78's own repair added the
  sentence *"it counts rows, not sections; recount it when you add one"* — which counts what is
  present and cannot notice what is absent. A guard that checks a table against `docs/plans/
  releases.md` would; none exists.
- **Disposition**: **the two missing rows are added in v0.16.1** (v0.16.0's and this release's) and
  the arithmetic is restated. The *guard* is not written here: deriving the table's membership from
  the release chain is a change to `tests/test_documentation.py`'s subject, and this release's
  claim-marker check already owns that seam — recorded so the next release starts from a
  measurement rather than from a third recurrence.

## F95 — a UI guard attributed a write by filename, and the situation card moved

- **What**: `tests/test_security_ui.py::view_writes` decided which screen owns a component module
  by looking for `from "./{stem}.js"` — a **one-level, same-directory** import. It also built
  `component_sources` by concatenating every module under `app/views/` whose source contained the
  substring `from "./`, which is nearly all of them: the guard read as total and was total by
  accident rather than by derivation.
- **Reproduce**: split a writing component one directory deeper than its screen. v0.16.1 did
  exactly that, moving the situation card to `views/parts/card.js`:
  ```sh
  python -m pytest -q tests/test_security_ui.py
  ```
- **Measured**:
  ```
  app/views/parts/lifecycle.js issues writes but is neither a registry view nor imported by one,
  so no capability governs it. A write nothing owns is a write nothing gates.
  ```
  `situations.js` imports `./parts/card.js` and `card.js` imports `./lifecycle.js`, so the
  one-level scan found no owner for the module that issues **all five** operator gestures.
- **Why it matters**: it failed loudly here, which is the good case. The bad case is the mirror
  image and it was reachable: two of the three guards beside it read
  `views/situations.js` **by name** and asserted about the held card and the labelling payload
  contract — both of which moved. A guard keyed on a filename passes green on a file that no
  longer contains what it is asserting about, which is Appendix B's first trap in a third place.
- **The first repair widened it too far, and the injection that found that is this release's**:
  walking *every* local import made a screen's composed source reach `app/session.js`, where
  `can()` is **defined** — so every writing screen appeared to gate itself because a utility three
  hops away contained the string. Measured: deleting `classes.js`'s own `can("label.write")` left
  the whole suite **green**, which is the same class of defect one repair later.

  ```
  UI-5 injection, first repair   `const editable = true;`   56 passed   <- not seen
  UI-5 injection, bounded walk   `const editable = true;`   1 failed    <- seen
  ```

- **Disposition**: **FIXED in v0.16.1.** Ownership is the transitive closure of the import graph
  from each registry view, resolved by path and **bounded at `app/views/`**: a screen gates itself
  in its own module or in a part it owns, and a helper it imports gates nothing.
  `composed_source(view_id)` is what the three source-shape guards read. Issued as a finding rather
  than absorbed into the card split, because the defect is older than the split and would have
  outlived it — and the second measurement above is kept because a repair that had to be repaired
  is the more useful half of the record.

## F96 — `/favicon.ico` 404s on every page load, and the one-line fix is CSP-forbidden

- **What**: `index.html` declared no icon, so every browser asked for `/favicon.ico` and the
  appliance answered 404. Present at v0.15.5 and at v0.16.0; recorded in
  `docs/plans/v0.16.1-visualisation.md` §5 as *"harmless, pre-existing"*.
- **Reproduce**: load the console with the network panel open, or
  ```sh
  curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/favicon.ico   # 404
  ```
- **Measured**: one 404 per page load, per browser tab, forever. Harmless, and it is the kind of
  line that trains an operator to ignore the network panel.
- **Why it is not the one-liner it looks like**: the obvious repair is
  `<link rel="icon" href="data:image/svg+xml,…">`, and **this appliance's CSP forbids it**. A
  browser fetches a favicon as an image, `CSP` declares `img-src 'self'`, and a `data:` URI is not
  `'self'` — so that repair trades a 404 for a silent CSP violation and an icon that never appears.
  Nothing about the 404 says this, which is why it survived two releases as *"trivial"*.
- **Disposition**: **FIXED in v0.16.1**, as the only thing the policy permits: `ui/favicon.svg`,
  served from this origin through the same compile-time allowlist as every other asset, linked from
  `index.html`. The CSP is unchanged — `tests/test_security_ui.py::test_csp_is_unchanged_and_
  forbids_inline` still asserts that not one directive moved.

## F97 — a permalink to a situation the default tab excludes renders nothing at all

- **What**: `views/situations.js` opens on the **New** tab (DECISIONS #254) and a deep link
  (`#/situations/12`) calls `store.expand(sid)`. The card is expanded in the store and the list is
  filtered by tab, so a permalink to a situation in any state but `new` expanded a card the list
  did not contain: **no card, no error, no explanation** — an ordinary-looking New tab with the
  linked situation absent. The permalink exists to be *"shareable during an incident"*, and the
  most shareable situation is the one somebody has already touched, which is exactly the one that
  is no longer `new`.
- **Reproduce**, in a browser, with a control — a fresh context per case, because a hash-only
  navigation does not remount the screen and would hide it:
  ```
  CONTROL (status new)       #/situations/30 -> card present=True,  expanded=['30']
  TREATMENT (status open)    #/situations/31 -> card present=False, expanded=[]
  ```
- **Why it matters**: it is silent. Every assertion in this repository passes — the DOM harness
  drives views from captured payloads and never follows a permalink to a situation whose state
  disagrees with the tab, and no API is wrong. This is the sixth consecutive release in which a
  defect was visible only in a browser, and the seventh entry in this file whose reproduction is a
  screenshot rather than a stack trace.
- **Disposition**: **FIXED in v0.16.1**, and by the mechanism this release had already built for a
  neighbouring reason: a deep-linked situation is **pinned** (DECISIONS #267), so it appears where
  the operator is, carries its own state badge, and is released by collapsing it or choosing a
  tab. Introduced in v0.16.0 with the tabs; found here because a browser was driven, which is the
  only reason it was found at all.

## F98 — the API source corpus is a non-recursive glob behind a floor a subset already clears

- **What**: `tests/apisource.py` gives four text-scanning guards their corpus — F28 (no role
  comparison outside `rbac.py`), F34 (every mutating route below admin resolves scope), F39 (every
  mutating handler reaches the transaction helper) and the scorer-panel caveat. It builds that
  corpus from `PKG_DIR.glob("*.py")`, which does **not** descend, and asserts only that the result
  exceeds `MIN_SOURCE_CHARS = 60_000`. The seven non-route modules under `api/` are 74 640
  characters on their own, so moving the twelve route modules into a subdirectory would have
  dropped every route from the corpus and left all four guards green over source containing no
  routes at all. `MODULE_ORDER`'s "an unplaced module is an error" check does not see it either: it
  compares against the same non-recursive glob, so a module that moved out of the glob's reach is
  not unplaced, it is invisible.
- **Reproduce**, on the v0.16.1 tree:
  ```sh
  python -c "
  from pathlib import Path
  import netcorenoc.api
  d = Path(netcorenoc.api.__file__).resolve().parent
  flat = [p for p in d.glob('*.py') if not p.name.startswith('routes_')]
  print('machinery only:', sum(len(p.read_text()) for p in flat), 'chars; floor is 60000')"
  ```
- **Measured**: `machinery only: 74398 chars; floor is 60000`. The floor is cleared by 24 % with
  every route module absent.
- **Why it matters**: it is F92's shape one level up — a guard whose *scope* is written as a path
  expression that a legitimate refactor silently narrows. The four guards it feeds are the
  perimeter's text-level guarantees, and the release that moves the routes is exactly the release
  that would have retired them without one assertion going red.
- **Disposition**: **FIXED in v0.16.2** (DECISIONS #278), in the commit that moves the routes: the
  walk is `rglob`, and the floor is raised to a figure the machinery alone cannot clear. Found by
  reading every guard that names `api/` before moving anything, which is the only reason it was
  found — no test could see it.

## F99 — an integer severity above rank 4 renders as `low`, with no upper bound

- **What**: `engine/correlate/severity.py::_candidate_ranks` returns `kind="int"` with the varbind's
  **raw integer** as the rank when the values are not in the bundled vocabulary, bounded only by
  `SEVERITY_MAX_DISTINCT = 8` distinct values. Nothing constrains the magnitude, so an NE whose
  severity varbind reads 10, 20, 30 produces `severity_rank` 10, 20 and 30. `ui/app/format.js`
  matches ranks 0-2 by name and sends everything else to the `LOW` band, so all three render as
  *low* — including whichever one the appliance ranked most severe.
- **Reproduce**:
  ```sh
  python -c "
  from netcorenoc.engine.correlate.severity import _candidate_ranks
  print(_candidate_ranks({'10': 4, '20': 4, '30': 4}))"
  ```
- **Measured**: `('int', {'10': 10, '20': 20, '30': 30})` — ranks 10, 20 and 30, all three of which
  the console renders identically.
- **Why it matters**: a vendor that numbers severity 1-10 rather than by the bundled tokens gets a
  console that says every alarm is low, and the appliance's own ordering — which it validated
  against observed lifetimes before committing to it — is discarded at the last step. It is not
  reachable on any corpus scenario (0 of 2 252 alarms resolve a severity at all), which is why it
  has never been seen.
- **Disposition**: open, unfixed, and **deliberately so**. The repair is a normalisation from an
  arbitrary integer scale onto the five rendered bands, and deciding what that normalisation is —
  linear, rank-order, or an operator declaration — is v0.16.3's question about the same field.
  Issued in v0.16.2 (DECISIONS #276).

## F100 — an operator sees a raw OID for 46 of the 48 alarm classes a real corpus produces

- **What**: `alarm_class.name` is written from `known_oids.trap_name(oid)`, which answers only for
  the **standard** traps, and `alarm_class.vendor` from `known_oids.vendor_of(oid)`, which answers
  for any enterprise OID. `ui/app/format.js::alarmName` reads
  `class_label || class_name || class_oid` — the operator's label, then the standard-trap name, then
  the OID. There is no `class_label` until an operator writes one and no `class_name` for a vendor
  trap, so the third term is what an operator actually reads, and the vendor the appliance **has
  already resolved** appears nowhere in that chain.
- **Reproduce**: replay all ten corpus scenarios through a live appliance and read the table:
  ```sh
  python -c "
  import asyncio, sys; sys.path[:0] = ['tests', 'src', 'tools']
  from pathlib import Path
  from netcorenoc.store import Store
  import authutil, corpus_census, util
  async def main():
      store = Store('.demos/f100.db'); await store.open()
      engine, queue, _ = await authutil.make_env(store)
      for i, p in enumerate(sorted(Path('eval/corpus').glob('*.json'))):
          await util.drive(engine, queue, corpus_census.scenario_events(p, 1.7e9 + i * 3600))
      async with store.lock:
          cur = await store.conn.execute('SELECT vendor, name FROM alarm_class')
          rows = await cur.fetchall()
      print(len(rows), sum(r[1] is not None for r in rows), sum(r[0] is not None for r in rows))
      await store.close()
  asyncio.run(main())"
  ```
- **Measured**: **48 classes, 2 with a name, 46 with a vendor.** The two named are `linkDown` and
  `linkUp`. Every other class — Ciena, Huawei, Juniper, ZTE, Nokia, Cisco, Arista, H3C, Axis,
  Alcatel-Lucent — renders in the console as `1.3.6.1.4.1.2011.5.104.1`.
- **Why it matters**: it is not a storage defect and the columns are not unwritten — **that reading
  was checked and is wrong**, which is why this entry exists in this shape. It is a *fallback* whose
  last resort is reached 96 % of the time while a human-readable fact the appliance already holds
  sits one column away and is served to a different screen.
- **Disposition**: open, **not fixed here and deliberately not**. Two repairs are available — put the
  vendor into `alarmName`, or let an operator name the class — and choosing between them is exactly
  v0.16.3's question. Fixing the cheap one first would settle it by accident. Issued in v0.16.2.

## F101 — five of twenty test citations in `src/` named a test that does not exist

- **What**: a module that claims a property is checked cites the guard by name —
  `` `tests/test_store.py::test_x` `` — twenty times across `src/netcorenoc`. **Five of those
  twenty resolved to nothing.** The worst is `store/situations.py`, whose comment on `LIVE` has
  said since v0.16.0 that `tests/test_store.py::test_every_live_situation_query_uses_the_one_
  fragment` *"reads this module to assert nothing spells it out a second time"*. No such test
  existed anywhere in the tree, so the single-source property was a promise wearing a guarantee's
  clothes for two releases. Two more named the right test in the wrong file, one named a test that
  had been renamed, and one was correct but **wrapped across a line break** mid-identifier, so no
  reader and no tool could follow it.
- **Reproduce**:
  ```sh
  python -c "
  import ast, re
  from pathlib import Path
  cite = re.compile(r'tests/(test_[a-z0-9_]+)\.py::(test_[A-Za-z0-9_]+)')
  for p in sorted(Path('src/netcorenoc').rglob('*.py')):
      for mod, name in cite.findall(p.read_text()):
          f = Path('tests') / f'{mod}.py'
          names = {n.name for n in ast.walk(ast.parse(f.read_text()))
                   if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)} if f.is_file() else set()
          if name not in names:
              print('DANGLING', p, mod, name)"
  ```
- **Measured**, on the v0.16.1 tree: five dangling — `store/situations.py` (the `LIVE` guard, which
  never existed), `store/situation_events.py` × 2 (both live in other modules under other names),
  `engine/model/confidence.py` (wrong file *and* wrong name), and
  `crosscutting/rbac/tables.py` (correct, wrapped across two lines).
- **Why it matters**: it is #201's dangling-decision-pointer in a second register, and worse. A
  decision citation that dangles points at missing *reasoning*; a test citation that dangles points
  at a missing *check*, and a reader who follows it finds nothing while the property goes on being
  assumed. This is precisely the shape Appendix B calls *"where you write 'a test that guarantees
  X', ask whether you would know how to write that test"*.
- **Disposition**: **FIXED in v0.16.2.** The two guards `situations.py` promised are written; the
  three misdirected citations are repointed at the tests that exist; the wrapped one is reflowed.
  And `tests/test_documentation.py::test_every_test_cited_in_src_resolves_to_a_test_that_exists`
  is the sibling of the decision-citation guard, so the next one fails at review rather than
  surviving two releases — demonstrated red by a citation to a test that does not exist, with the
  restored tree as its control.

## F102 — two runtime paths were written as a count of `.parent`s, and moving a module broke one

- **What**: `api/routes_static.py` resolved the console's directory as
  `Path(__file__).parent.parent / "ui"`, with a comment from v0.7.2 explaining that the package
  split *"gains one `.parent` to resolve to the same directory"*. v0.16.2 moved that module one
  level deeper into `api/routes/` (DECISIONS #278), and the expression silently repointed at
  `src/netcorenoc/api/ui/` — a directory that does not exist. **Every static route answered 500 and
  the console did not load at all.** `store/types.py` computed `MIGRATIONS_DIR` the same way, from
  the same v0.7.3 reasoning, and was still correct only because nothing had moved it yet.
- **Reproduce**, on the v0.16.1 tree, without moving anything:
  ```sh
  python -c "
  from pathlib import Path
  import netcorenoc.api.routes_static as s
  print('would resolve to', Path(s.__file__).parent.parent.parent / 'ui', 'if this module moved one level deeper')
  print('actual UI dir:  ', s.UI_DIR, s.UI_FILE.is_file())"
  ```
- **Measured**: two such expressions in the runtime package, and no others. After the move, eight
  tests in `test_security_ui.py`, four in `test_behaviour_identity.py` and the whole static surface
  went red with `FileNotFoundError: .../api/ui/index.html`.
- **Why it matters**: a relative-parent count is a path written as a **number**, and it is wrong
  the moment the module moves — which is exactly when nobody is looking at it. Nothing in the move
  itself could see it: the imports all resolved, `mypy --strict` was clean, and only driving the
  real server found it. That is the same shape as F85 (the container's console missing five modules
  while every test was green).
- **Disposition**: **FIXED in v0.16.2.** Both resolve from `netcorenoc.__file__` — the package's own
  location, which is right from anywhere in the tree — and
  `tests/test_architecture.py::test_no_runtime_path_is_derived_by_counting_parents` refuses the
  third, demonstrated red by restoring the `store/types.py` form with the repaired tree as its
  control. One `.parent` is still allowed: a module's own directory is a fact about the file, not a
  count of steps to somewhere else.

## F103 — the tap-target floor excludes the one control an operator ticks most

- **What**: `style.css:247` reads
  `button, select, input:not([type="checkbox"]):not([type="radio"]) { min-height: var(--tap); }`.
  F81 installed `--tap: 28px` with the rule *"every interactive control is at least this on its
  short edge"*, and the selector excludes exactly the control that rule matters most for: the
  **member checkbox** in a situation's card, which is what decides the `excluded_ids` a partial
  split sends. Measured in a browser at 390 px, each renders **13 × 13 px** — less than a quarter
  of the floor's area, in a column of eight, in the gesture whose whole contract is that the
  appliance records only pairs a human actually marked.
- **Reproduce**, in a browser as an editor at 390 px, expanding any situation card:
  ```js
  [...document.querySelectorAll('input[type="checkbox"]')]
    .map(e => e.getBoundingClientRect())
    .map(r => `${Math.round(r.width)}x${Math.round(r.height)}`)
  ```
- **Measured**: `["13x13", "13x13", "13x13", "13x13", "13x13", "13x13", "13x13", "13x13"]` at all
  three widths, for the editor. A viewer is offered no checkboxes at all, which is why the
  measurement is role-specific.
- **Why it matters**: a mis-tick on a 13 px target is not a cosmetic annoyance — it writes a human
  judgement about a pair no human judged, which is exactly what
  `test_ui_invariants.py::test_a_partial_split_sends_exactly_the_marked_ids_and_no_others` exists
  to protect and cannot see. That guard asserts the client sends **what was ticked**; it says
  nothing about whether the operator could tick what they meant. Found in a browser, which is the
  eighth consecutive release in which that sentence is true.
- **Disposition**: **FIXED in v0.16.4**. The exclusion is deleted: `input[type="checkbox"]` and
  `input[type="radio"]` now take `--tap` on **both** edges, and the member checkbox measures
  **28 × 28 px** at all three widths. The more useful half of the repair is the guard.
  `test_ui_invariants.py::test_every_declaration_control_clears_the_tap_floor_at_all_three_widths`
  **passed over these 13 px controls in v0.16.2 and v0.16.3**, because the normaliser that read the
  floor's selector flattened `input:not([type="checkbox"]):not([type="radio"])` down to `input` and
  reported inputs covered — the exclusion that *was* the defect was the exact substring it threw
  away. The reading now lives in `tap_floor_tags`, which refuses to count any part carrying a
  negation: the question is *"does the floor reach every control of this kind"*, and any `:not(`
  means the honest answer is no. Demonstrated red by restoring the exclusion, with the repaired
  tree as its control. Issued in v0.16.2, fixed in the release that owns the shell.

## F104 — an operator-declared name carries a raw address past the field-shaping axis

- **What**: `FIELD_RULES` coarsens `ip`, `device_ip`, `device` and `derived_name` below `editor`,
  and its own comment records why a label is exempt — *"free text a person typed, like a device
  label, and a label passes through"*. That is true of where the string **came from** and false of
  what it **contains**. `device_label`, `class_label` and `operator_name` have no rule at all, so an
  editor who names a device after its address hands every viewer the fourth octet the same response
  coarsens two fields away. It is commit `8609962` — *"the derived name carried a raw address past
  both shaping axes"* — in the declared register, and worse, because a declared name is arbitrary
  text rather than a name the appliance composed.
- **Reproduce**: replay one corpus scenario, declare a label containing the device's address, and
  read the body as a viewer:
  ```sh
  python -c "
  import asyncio, sys; sys.path[:0] = ['tests', 'src', 'tools']
  from pathlib import Path
  from netcorenoc.store import Store
  import authutil, corpus_census, util
  async def main():
      store = Store('.demos/f104.db'); await store.open()
      engine, queue, app = await authutil.make_env(store)
      p = sorted(Path('eval/corpus').glob('*.json'))[0]
      await util.drive(engine, queue, corpus_census.scenario_events(p, 1.7e9))
      async with store.lock:
          cur = await store.conn.execute('SELECT id, ip FROM device ORDER BY id LIMIT 1')
          dev = dict(await cur.fetchone())
          cur = await store.conn.execute('SELECT id FROM situation LIMIT 1')
          sid = int((await cur.fetchone())[0])
      ed = await authutil.client_as(app, 'editor')
      await ed.post('/api/labels', json={'kind': 'device', 'id': dev['id'],
                                         'label': f\"core-sw at {dev['ip']}\"})
      v = await authutil.client_as(app, 'viewer')
      print('viewer, situation:', dev['ip'] in (await v.get(f'/api/situations/{sid}')).text)
      print('viewer, graph:    ', dev['ip'] in (await v.get('/api/graph')).text)
      await store.close()
  asyncio.run(main())"
  ```
- **Measured**: `True` and `True` — the viewer receives `device_ip: "127.0.0.0/24"` and
  `device_label: "core-sw at 127.0.0.10"` in the same body. **Control**: with the label deleted,
  both read `False`, so it is the declaration carrying the address and not a broken coarsener.
  `operator_name` leaks identically on `GET /api/situations` and `GET /api/situations/{sid}`.
- **Why it matters**: this release puts declared text on four screens, so a hole that existed on two
  endpoints was about to exist on all of them. The rule it breaks is not a new one — v0.16.1
  established that a string *containing* addresses needs the same rule the addresses have, and
  `coarsen_situation_name` was written for exactly this and applied to exactly one field.
- **Disposition**: **FIXED in v0.16.3** (DECISIONS #287). All four declared-text fields join
  `_COMPOSITE` under `("editor", _COARSEN)`, demonstrated red by removing the rule with the
  repaired tree as its control.

## F105 — two screens render a vendor column that nothing has ever written

- **What**: `device.vendor` and `ne.vendor` are declared in `0001` and `0003`, and the only writers
  of either row insert them as a literal `NULL` — `store/devices.py::device_id` and `::ne_id` both
  say `VALUES (?, NULL, ?, ?)`, and no `UPDATE` anywhere sets the column. Two screens render it
  anyway: `views/graph.js:266` gives the busiest-devices table a **vendor** column titled *"inferred
  from the enterprise arc of the OID"*, and `views/entities.js:81` prints `ne.vendor` beside the
  element's name. The tooltip is the giveaway — an enterprise arc is a property of a **trap OID**,
  which is `alarm_class.vendor`, a different table. The text was copied from the screen where it is
  true to a screen where the column it describes is never populated.
- **Reproduce**: replay all ten corpus scenarios and count:
  ```sh
  python -c "
  import asyncio, sys; sys.path[:0] = ['tests', 'src', 'tools']
  from pathlib import Path
  from netcorenoc.store import Store
  import authutil, corpus_census, util
  async def main():
      store = Store('.demos/f105.db'); await store.open()
      engine, queue, _ = await authutil.make_env(store)
      for i, p in enumerate(sorted(Path('eval/corpus').glob('*.json'))):
          await util.drive(engine, queue, corpus_census.scenario_events(p, 1.7e9 + i * 3600))
      async with store.lock:
          for t in ('device', 'ne'):
              cur = await store.conn.execute(
                  f'SELECT COUNT(*), COUNT(vendor) FROM {t}')  # nosec
              print(t, await cur.fetchone())
      await store.close()
  asyncio.run(main())"
  ```
- **Measured**: `device (25, 0)` and `ne (25, 0)` — 25 rows each, **zero** with a vendor, after
  2 252 alarms across 48 classes and every scenario the corpus has. `alarm_class.vendor`, by
  contrast, resolves for 46 of 48.
- **Why it matters**: it is a column an operator can read as *"the appliance could not identify this
  device"* when the truth is *"nothing ever tried"*, which is the exact failure `format.js`'s own
  header forbids for severity — *"a blank cell would read as 'no severity' rather than 'not learned
  yet'"*. It is also the shape F84 had: a field served to a screen that no writer fills.
- **Disposition**: **FIXED in v0.16.4** (DECISIONS #292), by deletion. The measurement that decided
  between the two repairs is the one this finding lacked: **25 elements and 0 vendors after 2 252
  alarms**, because no writer has ever set the column since v0.1.0 — so inferring a vendor is a new
  correlation feature and not a repair. `vendor` leaves `/api/graph` nodes, `/api/entities` and
  `/api/entities/{ne_id}`, and `device_vendor` leaves every alarm row of `/api/situations/{sid}`;
  the four server-side projections that fed them are gone with the renders. **The columns stay in
  the schema**, so nothing is dropped and nothing needs backfilling. This finding also **understated
  itself**: it named two render sites and there were **three** — the graph node's SVG `<title>`
  printed *"unknown vendor"* on hover for every node ever drawn, which no assertion reached because
  the DOM harness substitutes a double for d3. Issued in v0.16.3.

## F107 — the warning banner carries the trap allowlist to every viewer, past the shaping axis

- **What**: `/api/stats` computes every enumerating counter over the in-scope set so that
  out-of-scope activity *"cannot move a scoped viewer's numbers and become a volume oracle"* — the
  handler's own comment, F32's rule. `out["warnings"] = all_warnings()` is then appended **after**
  that reasoning and passes through no shaping at all. `runner.receiver_warnings` interpolates the
  allowlist verbatim (`f"...not in the trap allowlist ({allowlist!r})"`), `stats.read` is a
  **viewer** capability, and the console renders the list in a banner above the work area on every
  screen. It is commit `8609962`'s shape once more — a string *containing* addresses reaching a role
  the coarsener protects two keys away — and F9 already records that the allowlist reveals security
  posture, which is why `_print_bootstrap_banner` prints a **count** and not the entries.
- **Reproduce**: one scenario replayed, an allowlist set, three denied datagrams, then read
  `/api/stats` and `/api/graph` as each role in the same session:
  ```sh
  python - <<'PY'
  import asyncio, sys; sys.path[:0] = ['tests', 'src', 'tools']
  from pathlib import Path
  from netcorenoc.api import create_app
  from netcorenoc.ingest.receiver import ReceiverStats
  from netcorenoc.main import Engine
  from netcorenoc.runner import receiver_warnings
  from netcorenoc.store import Store
  import authutil, corpus_census, util
  ALLOWLIST = "10.20.30.0/24,192.168.77.5"
  async def main():
      store = Store('.demos/f107.db'); await store.open()
      queue = asyncio.Queue(); engine = Engine(store, queue); await engine.start()
      await authutil.make_users(store)
      p = sorted(Path('eval/corpus').glob('*.json'))[0]
      await util.drive(engine, queue, corpus_census.scenario_events(p, 1.7e9))
      stats = ReceiverStats(); stats.denied = 3
      app = create_app(engine, warnings=lambda: receiver_warnings(stats, ALLOWLIST))
      for role in ('viewer', 'editor', 'admin'):
          c = await authutil.client_as(app, role)
          body = (await c.get('/api/stats')).json()
          graph = (await c.get('/api/graph')).json()
          ips = sorted({n['ip'] for n in graph.get('nodes', []) if n.get('ip')})[:1]
          print(role, 'allowlist in body:',
                any(ALLOWLIST in w for w in body.get('warnings', [])), '| graph ip:', ips)
          await c.aclose()
      stats.denied = 0
      c = await authutil.client_as(app, 'viewer')
      print('control (denied=0):',
            any(ALLOWLIST in w for w in (await c.get('/api/stats')).json()['warnings']))
      await store.close()
  asyncio.run(main())
  PY
  ```
- **Measured**: `viewer allowlist in body: True | graph ip: ['127.0.0.0/24']`, and the same `True`
  for editor and admin. **Control**: with `denied = 0` the warning is not produced and the string is
  absent (`False`) — so it is the warning carrying the addresses, not a broken coarsener. The
  viewer is shown `127.0.0.0/24` for a device it can see and, in the same session, the estate's real
  management prefixes in prose.
- **Why it matters**: v0.16.4 gives the warning list a **permanent home** — a bell an operator opens
  on any screen — so a string that was a transient banner becomes a surface. Directive 6 binds any
  new control that renders operator text to the shaping axis, and this is text the axis never saw.
  `coarsen_situation_name` cannot help: it is whitespace-token-wise and `'10.20.30.0/24,192.168.77.5'`
  is one token with quotes and a comma.
- **Second half, recorded and NOT fixed**: `stale_situation_warnings` counts idle-active situations
  over the **whole estate** and reaches a scoped viewer unchanged, so the number moves with activity
  that reader may not see — F32's volume oracle through the same unshaped key. The repair is a
  per-scope count taken where the sweep already runs, which is engine work rather than shell work.
- **Disposition**: **the disclosure half is FIXED in v0.16.4** — the warning names the allowlist's
  **entry count** instead of its entries, following `_print_bootstrap_banner`'s own precedent
  (#227), demonstrated red by restoring the interpolation with the repaired tree as its control. The
  oracle half is **open**; issued in v0.16.4.

## F108 — a permalink followed from inside Situations changes the address and opens nothing

- **What**: `views/situations.js` reads its deep link once, in `componentDidMount`. A hash change
  from `#/situations/38` to `#/situations/41` is a same-document navigation: the router publishes
  the new fragment, `resolve()` returns the same view id, the component instance survives, and
  `componentDidMount` does not run again. The address bar says `#/situations/41`, the card for 41
  stays closed, and the card for 38 stays open. `widgets.Loader` has had the repair since v0.13.0 —
  `componentDidUpdate(previous) { if (this.routeKey(previous) !== this.routeKey(this.props)) …}` —
  and this screen does not use it. Appendix B's *"a method one call away from being used"*.
- **Reproduce**, in a browser as an editor, with three ids that exist:
  ```js
  const open = () => [...document.querySelectorAll('.sit.expanded')].map(e => e.dataset.sid);
  // A, the control: a FULL load of the address.
  location.hash = '#/situations/38'; location.reload();
  // …then, without reloading:
  location.hash = '#/situations/41';           // B
  // …and again, leaving the screen first:
  location.hash = '#/overview'; location.hash = '#/situations/41';   // C
  ```
  reading `open()` after each.
- **Measured**: `A -> ['38']`, `B -> ['38']` with `location.hash === '#/situations/41'`,
  `C -> ['41']`. So the address is honoured on a load and after a remount and ignored in between,
  which is the one case that happens during an incident: an operator already on Situations pastes a
  colleague's link.
- **Why it matters**: the permalink is the sharing mechanism — `card.js` calls it *"a link to this
  situation alone, shareable during the incident"* — and F97 already repaired the other half of it
  (a link to a situation the default tab excludes). This is the same promise broken by a different
  mechanism, and it is silent: no error, no empty state, just the previous card.
- **Disposition**: **FIXED in v0.16.4** (DECISIONS #297). `componentDidUpdate` re-reads
  `params[0]`, pins and opens it, using `Loader`'s existing route-key comparison rather than a
  second one. Demonstrated red by removing the hook, with the repaired tree as its control.

## F109 — the frozen column keeps the row's identity for a viewer and is blank for an editor

- **What**: DECISIONS #237 chose horizontal scroll with the first column frozen over dropping
  columns and over cards, on the stated ground that *"the row keeps its identity (device, or id)
  beside whatever the operator scrolled to"*. The rule is implemented as
  `table.data th:first-child, table.data td:first-child { position: sticky; left: 0 }` — the
  **first** column, whatever it happens to be. In a situation's member table the first column is
  the mark checkbox for an editor and the device for a viewer, so the guarantee holds for the role
  that cannot act and fails for the role that can. It is the same shape as F103: a rule written for
  a column, applied to a position.
- **Reproduce**, in a browser at 390 px, expanding a situation card as each role, scrolling the
  member table fully right and reading what is left at the frozen edge:
  ```js
  const t = [...document.querySelectorAll('table.data')].find(t =>
    [...t.querySelectorAll('thead th')].some(th => th.textContent.trim() === 'instance'));
  t.parentElement.scrollLeft = t.parentElement.scrollWidth;
  [...t.querySelectorAll('tbody tr:first-child td')]
    .filter(td => getComputedStyle(td).position === 'sticky')
    .map(td => td.textContent.trim())
  ```
- **Measured**, before: `viewer -> ["127.0.0.0/24"]` and `editor -> [""]`, with `1` and `active`
  the cells beside the editor's blank one. **The viewer is the control** — same table, same width,
  same release, and it reads correctly — so the failure is the first column's *identity*, not the
  freezing.
- **Why it matters**: an editor at a phone width is the operator this release exists for, and the
  row they are acting on is the one whose identity disappears. Marking a checkbox that names no
  device is the same hazard F103 named from the other end: a human judgement recorded about a pair
  the human could not identify.
- **Disposition**: **FIXED in v0.16.4** (DECISIONS #293). The member table freezes the mark **and**
  the device below 720 px, the mark column takes a declared 44 px so the second column's offset is
  a number rather than a guess, and the editor's frozen edge now reads `127.0.0.2`. Issued and
  closed by the release that measured it.

## F110 — Bug 2's family: a sentence running into the `<code>` after it, on two admin screens

- **What**: `htm` drops a whitespace-only run between a text node and an element, so a template
  that wraps a line between prose and an inline element renders them as one word. Bug 2 is the
  instance a maintainer reported (`by admin` + `2m` reading as `admin2m`); scanning for its **shape**
  rather than its location found three more, two of them pre-existing:
  * `views/parts/facts.js:45` — *"The sufficiency floors have no write path.**asserting_bags** ≥ 50"*
  * `views/parts/facts.js:47` — *"changes the gate's inputs. See**docs/ROADMAP.md**."*
  * `views/audit.js:80` — *"Verification runs offline, not from this console.**python -m
    netcorenoc audit verify** walks the chain…"*
  and one written **by this release**, in the timeline's own new zone caption:
  *"Times on this axis are in**Asia/Tokyo** (+09:00 from UTC)"* — three commits after repairing
  Bug 2, which is the measurement of how easy this is to write.
- **Reproduce**, in a browser as an admin, on `#/settings` and `#/audit`:
  ```js
  [...document.querySelectorAll(".work .structural-note")]
    .map(n => n.textContent.replace(/\s+/g, " ").trim())
  ```
- **Measured**, before: `"The sufficiency floors have no write path.asserting_bags ≥ 50 …"` and
  `"Verification runs offline, not from this console.python -m netcorenoc audit verify walks …"`.
  After: a space in each. **Control**: the same scan over `views/parts/model.js:136`, which has the
  identical *template* shape — `</b>` then a newline then `<span>` — and reads correctly, because
  the span's own text begins with a space. So it is the missing character and not the line break.
- **Why it matters, and why the guard is narrow**: the same textual shape between two *elements* is
  usually correct, because the container is a flex row whose `gap` separates them — twenty such
  sites exist in this console and nineteen are fine. A guard that flagged those would be noise, and
  noise is how a guard stops being read. What can never be right is a sentence running into the
  element after it, and that is what
  `test_ui_invariants.py::test_no_template_glues_a_word_to_the_inline_element_after_it` matches.
  Both admin screens are ones the new notification bell links to, so this release put more traffic
  on them.
- **Disposition**: **FIXED in v0.16.4**. Four sites take an explicit `${" "}`; the guard is
  demonstrated red by removing one and green with it. Issued and closed by the release that
  scanned for it.

## F111 — the disclosure panels render 26 px wide at every width, and the fix's own comment says otherwise

- **What**: `style.css` gives `.disclosure-panel` `width: min(24rem, calc(100% - 2 * var(--space-3)))`
  under a comment reading *"The containing block is `.topbar`, so `100%` is a width the panel can be
  clamped against"*. It is not. `.disclosure` — the wrapper two rules above — also carries
  `position: relative`, and an absolutely positioned box resolves percentages against the **nearest**
  positioned ancestor. That is the 28 px opener, so the expression computes to `min(384px, 4px)` and
  the panel renders **26 px wide**. Every warning wraps to roughly one character per line.
- **Reproduce**, in a browser at any width, as any role, pressing the bell:
  ```js
  const p = document.querySelector("#noticePanel");
  ({ width: p.getBoundingClientRect().width,
     scrollH: p.scrollHeight, clientH: p.clientHeight,
     anchor: (() => { for (let n = p.parentElement; n; n = n.parentElement)
       if (getComputedStyle(n).position !== "static") return n.className; })() });
  ```
- **Measured**, Chromium at 390, 820 and 1440 px — **identical at all three**: panel `26 x 390`,
  the notice text box `0 px` wide and up to `4 259 px` tall, `scrollHeight 7 732` inside
  `clientHeight 388`, anchor `disclosure`. The three warnings the demo appliance raises are 79, 119
  and 271 characters and not one of them is readable.
- **Why it matters, and why nothing caught it**: this is v0.16.4's flagship control and its whole
  purpose is that warnings an operator could previously only glimpse in a banner are now somewhere
  they can return to and read. `test_ui_invariants` has no layout engine and never could see it.
  The live pass measured control sizes and viewport overflow — and **a 26 px panel overflows
  nothing**, so it came back clean. The comment asserting the anchor was written in the same commit
  as the rule and the assertion was never checked against a rendered box. It is the shape Appendix B
  warns about, with the brief replaced by my own note: *a claim that measurement refutes*.
- **Disposition**: **FIXED in v0.16.5** (DECISIONS #300's release, no decision of its own — a defect
  repaired, not a choice made). `.disclosure` is `position: static`; `.topbar` is the anchor it was
  always documented to be; both panels open from the bar's right edge. Guarded by
  `test_ui_invariants.py::test_the_disclosure_panel_is_anchored_to_the_bar_and_not_to_its_own_opener`,
  which asserts over the **rule** rather than a rendered width — no element between the panel and
  `.topbar` may be positioned — because that is the part a headless harness can check. Demonstrated
  red by restoring `position: relative` on `.disclosure`, with the repaired tree as its control.
  Measured after: panel **338 px**, text box **291 px**, nothing clipped, no scrolling needed.
  Issued and closed by the release that was told to look at it.

## F112 — F110's element-to-element exemption rests on a premise nothing checks, and generated content is invisible to `textContent`

- **What**: `test_no_template_glues_a_word_to_the_inline_element_after_it` (F110's guard) exempts an
  element-to-element pair across a newline, and states its ground: *"the container is a flex row
  whose `gap` separates them — twenty such sites exist and nineteen are fine."* **Nothing checks
  that the container is a flex row.** v0.16.6's own new markup is the twenty-first site and the
  first where the premise is false: `<span class="metric-name">…</span>\n<b>…</b>` inside
  `p.health-sub`, which is `display: block` with no `gap`. It rendered `p95 latency0.0000 s`.
  **And the first two repairs were both wrong, which is the half worth keeping.** A
  `margin-right` on the name fixed the pixels and left `textContent` glued — so a screen reader
  announced `p95 latency0.0000 s` and an operator pasted that into a ticket. A `·` separator
  written as `content: " · "` on `.metric + .metric::before` did the same one level up:
  `0.0000 strap rate`, `0accepted 0refused`. **Generated content and margins are invisible to
  `textContent`, so a fix that only moves pixels leaves the accessible text broken.**
- **Reproduce**: against a live appliance with the v0.16.6 console, in a browser:
  ```sh
  # with the margin/pseudo-element form of the fix in place
  node -e 'x' # no: this needs a layout engine. In Chromium's console, on #/overview:
  #   document.querySelector('.health-sub').textContent
  ```
  The guard itself is reproducible without a browser:
  ```sh
  .venv/bin/python -m pytest -q tests/test_ui_invariants.py \
      -k no_template_glues_a_word -p no:cacheprovider      # green over the defect
  ```
- **Measured**: the guard passed over all three forms. Rendered `textContent`, in order of repair:
  `'p95 latency0.0000 strap rate0.00 /s…'` (no fix) → `'p95 latency 0.0000 strap rate 0.00 /s…'`
  (margin: name fixed, separator still glued) → `'p95 latency 0.0000 s · trap rate 0.00 /s…'`
  (explicit `${" "}` and a real `<span class="metric-sep">`). Found in a browser at 390 px; no
  assertion in this repository saw any of it.
- **Repair**: v0.16.6 fixes its own markup — the space and the separator are both real DOM nodes.
  The **guard** is not repaired, and that is the open half: it should either check that an
  element-to-element pair's container establishes a gap, or stop claiming that it does. A guard
  whose exemption is justified by a property it never reads is F51's shape in a new place — the
  scope of the exemption widens silently as markup is added.
- **Disposition**: **open**, guard half. The markup half is fixed in v0.16.6. Deliberately not
  fixed here: rewriting F110's guard to resolve a CSS container for every candidate pair is a
  stylesheet-parsing problem, and directive 12 keeps a fix out of a feature release. The finding is
  the record; a later release owns the guard.

## F113 — F110's guard asked "am I inside a template literal?" with a parity count, and nested templates made it blind

- **What**: the guard decided whether a match was inside markup with
  `before.count("`") % 2`, which assumes **at most one template is open**. This console nests them
  constantly — `${cond ? html`…` : null}` and `rows.map((r) => html`…`)` are its two commonest
  shapes — and **two open templates give even parity**, so the guard skipped the site in silence.
  It was not a narrow miss: closing the hole immediately exposed **three real sites**, one written
  by v0.16.6 and **two shipped since v0.13.0 on the admin scorer screen**.
- **Reproduce** — the guard's blindness, then the defect it was hiding:
  ```sh
  # 1. The parity count at the site v0.16.6's live pass found on screen.
  .venv/bin/python - <<'PY'
  import re
  from pathlib import Path
  src = Path("src/netcorenoc/ui/app/views/parts/evidence.js").read_text(encoding="utf-8")
  at = src.index("The most recent verdict is")
  print("backticks before it:", src[:at].count("`"), "->",
        "odd" if src[:at].count("`") % 2 else "EVEN (so the old rule skipped it)")
  PY
  # 2. The defect the hole was hiding, on a screen shipped three releases ago.
  .venv/bin/python -m pytest -q tests/test_ui_invariants.py \
      -k a_hardening_only_value -p no:cacheprovider
  ```
  The second command's scenario returns `refusalText`; print it to see the rendering.
- **Measured**: at the `evidence.js` site, **10 backticks, even** — the outer `html`` still open and
  an inner one just opened, which is two. The shipped scorer refusal rendered
  `the project floor is1 s.Your value was not applied and nothing was sent…`; repaired it reads
  `the project floor is 1 s. Your value was not applied…`. Both taken through the DOM harness's
  `submitForm` scenario, which is the same one `test_a_hardening_only_value_cannot_be_lowered…`
  has driven since v0.13.0 — **it asserts `"not applied" in text` and that substring survives the
  glue**, which is why a guard-shaped defect and an assertion-shaped one both missed it.
- **The first repair attempted was wrong, and the measurement said so.** It blanked comments, on
  the theory that their backticks were the cause. Comments in that file contribute **60** — an even
  number — so they had never affected the parity at all. The real mechanism is nesting.
- **Repair**: **fixed in v0.16.6.** Parity is replaced by a scanner that walks the source tracking a
  stack of template and `${…}` contexts, so a match counts only when the innermost context is a
  template; comments are still blanked first, because a backtick in prose about code is not a
  delimiter. The three sites it exposed are fixed in the same commit.
- **Disposition**: **closed by v0.16.6**, and the entry is kept because the reproduction is the only
  record of what the guard could not see. Fixed inside a feature release deliberately, against
  directive 12: the repaired guard makes the suite red, so the alternative to fixing three
  one-token whitespace glues was weakening the guard that found them.
- **What it says about guards generally**, which is why this is worth an entry rather than a line in
  the CHANGELOG: F110's guard was written in the release that found F110, and its scope test was
  never itself tested. Together with **F112** — whose exemption is justified by a container property
  it never reads — this is twice in one guard. A guard's *scope* deserves the same demonstration as
  its *rule*: `test_the_element_tag_check_goes_red_on_a_backticked_stray_tag` exists for exactly
  that reason one directory away, and has no counterpart here.

## F114 — the composition guard counted only the charts it already knew about, and its denylist did not hold the word "score"

- **What**: `tests/test_ui_invariants.py::test_the_four_named_quantities_are_drawn_as_four_and_never_composed`
  passed while a fifth line chart titled **"Gate score"**, plotting the arithmetic mean of the four
  named quantities of `PREREGISTRATION-0.10.0.md` §5, rendered on the Judge & promotion screen.
  Prime directive 3, refused by seven releases of guards in the store, the engine and the
  pre-registration documents, was green on the one surface an operator reads. **Two independent
  causes**, either of which alone lets the chart through:
  1. the count assertion was `len(quantity_charts) == 4` over charts **whose label starts with one
     of the four names**, so a fifth chart of any other name never entered the set being counted.
     `== 4` could not move;
  2. the composite refusal was a hand-written denylist — `("quality", "composite", "overall score",
     "index")` — and *"gate score"*, *"combined"*, *"aggregate"* and *"health"* all pass it.
- **And its scope was one file.** `test_the_console_may_only_chart_a_registered_quantity` read
  `views/parts/evidence.js` alone, while `views/parts/verdict.js` declares its own `QUANTITIES`
  with the same four — a fact that guard's own docstring cited. A fifth entry added to
  `verdict.js` was caught by **nothing but the byte-identity pin**, which is re-pinned every
  release by construction and is therefore not a guard.
- **Reproduce** — add the chart, then watch the whole file stay green:
  ```sh
  # In views/parts/evidence.js, after the QUANTITIES chart grid, add a Series titled "Gate score"
  # whose values are the mean of the four challenger rates. Then:
  .venv/bin/python -m pytest -q tests/test_ui_invariants.py -m "" -p no:cacheprovider
  ```
- **Measured**: with the injection applied, **78 of 78** UI-invariant tests passed, and the DOM
  harness printed the chart list with the composition in it:
  ```
  [line] Over-merge rate. Latest challenger: 0, champion: 0.
  [line] Under-merge rate. Latest challenger: 0, champion: 0.
  [line] Split-bag intact rate. Latest challenger: 1, champion: 1.
  [line] Asserted-negative respected rate. Latest challenger: 1, champion: 1.
  [line] Gate score. Latest gate score: 0.
  ```
- **Fix**: the refusal now asks the opposite question. Not *"is this title on a list of bad
  words"* but **"is every chart drawn from `promotion.metrics` one of the quantities the plan
  registers?"** — the registered set derived from `promotion.QUANTITY_NAMES` through the console's
  own declarations, asserted equal in both directions. A name nobody registered fails whatever it
  is called. And the scan that finds those declarations walks `ui/app` rather than naming a file,
  so a third module declaring a fifth quantity is found without the test being edited.
- **The guard's scope is now demonstrated, which is what this file had and this one did not.**
  `test_the_quantity_scan_reaches_every_module_that_declares_one` drives the scan's reach, and
  `test_the_quantity_scan_would_find_a_fifth_declaration_in_a_module_it_has_never_seen` drives its
  pattern against a module that does not exist — so what is proved is the reach, not today's file
  set. Narrowing the scan back to one file turns both red.
- **Disposition**: **closed by v0.16.7**. Three injections, each red with a control that held: the
  Gate score chart; a fifth quantity added to `verdict.js` rather than `evidence.js` (which fires
  **both** repaired guards); and the scan narrowed back to `evidence.js` alone.
- **What it says about guards generally**: this is the third consecutive finding in which **the
  rule was right and the set of things it looked at was smaller than the rule claimed** — F112's
  exemption rests on a container property nothing reads, F113's scope was defeated by nesting, and
  this one's was one filename long. It is also this project's fourth **denylist standing in for a
  derived set** (F92, F98, two in v0.15.1). Both patterns are in Appendix B of the brief that
  produced this release, and both caught it anyway.

## F115 — `/api/stats` and the `/api/events` stream assembled the same payload twice, and the console reads the one nothing compares

- **What**: two route modules each built the live statistics object for themselves — the same
  counters, the same scoping, the same engine numbers — and nothing in this repository compared
  them. They agreed until v0.16.7 added the severity census to `situations/read.py`, which is **not**
  the surface the console reads: `store.js` fills `state.stats` from the `/api/events` update
  stream, so the Overview's new band rendered *"— critical of an unread count"* on an appliance
  whose census was correct one route along.
- **Why nothing saw it**: `/api/events` is in the behaviour record's `NOT_DRIVEN` set — a stream has
  no single response to hash — and the DOM harness captures route payloads rather than the stream.
  So the only surface that could show the drift was a browser, and only because the panel was
  written to say *"not measured"* rather than *"0"* when the block is missing. **The honest
  fallback is what made the defect visible**; a panel that defaulted to zero would have rendered
  four confident zeros and nobody would have looked.
- **Reproduce**, on the tree before the repair:
  ```sh
  # Both blocks exist, and only one of them has the census.
  grep -n "await store.stats()" src/netcorenoc/api/situations/read.py src/netcorenoc/api/situations/events.py
  ```
- **Measured**: the two assemblies were **14 lines each**, differing only in that `/api/stats` adds
  `ingest_gaps` and `open_ingest_gaps`. The console's live figures come from the stream on every
  screen: `store.js` sets `state.stats = update.stats` and nothing else writes it.
- **Fix**: `src/netcorenoc/api/situations/livestats.py` — one `live_stats()` both routes call, with the two
  members that genuinely differ kept at the call site so the difference is visible where it is
  made. `tests/apisource.py::MODULE_ORDER` and `tests/test_structure.py::SUBMODULES` gain the
  module, so the source-scanning guards keep covering the package.
- **Disposition**: **closed by v0.16.7**. Repaired inside a feature against directive 12, for the
  same reason F113 was: the feature is wrong without it. Adding the census to the second copy would
  have shipped the defect with one more line in it.
- **What is still open**: nothing compares the two surfaces. The repair removes today's drift by
  removing the duplication, but a future key added to one caller's post-assembly block would drift
  again, and `NOT_DRIVEN` still means no gate watches the stream. A test that subscribes to
  `/api/events`, takes one frame and compares its `stats` against `GET /api/stats` minus the two
  gap members would close it, and is **not** written here.

## F117 — the hostile-payload fixture stopped reaching network elements four releases ago, and nothing went red

- **What**: `tests/uifixtures.py::_label_everything` pushes the XSS payload onto *"every device and
  class"* through the real label route, and **throws every response away**. Migration `0016`
  renamed `kind='device'` to `kind='ne'` in v0.16.3 and `LabelIn.kind` became
  `Literal["ne", "class", "severity"]`, so **every one of those writes has been a 422 since
  v0.16.3** — silently. UI invariant 4 has since been demonstrated on alarm-class labels only,
  which is half the coverage its own docstring claims.
- **Why nothing saw it**: the invariant's own control — *"did the payload reach the DOM at all?"* —
  is `payloadInTextNodes > 0`, and the **class** labels still land, so the control stayed green on
  half the fixture. This is Appendix B's *"a pin whose coverage shrinks silently"*, in a fixture
  rather than a pin.
- **How it was found**, which is the part worth keeping: an injection aimed at the NE-label render
  path in `views/entities.js` came back **green**. Appendix B says *suspect the injection first*,
  and it was the fixture — there was no NE label to render.
- **Reproduce**, on the tree before the repair:
  ```sh
  # Print the captured hostile fixture's node and class labels.
  # Every node and entity comes back label=None; every class carries the payload.
  ```
- **Measured**: `/api/graph` nodes `id=1 label=None`, `id=2 label=None`; `/api/entities`
  `127.0.0.2 label=None`, `127.0.0.3 label=None`; `/api/classes` id 1, 2 and 3 all carrying
  `<img src=x onerror=alert(1)><script>…`.
- **Fix**: `kind="ne"`, and **every response asserted 200**. A fixture that ignores a status code
  is a fixture that can stop doing its job without anything going red — which is the general
  lesson, and it is the same one F115 records one layer up.
- **Disposition**: **closed by v0.16.7**. With the fixture repaired, the NE-label injection is
  **red** and its control holds. Repaired during Phase 6 rather than deferred, because prime
  directive 8 requires each of the five UI invariants to be demonstrated red under its own
  injection and invariant 4 could not be demonstrated on that path at all.

## F116 — `unitText` prints `1 alarms`

- **What**: `chartdata.unitText(1, "alarms")` renders `1 alarms`. Every `Bars` chart carrying a
  count unit shows it whenever a bar reads one — the Overview's *"Busiest 5 elements"* since
  v0.16.6 and its severity band since v0.16.7.
- **Reproduce**:
  ```sh
  .venv/bin/python -m pytest -q tests/test_ui_invariants.py -m dom \
      -k a_band_that_was_graded -p no:cacheprovider   # then print the rendered bar values
  ```
- **Measured**: driven in Chromium against a live appliance with three declared severities, the
  band read `▲ critical 1 alarms` beside `◆ major 500 alarms`.
- **Disposition**: **open**. Not fixed here (directive 12): it is a grammar defect in the shared
  chart vocabulary, not in this release's feature, and `format.js::plural` already holds the rule
  `unitText` would have to call. The fix is one line in `chartdata.js` and it moves every chart in
  the console, so it belongs in a commit of its own with the pins that move with it.

## F118 — the 400-line module guard covers `src/` and `ui/` and not `tests/`, and 31 files there are over it

- **What**: `tests/test_architecture.py` enforces `MAX_MODULE_LINES = 400` over
  `src/netcorenoc/**/*.py` (`_modules()`) and over `ui/**/*.js` (`javascript_modules()`). Nothing
  applies it to `tests/`, and the rule it encodes — *a module owns one noun or one decision*
  (`architecture.md`) — is not a claim about where a file lives. `tests/test_ui_invariants.py` is
  **4 048 lines**, ten times the limit the same repository enforces one directory away.
- **Why it matters**: the guard's own comment says a module over ~250 lines is a smell and over 400
  is debt with a named owner. A 4 048-line test module is where a guard goes to hide: F114 was a
  composition guard whose denylist let a chart through, and it lived in this file. The larger the
  module, the likelier the next one.
- **Reproduce**:
  ```sh
  .venv/bin/python - <<'PY'
  import pathlib
  over = {p.name: len(p.read_text().splitlines())
          for p in pathlib.Path("tests").rglob("*.py")
          if len(p.read_text().splitlines()) > 400}
  print(len(over), "of", len(list(pathlib.Path("tests").rglob("*.py"))), "files over 400 lines")
  for n, c in sorted(over.items(), key=lambda kv: -kv[1]): print(f"  {c:5} {n}")
  PY
  ```
- **Measured**: **31 of the 90 files under `tests/` exceed 400 lines** — a third of the directory.
  The top of the distribution: `test_ui_invariants.py` 4 048, `test_governance.py` 1 509,
  `test_upgrade.py` 1 473, `test_dataset.py` 1 323, `test_declaration.py` 1 195,
  `test_evidence_boundary.py` 1 063, `test_architecture.py` 1 057, `test_shadow.py` 968,
  `test_documentation.py` 938; the tail runs down through `test_simulation.py` at 405.
  `behaviour_identity.py` — the instrument this release leans on hardest — is itself 550.
- **Disposition**: **open**. Not fixed here (directive 12, and Part VII.7): extending the guard to
  `tests/` would need a debt allowlist with **31** entries on the day it was installed, which is the
  `DEBT_ALLOWLIST`-arrives-full shape #91 warns about, and at 34 % of the directory the honest
  reading is that the rule was never meant to apply here rather than that the directory is in debt.
  It is a decision with an owner — either the rule is scoped to `src/` and `ui/` deliberately and
  says so in `architecture.md`, or a ratchet is installed at today's measured ceiling and walked
  down — and v0.17.0 is a release whose first two movements change no behaviour, so it records the
  finding and stops.
- **Note on how this was found**: the first draft of this entry said *"nine of 89"*, taken from the
  last ten lines of a `wc -l | sort -n` rather than from a count. The number was wrong by 22.
  Appendix A's rule — *incrementing a number is not measuring it* — applies to a finding's own
  evidence as much as to a release's.

## F119 — the guard whose job is "the UI tree is enumerated" was blind to `.well-known/` disappearing

- **What**: `tests/test_security_ui.py::test_the_ui_tree_is_exactly_what_is_declared` compared the
  console's top level as `top_level - {".well-known"} == {…}` and then checked that directory's
  contents under `if well_known.exists():`. **Subtracting an absent member is a no-op**, so the set
  comparison passes whether `ui/.well-known/` is present or gone, and the conditional then skips its
  contents for the same reason. The one guard whose stated purpose is *"the tree is not merely small,
  it is enumerated"* could not see the disappearance of a directory the appliance serves a route
  from.
- **Why it matters**: `GET /.well-known/security.txt` is a real route — pinned in
  `test_architecture.ROUTE_ORDER_BASELINE` and recorded in the behaviour record — and RFC 9116 is why
  it exists. Losing the file makes that route a 500. It is also the one directory `pyproject.toml`'s
  `ui/**/*` glob cannot match, because `**` does not cross a leading dot, which is why it needs its
  own `package-data` line (F85's neighbour). A directory that needs a special case in packaging and
  is invisible to the tree guard is the combination that ships a broken wheel.
- **Reproduce** (against the guard as it stood before this release):
  ```sh
  mv src/netcorenoc/ui/.well-known /tmp/wk
  .venv/bin/python -m pytest -q tests/test_security_ui.py -k ui_tree    # 1 passed
  mv /tmp/wk src/netcorenoc/ui/.well-known
  ```
- **Measured**: with `ui/.well-known/` moved away, the pre-fix guard reported **1 passed**. The same
  injection against the repaired guard reports **1 failed**, naming the missing member.
- **Disposition**: **fixed in v0.17.0**, in a commit of its own that changes no behaviour. The
  membership is now required rather than subtracted, and the directory's contents are **derived from
  `STATIC_ASSETS`** — what the appliance actually serves — so the two sides of the comparison are
  the two things that must agree, instead of a literal repeated in a second place.

## F120 — the release-claim guard covers `<!-- release-claim -->` markers and not prose, and `docs/README.md` had drifted twice

- **What**: `tests/test_documentation.py` enforces *"exactly one answer to what is release X, across
  every live document"* — but only against `<!-- release-claim: vX.Y.Z = key -->` markers and the
  element tags inside a document that carries one. `docs/README.md`'s index table names release
  numbers in **prose**, in a column nothing reads, and two of its three forward rows were wrong:
  `plans/cartridge.md` was labelled **v0.16.0** when the release table had said **v0.17.0** since
  v0.15.3 (#249), and `plans/archetypes.md` was labelled **v0.17.0** when the table had said
  **v0.18.0** since the same edit.
- **Why it matters**: `docs/README.md` is the first document a newcomer opens — v0.17.0 made it the
  reader's entry point on purpose (#323) — so it is the worst place in the tree to carry a stale
  answer. The guard's own docstring says the rule is about *every live document*, and its
  implementation is about every live **marker**. That is the F112/F113 shape once more: the rule is
  right and its scope is narrower than its sentence.
- **Reproduce** (against the tree before this release):
  ```sh
  grep -n 'plans/cartridge.md\|plans/archetypes.md' docs/README.md   # v0.16.0 and v0.17.0
  grep -n 'cartridge\|Archetypes' docs/plans/releases.md             # v0.17.0 and v0.18.0
  ```
- **Measured**: two of the three forward-looking rows in `docs/README.md` disagreed with the release
  table, and had done since v0.15.3 — **four releases**, through two renumberings, with the claim
  guard green throughout.
- **Disposition**: **partly fixed in v0.17.0.** Both rows are corrected, and the renumbering of #336
  is reflected in them. The **guard is not extended**, and that is deliberate (directive 12): making
  it read prose means deciding what a release number looks like in a sentence, which is a regex over
  English and the wrong instrument. The honest fix is to give `docs/README.md`'s table real claim
  markers, or to stop it naming releases at all and let it link to the table — a decision with an
  owner, not something to bury in a renumbering commit.

## F121 — the derived `SUBMODULES` could be replaced by a hand-written list and every guard stayed green

- **What**: v0.17.0 replaced `tests/test_structure.py`'s hand-written `SUBMODULES` with
  `sorted(_source_modules())` and installed four guard-the-guard tests (#326). **All four call
  `_source_modules()` directly.** So the derivation was checked and the *constant the tests actually
  iterate* was not — and overwriting `SUBMODULES` with `["api", "store", "main"]` left the whole
  module green while `test_every_submodule_resolves` fell from **128 parametrized cases to 3**.
- **Why it matters**: this is the exact defect #326 was written to fix, reintroduced one line away
  from the fix. `SUBMODULES` feeds a `@pytest.mark.parametrize`, so **its length is that test's
  coverage**, and a shorter list is not a failure — it is fewer tests, which pytest reports as
  success. Appendix B's *"a pin whose coverage shrinks silently"*: `UI_SIZES` lost five files because
  the re-pin helper intersected with existing keys, and every test over `UI_SIZES` iterated
  `UI_SIZES`. Deriving a set is not sufficient; the iterated thing has to **be** the derivation.
- **How it was found**: by injecting into the release's own new guard during Phase 5, as the
  "a new test that violates the Phase 2 convention" injection. It came back **green**, and Part IX's
  rule — *when an injection comes back green, suspect the injection first* — turned out to be wrong
  here in the most useful way: the injection was correct and the guard was not.
- **Reproduce**:
  ```sh
  python - <<'PY'
  import pathlib; p = pathlib.Path("tests/test_structure.py"); s = p.read_text()
  p.write_text(s.replace("SUBMODULES = sorted(_source_modules())", 'SUBMODULES = ["api", "store", "main"]'))
  PY
  .venv/bin/python -m pytest -q tests/test_structure.py    # before the fix: 21 passed
  ```
- **Measured**: the injection reported **21 passed** against the guard as first written, and
  **1 failed — "it holds 3 names; the tree holds 128"** against the repaired one.
- **Disposition**: **fixed in v0.17.0**, in the release's own verification phase.
  `test_submodules_is_the_derivation_and_not_a_list_someone_wrote` asserts the constant equals the
  derivation, with the count asserted separately because two empty collections satisfy an equality.

## F122 — the lab health-checked an appliance it had not started, and drove it for two minutes

- **What**: `testbed/run_local.py` started the appliance and then waited for `/healthz` to answer 200.
  It never checked that the answer came from **its own** appliance. During v0.17.0's live pass an
  appliance from an earlier session still held port 8080, so this run's appliance failed to bind and
  exited, `wait_for_health` succeeded against the stranger, and both NE agents spent **two minutes**
  sending traps into a database this run had never opened.
- **What it looked like**: `appliance healthy in 0.0 s`, two agents reporting their source addresses
  normally, and a lab database with **zero rows**. Nothing anywhere said why. The `0.0 s` was the
  only tell, and it reads as good news.
- **Why it matters**: this is the same shape as the source-address fallback the testbed was already
  built to refuse — a component that carries on plausibly when its premise is false — and it is worse
  in one way: the traps went *somewhere*. A lab pointed at a colleague's appliance, or at a real one,
  is not a broken lab; it is a lab quietly writing into something else.
- **Reproduce**:
  ```sh
  python -m http.server 8080 --bind 127.0.0.1 &     # anything holding the port
  python testbed/run_local.py --demo --cycles 1     # before the fix: "healthy in 0.0 s", empty lab
  ```
- **Measured**: with a stranger on 8080, the run reported healthy in **0.0 s** and produced a
  database with 0 alarms and 0 devices. With the fix, it refuses before starting anything:
  `PortAlreadyServingError: TCP port 8080 is already in use`.
- **Disposition**: **fixed in v0.17.0**, found by the live pass, in the phase that exists to find
  exactly this. `refuse_a_foreign_appliance` probes **both** ports before anything starts, and
  `wait_for_health` additionally fails if the appliance it is waiting for has exited.
- **The first fix was wrong and the injection caught it.** It asked whether anything answered
  `/healthz` with a 200 — and a plain `http.server` on 8080 answers **404**, which is not a 200, so
  the check declared the port free and the injection walked past it. The premise is *"can this run
  bind the ports"*, so the check is now a bind probe, and it covers the **trap** port too: a lab whose
  traps land in a stranger's receiver looks healthier than one whose console does not load.

## F123 — the entity discriminator promoted the ITU perceived-severity column, and six ONUs became one alarm

- **What**: `varbind_profile` scores each varbind as a candidate *entity discriminator* and promotes
  the winner. On a lab NE it promoted **`1.3.6.1.2.1.118.1.2.2.1.4`** — the column carrying X.733
  perceived severity — because two distinct values across several alarm classes is exactly the shape
  a discriminator has. The consequences are not subtle:
  * the appliance **created four entities named after severities**. `entity` rows 3-6 on NE 1 carry
    `key_source = 1.3.6.1.2.1.118.1.2.2.1.4` and keys `cleared`, `critical`, `major`, `minor`. Those
    rows assert that four things exist inside that OLT. They do not.
  * alarms raised after the promotion are **deduplicated by severity**. The alarm row with id 28 reads
    `instance='major'`, `class=1.3.6.1.4.1.2011.6.128.1.1.2.2`, `count=6` — **six different ONUs, all
    reporting loss of signal, collapsed into one alarm row** because they shared a severity word.
  * and the field is then permanently disqualified from *being* severity:
    `severity.severity_candidate` excludes any OID in `entity_oids`.
- **Why it matters**: this is not a severity bug with a correlation side effect; it is a
  **correlation bug**. An operator looking at that estate sees one ONU alarm where six ONUs are down,
  and an entity list containing four things that are not equipment. It is also the sharpest possible
  statement of why bundled standard knowledge is not a convenience: given the most standardised
  severity field in SNMP, an appliance that knows nothing typed it as an identifier.
- **Reproduce**:
  ```sh
  rm -rf testbed/state testbed/logs
  .venv/bin/python testbed/run_local.py --demo --cycles 14 --hold-s 10 --settle-s 12
  .venv/bin/python - <<'PY'
  import sqlite3
  c = sqlite3.connect("testbed/state/testbed.db"); c.row_factory = sqlite3.Row
  for r in c.execute("SELECT id, ne_id, level, key, key_source FROM entity WHERE level>0"):
      print(dict(r))
  for r in c.execute("SELECT id, instance, count FROM alarm WHERE ne_id=1 AND count>1"):
      print(dict(r))
  PY
  ```
- **Measured** (14 cycles, 370 traps, 196 raises → 29 alarm rows): entity rows 3-6 keyed
  `cleared`/`critical`/`major`/`minor`, all `key_source = 1.3.6.1.2.1.118.1.2.2.1.4`, confidence
  0.658. Alarm row id 28: `instance='major' count=6`. The same column on NE 1 shows `role='entity'`,
  `n_obs=230`, `n_distinct=2` in `varbind_profile`. **Control**: on NE 2 the same OID is `role=None`
  — so the promotion, not the OID, is what disqualifies it there; NE 2 fails the severity test for a
  different reason (`n_obs=140` against `SEVERITY_MIN_OBS=200`).
- **Disposition**: **open, recorded, not fixed in v0.17.1** (DECISIONS #342). The mechanism for the
  fix already exists — `varbind_profile._SKIP_OIDS`, whose comment reads *"standard framing varbinds
  are never entity discriminators"* — and the defect is that this field is not in it. It is not fixed
  here because both available keys are blocked: keying on the **OID** needs an OID no reachable
  source can verify (#337, both registries 403), and keying on the **value vocabulary** would
  disqualify varbinds in the shipped corpus — **2 338 corpus varbind instances carry X.733 tokens** —
  moving entity inference on the corpus and `make eval` with it, against prime directive 5. The fix
  needs a pre-registration because it changes what promotion metrics are computed against.

## F124 — closed-alarm lifetime evidence is capped by estate size, not by observation time

- **What**: `store/entities.py::closed_alarm_varbind_lifetimes` — the only evidence
  `severity.confirm_ordinality` has — selects **alarm rows** with `status='cleared'`. The alarm table
  deduplicates on `(device, class, instance)`, and a re-clear **overwrites `cleared_at`** rather than
  appending a sample. So the sample count is bounded by the number of distinct (device, class,
  instance) triples that have ever cleared, and **does not grow with time**.
- **Why it matters**: `SEVERITY_MIN_CLOSED = 50` per NE therefore encodes *"at least 50 distinct
  alarm identities on this NE must have cleared"*, not *"50 clear events observed"*. An access node
  with six ports and four alarm classes can run for a year and never reach it. The threshold reads
  like a patience requirement and is really an estate-size requirement, which is why the learned arm
  of the severity chain is unreachable in every lab a newcomer can run.
- **Reproduce** (same appliance, same trap path, same encoder; the only variable is whether the
  instance changes per cycle, and both use the **bundled** `linkDown`/`linkUp` pair so clearing needs
  no learned alternation):

  | | raises | alarm rows | closed samples |
  |---|---|---|---|
  | instances **vary** per cycle, 14 cycles | 84 | 84 | **84** |
  | instances **fixed**, 14 cycles | 84 | 6 | **6** |
  | instances **fixed**, 7 cycles | 42 | 6 | **6** |

- **Measured**: identical raise counts, a 14× difference in samples, and the fixed-instance ceiling is
  **the same at 7 and 14 cycles** — the ceiling is the instance count, not the cycle count. On the
  shipped lab scenario: 14 cycles, 196 raises, 29 alarm rows, **17 closed samples** (NE 1: 8, NE 2: 9)
  against a floor of 50.
- **A first attempt at this control was wrong and is worth recording.** It varied the instance while
  using a **learned** clear pair, and reported 0 closed samples — because with a different instance
  every cycle the pair never alternates on one instance and so is never learned, and nothing clears
  at all. The control measured the clear-pair learner, not dedup. Switching to the bundled pair
  isolated the variable.
- **Disposition**: **open, recorded, not changed in v0.17.1** (DECISIONS #338, and the brief's own
  IV.3(5) reading). Changing the evidence from rows to clear events alters what confirms a *learned*
  severity, which is an analytical change requiring a pre-registration (Appendix C, (a)) — and doing
  it in the same release that makes severity placeable by another route would leave neither change
  measurable.

## F125 — four bundled tables shipped public data with no citation, and only the fifth was noticed

**Found**: v0.17.1, Phase 1, by the guard written for a different table.
**Severity**: low as a defect, high as a lesson.
**Status**: fixed in the release that found it.

DECISIONS #337 set out to close one dishonesty: `known_oids.SEVERITY_VOCAB` had shipped ITU-T X.733's
perceived-severity vocabulary since v0.8.0 with no attribution, so standard knowledge looked like a
convenience this repository had invented. The fix was a citation.

The guard written to hold that fix in place was **derived** — it asks the module which of its
members are bundled tables, rather than being told. On its first run it failed naming four tables
nobody had been thinking about:

```
AssertionError: bundled table(s) ['CLEAR_PAIR_SEEDS', 'IANA_ENTERPRISES', 'STANDARD_TRAPS',
'WELL_KNOWN_VARBINDS'] ship public data with no stated source.
```

All four are public data with real, checkable sources — the IANA PEN registry, RFC 3418, RFC 2863,
RFC 2819, RFC 1213. Three had the source in a `#` comment; one had it nowhere. None could be quoted
by the appliance, which is what a citation is *for*: an operator looking at a severity the console
says came from `standard` is entitled to ask which standard, and a comment cannot answer them.

**Why this is the sixth of its kind.** F92, F98, F112, F113, F114 and F121 are all the same shape: a
guard whose subject is a hand-written list covers what its author remembered and nothing else. Here
the list was never even written — the intent was "cite the severity table", and a listed guard would
have done exactly that and passed. The derivation found 5× the intended scope in one run, at no
extra cost, because asking the module is not more work than writing the names down.

**Writing the citation surfaced a second error the comment had made.** `STANDARD_TRAPS`' comment read
*"Standard SNMPv2 notification OIDs (RFC 3418) plus the two RMON alarm traps"*. That is wrong about
three of its six `snmpTraps` entries: linkDown and linkUp are RFC 2863's and egpNeighborLoss is RFC
1213's. They share the `1.3.6.1.6.3.1.1.5` subtree but not the defining document, and a citation is
the thing that forces you to check which.

**Fix**: one `BUNDLED_SOURCES` mapping keyed by table name (#344), and the guard derives the tables
from the module and asserts coverage in both directions — every table cited, and nothing cited that
is not a table.

**The fix's own first shape was the defect again.** It was five `<NAME>_SOURCE` constants, which
meant five `vulture_allowlist.py` lines and a sixth of each to remember when a later release adds a
table. Folded into one mapping it is one allowlist line, fixed forever, and adding a table needs no
list edit at all — the guard just fails until the citation is written.

**What did not change**: no OID, no name, no rank. `make eval`'s stdout hash is `c2e8a0ce…` before
and after, checked against a stashed tree.

## F126 — the lab placed every severity it had, which made `unplaced` read 0

**Found**: v0.17.1, Phase 1, in the measurement taken to confirm the release worked.
**Severity**: medium — a true number that misrepresents the product.
**Status**: fixed in the same phase.

With the standard read in place, one `make lab-demo` during a live cut read:

```
active 14   placed {critical: 2, major: 11}   unplaced 0   provenance {standard: 13}
```

`unplaced 0` is arithmetically correct and it is a claim about a corpus chosen to make it true. Every
alarm-raising event in `pon_fiber_cut.json` carried the ALARM-MIB severity column, because v0.17.0
added that column to all of them to demonstrate a format. So the lab could no longer show the half of
the census that prime directive 1 exists for: the appliance's willingness to say *I do not know* in
preference to inventing a severity. The console's `—` had nothing to render, and a maintainer running
the lab would have concluded the appliance always knows.

This is the mirror image of the defect v0.16.7 fixed. That one was four confident zeros over 1 716
alarms nobody had placed. This one is a confident zero in the *unplaced* column, arrived at honestly,
and it would have shipped as evidence that the release worked.

**Fix** (#345): the cut phase raises one more alarm — a rectifier fault at
`1.3.6.1.4.1.2011.6.128.1.1.4.7` whose varbinds are an identifier and a sentence of English. No
severity column, no bundled row, no declaration. It has **no clear in the repair phase**, so it is
still active when the demo settles; an unplaced alarm that vanishes on repair is not there when an
operator looks, and a subsystem that never implemented ALARM-MIB does not start reporting severity
because the fibre was fixed.

Measured after the fix, same live cut: `placed {critical: 2, major: 11}`, **`unplaced 1`**,
`provenance {standard: 13}` — and after declaring a severity on the rectifier's class,
`placed {critical: 2, major: 12}`, `unplaced 0`, `provenance {declared: 1, standard: 13}`. Both
halves, and the operator's overrule, in one run.

**The lesson is about measurement, not about the scenario.** The number moved from 0 placed to 13
placed and the release looked finished. It took asking *which alarms are still unplaced, and can the
lab still produce one* to notice that the answer was "none, by construction".

## F127 — `format.js` had 228 bytes of headroom under the module-graph ceiling, and nothing said so

**Found**: v0.17.1, Phase 3, by the ceiling itself, when a 1 372-byte addition tripped it.
**Severity**: low now, and it is the kind that is only ever low until it is not.
**Status**: open. Not fixed here; the release routed around it and recorded why.

`tests/test_build_step.py` enforces that no UI module exceeds a third of the v0.12.0 monolith —
`52 738 // 3 = 17 579` bytes. The guard is one of this repository's better ideas: it forces a split
at the moment a module starts accumulating, instead of after it has.

`ui/app/format.js` measured **17 351 bytes**, which is 98.7 % of that ceiling and **228 bytes** of
room. Nothing on the screen, in the file, or in any report said so. The first person to add anything
to it — here, a vocabulary of four strings and the comment explaining them — trips a guard whose
message is about the v0.12.0 monolith and looks, at a glance, like an unrelated pin:

```
E       assert 18725 < (52738 // 3)
```

**Why this is a finding and not just an event.** The guard fires at exactly the wrong moment: not
when the file is designed, but when someone unrelated is halfway through a feature. Its answer —
*split this module* — is a restructure, and a restructure is the one thing that must not share a
commit with a behaviour change. So the pressure at the moment of failure is to make the addition
smaller rather than to split the file, which is the opposite of what the guard is for. That pressure
is what produced the right answer here only because the addition had a second, better home.

**What this release did**: moved the four-string vocabulary and `sourceLabel` into
`ui/app/views/parts/severity.js`, its **only** consumer. That is defensible on its own terms —
`format.js` owns `band()` because four surfaces read it, and a vocabulary with one reader belongs
with its reader until a second one appears — and it left `format.js` byte-identical, which the
behaviour-identity record proves. It is not a fix for the headroom.

**What a later release needs**: either the split (`format.js` has clean section boundaries already:
time, judgement, severity, numbers, names), or a report that states each module's remaining headroom
so the ceiling stops being discovered by walking into it. The second is cheap and would have turned
this into a sentence in a build report instead of a failed gate.

**Measured**: `format.js` 17 351 bytes before and after; ceiling 17 579; headroom 228.
`views/parts/severity.js` 8 317 -> 12 918, ceiling 17 579, headroom 4 661.

## F128 — the replay tool collapsed four devices into one, on every machine, silently

- **What**: `tools/trap_replay.py`'s `Sender.socket_for` bound each simulated source under
  `contextlib.suppress(OSError)`. A source the host cannot bind fell back to the default local
  address with **no message**, so every such device arrived as `127.0.0.1`. **Eight of the
  corpus's twenty-five source addresses are TEST-NET-3 (`203.0.113.0/24`)**, which no host has an
  interface in, so `make replay SCENARIO=dual_incident` — a scenario whose whole point is two
  incidents on *disjoint* network elements — delivered its four devices as one, every time. The
  appliance then merged them, correctly, because on the wire they really were one device.
- **Reproduce**: on the pre-fix tree, boot an appliance and
  `python tools/trap_replay.py eval/corpus/dual_incident.json --port <trap port>`, then
  `sqlite3 <db> "SELECT ip FROM ne"`.
- **Measured**: `ne` held one row, `127.0.0.1`, for a scenario declaring four sources. After the
  fix: `127.0.113.1, 127.0.113.2, 127.0.113.51, 127.0.113.52`, and the tool prints the rewrite
  and the count of source addresses it actually used.
- **Why no test saw it**: `tests/test_operation.py` carried its own `_to_wire` rewrite and bound
  its own sockets, precisely so *it* would not hit the fallback. The one test that drives this
  scenario over a socket had already worked around the defect. The rewrite now lives in the tool
  and the test calls it; `tests/test_trap_replay.py` checks the tool's rule against every shipped
  scenario, derived from the corpus directory.
- **Disposition**: **fixed in v0.18.0.** A bind failure now raises; unbindable corpus addresses
  are rewritten onto distinct loopback aliases and the rewrite is printed.

## F129 — the replay tool's default port and the appliance's default port disagreed

- **What**: `trap_replay.py --port` defaulted to 162 while the documented quickstart and the
  `Makefile` both use `NETCORENOC_TRAP_PORT=1162`. A replay aimed at the wrong port is silent:
  the traps go nowhere and nothing says so.
- **Reproduce**: `python tools/trap_replay.py eval/corpus/fiber_cut.json` against an appliance on
  1162, then look at `/api/stats`.
- **Measured**: `receiver.received` stays 0; the tool reports `sent 8 traps` and exits 0.
- **Repair**: `--port` now defaults from `$NETCORENOC_TRAP_PORT`, the same variable the appliance
  reads, so one export configures both halves of the quickstart.
- **Disposition**: **fixed in v0.18.0.**

## F130 — the NE image could not be built, and the tool that validated it cannot see why

- **What**: `testbed/Dockerfile.ne` copies `tools/trap_replay.py`, `testbed/ne` and
  `testbed/scenarios`; the root `.dockerignore` excluded `tools/` and `testbed/`. All three
  sources were absent from the build context, so `docker compose up --build` fails with
  `"/testbed/scenarios": not found`.
- **Reproduce**: `python -c "import sys; sys.path.insert(0,'tests'); import dockerignore, pathlib;
  i=dockerignore.DockerIgnore.parse(pathlib.Path('.dockerignore').read_text());
  print([i.explain(s) for s in dockerignore.copy_sources(pathlib.Path('testbed/Dockerfile.ne').read_text())])"`
- **Measured**: before the fix, 3 of 3 COPY sources reported `EXCLUDED`. After: 3 of 3
  `re-included`, with `.env`, `tls/`, `tests/`, `docs/`, `deploy/` and `.git` still excluded.
- **Why no test saw it**: the lab's compose file *was* validated before release — with
  `docker compose config`, which parses YAML and never opens `.dockerignore`.
- **Disposition**: **fixed in v0.18.0**, with
  `tests/test_deploy.py::test_every_dockerfile_copy_source_survives_the_ignore_file`, which
  derives both the Dockerfiles and their COPY sources and needs no daemon. **`docker build` was
  still not executed**: this environment has no Docker daemon, which is why the guard was built
  to need none.

## F131 — `control.py cut` told the operator to open a port the lab might not be on

- **What**: it printed `watch it form: http://127.0.0.1:8080/` unconditionally. A lab on any
  other port sent its operator somewhere nothing was listening.
- **Reproduce**: hold 8080, `make lab`, then `make lab-cut`.
- **Measured**: before, the message named 8080 while the lab was on a kernel-assigned port; after,
  it names the lab's actual URL, read from a descriptor the lab writes once it is healthy.
- **Repair**: `testbed/ne/control.py` gained `Lab`, written by `run_local.py` and removed when it
  stops; a descriptor whose pid is gone is reported as stopped rather than trusted.
- **Disposition**: **fixed in v0.18.0.** `NETCORENOC_TESTBED_STATE` is no longer needed for the
  ordinary two-terminal case.

## F132 — the lab refused to start and that was the end of it

- **What**: `refuse_a_foreign_appliance` (F122) correctly refused to start beside a process
  holding the port — and refusing was all it did, so every subsequent command tested nothing.
- **Reproduce**: hold TCP 8080 and UDP 1162, then `make lab`.
- **Measured**: before, `PortAlreadyServingError`. After: `console port 41249 (default 8080 was
  busy; picked a free one)`, `trap port 52201 (…)`, and a working lab — two network elements, 15
  alarms and a 14-member situation on the first cut.
- **Repair**: a port nobody asked for is a convenience and the lab moves off it, loudly. A port
  requested with `--http-port`/`--trap-port` is a requirement and is still refused, now naming
  the `ss` command that identifies the holder.
- **Disposition**: **fixed in v0.18.0.**

## F133 — a count chart printed its last bucket and called it the reading

- **What**: `charts.js` summarised every series as its last non-null value. For a `line` series —
  a gauge sampled over time — that is right. For a `column` series, which is a **count per
  bucket**, it printed one bucket's count beside a chart covering the whole window, with no word
  saying so.
- **Reproduce**: drive any traffic, open the Overview, and compare the *Situations, by when they
  were created* header against `GET /api/situations?status=resolved`.
- **Measured**: the header read `new 1 · being worked 0 · resolved 1`; the plot drew three
  resolved columns and the API returned three rows. *Alarm raises and clears* read `raises 2`
  over 16 marks. After the fix: `TOTAL new 1 · being worked 0 · resolved 3` and
  `TOTAL raises 15 · clears 1`, with the gauges still reading `LATEST`.
- **Why no test saw it**: every chart test asserted geometry or the presence of a caption; none
  compared the printed header against the data it was drawn from.
- **Disposition**: **fixed in v0.18.0**, with
  `test_a_count_chart_summarises_its_window_and_a_gauge_its_last_reading`, whose gauge half is
  the control.

## F134 — a flapping link went invisible, permanently, and the corruption was durable

- **What**: `ClearPairLearner.register` asked *"is this class already a raise?"* and *"is that one
  already a clear?"* — the two halves of the orientation it was about to write. It never asked
  whether the two were already a pair **the other way round**. An alternation that began with the
  CLEAR class therefore registered the inverse of the shipped `linkDown → linkUp` seed, and from
  that moment `Engine._process` dispatched every `linkDown` trap to `_handle_clear`. No alarm was
  ever raised for that link again. Both directions were written to the `edge` table, so a restart
  reloaded the corruption.
- **Reproduce**: three lines, no appliance needed —
  ```sh
  python -c "
  from netcorenoc.engine.correlate.learn import ClearPairLearner
  lr = ClearPairLearner(); lr.register(2, 3)          # the shipped linkDown->linkUp seed
  for c in (3, 2, 3, 2, 3, 2): lr.observe(7, 'p1', c)  # a link that flaps, first seen recovering
  print(lr.clear_to_raise.get(2))"
  ```
  End to end: replay eight traps alternating `1.3.6.1.6.3.1.1.5.4` and `…5.3` from one source,
  starting with the **up**, and read `SELECT COUNT(*) FROM alarm WHERE status='active'`.
- **Measured**: before, the probe printed `3` (linkDown had become a clear class) and the live
  appliance reported **0 active alarms** with the link down, `clear_pair` edges `[(1,2),(2,1)]`.
  After: the probe prints `None` and the appliance reports **1 active alarm**, one edge.
- **Why it matters**: `linkDown`/`linkUp` is the most common trap pair in SNMP, and the trigger is
  the ordinary case — an appliance deployed while something is already down, or any third alarm
  class restarting the `(device, instance)` alternation. The symptom is the absence of a symptom.
- **Disposition**: **fixed in v0.18.0.** A class holds one role for good; `load` drops a stored
  pair that contradicts itself and raises an integrity warning rather than reinstating it.
  Regression tests at both levels (`test_learn.py`, `test_state_clear.py`).

## F135 — `shadow_opinion.same_oid_root` recorded a hardcoded zero for nine releases

- **What**: `PREREGISTRATION-0.9.0.md` §2.3 registered `same_oid_root` as the fourth feature.
  `shadow.py` wrote a literal `0` into the column for every row since v0.9.0, because
  `LinkFeatures` carried no trap OID. The column was not *empty*, which would have been honest;
  it was **wrong**, and no reader could tell.
- **Reproduce**: `sqlite3 <db> "SELECT DISTINCT same_oid_root FROM shadow_opinion"` on any
  appliance that has run with shadow mode enabled.
- **Measured**: one distinct value, `0`, whatever the pairs were.
- **Repair**: `WindowAlarm` carries the OID root, `Correlator.features` computes the relation, and
  the column records it. The obstacle was never the arithmetic — it was that the fix needed an
  edit to `correlate.py`, whose bytes were pinned until this release's brief withdrew the pin.
- **Disposition**: **fixed in v0.18.0 for new rows.** Rows written before it are **not**
  corrected and cannot be: nothing recovers what they should have said.

## F136 — one baseline file was both an immutable record and the file the re-cut overwrites

- **What**: `eval/baselines/v0.2.0.json` is read by three tests that assert properties of the
  **v0.2.0 measurement** (*"cold mode reproduces it"*, *"it shows the weaknesses v0.3.0 exists to
  fix"*) and is the file `make eval-baseline` (v0.17.0, #324) **overwrites**. The two cannot both
  be true.
- **Reproduce**: `make eval-baseline REASON="anything"` on the v0.17.1 tree, then
  `python -m pytest tests/test_eval.py`.
- **Measured**: three failures — `entity_accuracy 0.448 < 0.2`, `pon_dying_gasp 0.765 < 0.5`, and
  cold mode no longer reproducing a file that now holds current numbers.
- **Why no test saw it**: no release had re-cut a baseline since the target was added, so the
  contradiction was unreachable. The first release that needed it — this one, repairing F76 —
  found it.
- **Disposition**: **fixed in v0.18.0.** `current.json` is the moving baseline `make eval` gates
  against; `v0.2.0.json` keeps its numbers and its name.

## F138 — seventy independent failures became one situation, and class affinity did it

- **What**: a situation is a connected component of the link graph, and learned **class** affinity
  can carry a link between two network elements the appliance has learned nothing whatever about.
  Every device in an estate raising the same two trap classes drives `A` up until any two of those
  alarms, anywhere, arriving within a few seconds, clear the threshold — and one chain of such
  links merges every incident it touches.
- **Reproduce**: 70 devices on distinct addresses, four vendor arcs, one independent card failure
  each (two alarms three seconds apart). `tools/trap_replay.py` against a clean appliance.
- **Measured**: **one** situation holding all 140 alarms. 650 links, **580 between different
  devices**, and **492 of the 650 carried by class affinity**. A representative cross-device link:
  `T 0.294 + A 0.220 + E 0.000 = 0.514` against a `0.50` threshold. After the repair, the same
  replay produces **70 situations of two alarms each and zero cross-device links**.
- **Why no test saw it**: this is F76 one term over, and v0.18.0 measured suppressing the class
  term as well — on the ten-scenario corpus, where it changed nothing, so the narrow gate shipped
  on that evidence. The corpus's scenarios have two to four elements each. Seventy have a failure
  mode four cannot exhibit, and `docs/plans/releases.md` had already recorded that the corpus
  contains no scenario able to price this gate.
- **Disposition**: **fixed in v0.19.0** (`scoring.unrelated_elements`). Class affinity is withheld
  when the two alarms are on different network elements **and** `E` is exactly zero — no learned
  relationship at all. The pair can then only be carried by the temporal term, which caps at
  `w_t` and cannot reach the threshold, so the documented cold-start rule now holds at every hour
  and not only the first. The whole shipped corpus is **unchanged on every metric**.

## F139 — every situation in a live queue was called a "Storm"

- **What**: `derive_situation_name` opened three of its four forms with `Storm -> `, including the
  one for a grouping of two alarms. An operator scanning the queue read the same word on every
  row, so the one word meant to say what they were looking at distinguished nothing.
- **Reproduce**: open **Situations** on any appliance with more than one grouping.
- **Measured**: seventeen situations in a live queue, seventeen names beginning `Storm -> `, on
  groupings of 2, 8, 12, 107, 240, 300, 509 and 1 051 alarms.
- **Repair**: the word is reserved for `member_count >= STORM_ALARMS`, which is the count the
  **engine** already treats as a storm when it damps learning. Declared in `naming.py` rather than
  imported, because `crosscutting` may not import `engine`, with a test asserting the two are
  equal so they cannot drift.
- **Disposition**: **fixed in v0.19.0.**

## F140 — a query took three minutes to return nothing, on every training tick

- **What**: `store.gesture_positive_pairs()` matched member rows against `dataset_pair` on the
  pair's two alarm ids **in both orders**, expressed as an `OR` inside the join condition. SQLite
  cannot use an index for either side of such an `OR`, so it drove the join from the member rows
  and, for each one, searched `idx_pair_sink` on `lifecycle` alone — which matches every row in
  the sink. `dataset_pair` had no index on an alarm id at all.
- **Reproduce**: call it on an appliance with a populated sink. Found by building the Overview's
  model card on top of it, where it showed up as a request that never returned.
- **Measured**, 222 050 sink pairs against 4 614 member rows, returning **0 rows**:

  | | `OR` in the join | `UNION ALL` |
  |---|---|---|
  | **without the index** | 176.550 s | 220.591 s |
  | **with the index** | 175.345 s | **0.003 s** |

- **Both halves are load-bearing.** An index the planner cannot reach changes nothing, and
  splitting the `OR` with nothing to land on is worse than what it replaced. Together, ~58 000x.
- **Disposition**: **fixed in v0.19.0** — migration `0018` adds `(alarm_a, alarm_b)` and
  `(alarm_b, alarm_a)`, and the query became a union of two indexable joins in the same commit.

## F141 — the health charts were blank for the first ten minutes after every restart

- **What**: `ResourceSampler._series` bucketed readings by `SAMPLES_KEPT // SERIES_POINTS`, which
  is ten — a constant derived from the ring's **capacity** rather than from the readings taken. So
  the first ten samples were one point, and a `line` needs two.
- **Reproduce**: restart the appliance and open the Overview.
- **Measured**: three minutes of uptime, six readings taken, **four empty charts**, each saying
  "only one reading so far" under a caption reading "5 min of a 2.0 h window" — a claim about data
  the chart was not drawing.
- **Repair**: bucket by the readings in hand. The second reading is now the second point, and the
  behaviour converges on exactly the old one once the ring is full. `bucket_s` is derived from the
  same computation, so the console's time axis cannot be built from a width the series did not use.
- **Disposition**: **fixed in v0.19.0.**

## F142 — the chart axis printed its clock times on top of each other

- **What**: `.chart-x-tick` was absolutely positioned at `left: 0/50/100%`, which overlaps as soon
  as the chart is narrower than three clock times.
- **Reproduce**: open the Overview at 1440 px, where the health panel puts five charts in one row.
- **Measured**: the first two ticks rendered as `09:36:3309:37:03`.
- **Repair**: the three ticks are the first, middle and last bucket by construction, which is what
  `justify-content: space-between` lays out — the same positions, with a gap that cannot be
  crossed.
- **Disposition**: **fixed in v0.19.0.**

## F143 — the correlation sink was 99.3 % waste, and a storm made it worse

- **What**: `dataset/capture.py` wrote one sink row per *evaluated pair*, uncapped per situation.
  A storm situation evaluates every new alarm against every live member, so the rows a single
  situation contributes grow with the **square** of its membership while the training set that
  can ever be built from them is capped at `MAX_PAIRS_PER_BAG = 256`.
- **Reproduce**: replay `olt_storm.json` and `pon_dying_gasp.json` into a fresh appliance and look
  at `dataset_pair`.
- **Measured**, identical traffic, before and after: **29.1 MB → 3.5 MB**, and 99.3 % of the rows
  written were rows no bag could ever draw on.
- **Repair**: `MAX_SINK_PAIRS_PER_SITUATION = MAX_PAIRS_PER_BAG * 4` — four bags' worth per
  situation, which is headroom over what any single bag can use and a hard stop on the square.
  The counter is seeded from the database the first time a process sees a situation, because an
  in-memory counter alone would grant a fresh allowance on every restart, which is no cap at all.
  Pairs declined are **counted** (`pairs_over_cap`) and surfaced: a truncated corpus that does not
  say so is a corpus whose `n` is a lie.
- **Disposition**: **fixed in v0.20.0.**

## F144 — the Overview shipped 108.5 KiB to draw twenty-four numbers

- **What**: the activity chart asked `/api/timeline` for a thousand alarm marks and counted them
  in the browser. Two defects in one: the payload, and the fact that a thousand marks cover
  whatever span those thousand happen to cover — so the chart's window was **not** the window it
  was captioned with, and on a busy estate it silently narrowed.
- **Reproduce**: open the Overview on an appliance holding more than a thousand alarms.
- **Measured**: **108.5 KiB → 0.2 KiB** per load, and the chart now counts all 1 963 raises in
  the chosen range instead of a truncated 1 000.
- **Repair**: `store/timeline_models.py::timeline_buckets` counts in SQL —
  `CAST((col - ?) / ? AS INTEGER)` — behind `/api/timeline?buckets=&range_s=`. Same route, because
  it is the same question at a different resolution, and the same scope predicate decides what is
  counted. A scope set larger than `MAX_SCOPE_PARAMS` is refused rather than truncated.
- **Disposition**: **fixed in v0.20.0.**

## F145 — every link carried the same three floats twice

- **What**: `/api/situations/{id}` wrote each link's decomposition **twice** — as the three stored
  columns `term_t`/`term_a`/`term_e`, and again as a `terms` list of `{name, contribution}`
  objects built in a Python loop on every read (v0.6.0, DECISIONS #50). The console's
  `views/parts/why.js::termsOf` has always accepted either.
- **Reproduce**: open a storm situation and look at the response size. Found by measuring what the
  console holds while a card is open, after the maintainer reported that *"memory usage spikes
  significantly with just a few incidents"*.
- **Measured**, one 1 051-member situation with 5 240 links:

  | | before | after |
  |---|---|---|
  | response | 1 843.9 KiB | **1 028.3 KiB** |
  | of which `links` | 1 535.0 KiB | 719 KiB |
  | median latency, 5 reads | 73 ms | **40.7 ms** |

  **194 bytes per link** was the restatement, and a held card keeps all of it for as long as the
  operator has the situation open.
- **Repair**: the names are built in the console, where they already lived — `TERM_LABEL` and
  `TERM_KEY` in `why.js` are keyed on exactly those three strings. What left the wire is the
  restatement; what carries the decomposition is the columns, which is what the database stores
  and what DECISIONS #50 promised would stay. `termsOf` still honours a payload that carries
  `terms`, because a scorer with a different term set would announce it that way.
- **Not rounded.** Trimming the floats to six decimals would save another ~245 KiB and would break
  principle 2: the terms must sum to the score **exactly**, and `tests/test_scenarios.py` holds
  that to 1e-9.
- **Still open**: 719 KiB of links are fetched for a disclosure that is closed by default. The
  fix is for the server to send the aggregate and the rows on demand; that is a new route with its
  own scope posture, and it is a ROADMAP line with this measurement beside it.
- **Disposition**: **fixed in v0.20.0** (the duplication); the remainder is recorded above.

## F146 — the maintenance marker was a component nobody rendered and a query nobody called

- **What**: v0.21.0 built `ui/app/views/parts/mwmarker.js` (three exported components, a 17-line
  header explaining prime directive 4) and `store/mw_reads.py::window_markers` (a scoped query
  written specifically so **every role** learns that planned work is in force). Four other modules
  cited `window_markers` in prose as the mechanism that serves a redacted existence. **No route
  called it and no view imported the components.** IV.3 — *"markers on every device and situation,
  visible to every role"* — was documented, tested at the unit level, and did not happen.
- **Reproduce**: `python -m vulture src/netcorenoc vulture_allowlist.py`, which reported
  `window_markers` as unused the moment its only caller (a dead `nes_under_window_count`) was
  removed. Nothing else could have: every test that mentioned markers asserted them over a
  **fixture payload** rather than over a response the appliance produced.
- **Why nothing caught it**: this is F84's shape with the arrow reversed and v0.16.3's shape
  exactly. v0.16.3 rendered `ne.label` for three releases while `/api/entities` never served the
  field, so the fallback to the address was permanent and invisible. Here the console had the
  component and the server had the query, and neither had the other's half.
- **Repair**: `/api/entities`, `/api/entities/{ne_id}`, `/api/situations` and
  `/api/situations/{sid}` carry a `maintenance` marker; `entities.js` and `parts/card.js` render
  it; `parts/members.js` renders `SurfacedMark` beside the instance, which needed
  `alarm.surfaced_from_window_id` on the member projection and a schema probe to reach it. A
  situation is marked when **any** member element is under a window, and the **earliest-ending**
  window wins.
- **What now catches it**: `tests/test_maintenance_api.py::
  test_a_viewer_sees_the_marker_on_a_device_under_planned_work` drives a real editors-only window
  through a real viewer's `/api/entities`, with the absent-marker control beside it — an assertion
  over the response rather than over a fixture, which is the only kind that could have failed.
- **What was also removed with it**: `MaintenanceStat`, a component for *"the Overview's one new
  number"*, and `nes_under_window_count`, the query behind it. Neither was wired either, and
  rather than wire a third surface this release did not measure, both are deleted.

## F147 — the time-zone search was case-blind and not accent-blind, and said otherwise

- **What**: `search_zones` compared with `.casefold()` only. Typing **`Brasilia`** returned an
  empty list; only `Brasília`, with the accent, matched. The same held for `Zurich` / `Zürich`.
- **Why the docstring believed otherwise**: it claimed the search was *"case- and accent-blind for
  the ASCII cases that matter (`Sao Paulo` finds `São Paulo` because the identifier matches)"*.
  That reasoning is sound and applies to exactly one of the cities in the list — the one whose
  **zone identifier** carries the ASCII spelling. Brasília's identifier is `America/Sao_Paulo`, so
  nothing in the row it needed to match spelled the city the way an operator types it.
- **Reproduce**: `GET /api/timezones?q=Brasilia` against a running appliance → `{"zones": []}`.
- **Why nothing caught it**: `tests/test_timezones.py` asserted that every curated entry resolves
  and that the three no-zone cities map correctly — over the **data**, never over a search a person
  would actually type. The one accent case the docstring reasoned about was the one case that
  worked.
- **Found by**: the live pass, on its second assertion, against a booted appliance. It is the
  clearest thing this release's live pass produced: the city the brief names most often, unfindable
  from a US keyboard, in a feature whose entire premise is *"mandatory time zones"*.
- **Repair**: `timezones.fold()` — NFKD decompose, drop combining marks, casefold. Standard library,
  no dependency. Comparison only: what is shown is the label as written (`Brasília`) and what is
  stored is the canonical identifier (`America/Sao_Paulo`), because folding what is displayed would
  be a worse defect than the one it fixes.
- **What now catches it**: `test_the_three_named_cities_are_found_from_an_ascii_keyboard`, which
  types each city the way a person would and asserts the **first** hit is the governing zone, with
  the accented spelling beside it as the control.

## F148 — a fault that outlived its window surfaced into a table nobody reads

- **What**: the end-of-window sweep wrote the surfaced alarm straight into `alarm` and stopped
  there. **Situations is the only view in the console that lists alarms**, and it lists them as
  situation members — so an alarm belonging to no situation appears on no screen at all. II.2's
  promise, *"a fault that starts during a window and never clears will surface"*, was true of the
  database and false of the product.
- **Reproduce**: against a booted appliance, declare a window, send a trap the window's rules
  suppress, end the window. `POST …/end` answers `{"ended": true, "surfaced": 2}` and
  `GET /api/situations` shows nothing new. In the database:

  ```
  id=4  instance='onu-dark-7'  severity=None  surfaced_from_window_id=1  status=active
  situation_alarm: (1,1) (2,2) (3,3)          <- 4 and 5 are in no situation
  ```

- **Why nothing caught it**: every unit test asserted the `alarm` row, which is exactly what the
  sweep writes. `test_a_fault_raised_inside_the_window_and_never_cleared_surfaces` passed
  throughout, because *surfacing* is what it checked and *visibility* is what was missing. The
  console half was tested against fixture payloads that already contained members.
- **Found by**: the live pass, on its last assertion — the one that walked situations looking for
  the alarm the appliance had just told it about.
- **Repair**: `WindowSweepMixin._open_situation_for` gives each surfaced alarm a **singleton
  situation**. Not correlated: the alarm carries no varbinds and no severity, so there is nothing
  to score and scoring an absence would invent links. The engine's `sit_of` and `members` maps are
  updated in the same step, which is the half that is not cosmetic — without it the element's next
  real trap lands on the same `(device, class, instance)` row and opens a **second** situation for
  an alarm that is already in one.
- **What now catches it**:
  `test_a_surfaced_fault_lands_in_a_situation_an_operator_can_actually_see`, which asserts the
  alarm is in exactly one situation **and** that the engine's own map agrees.

## F149 — "Schedule it" sent `targets: [null]`, and the screen answered `[object Object]`

- **What**: `parts/mwform.js` read `host.ne_id` from `/api/entities`, which serves the element's id
  as **`id`**. Every host the operator picked became `undefined`, every request body carried
  `"targets": [null]`, and the appliance answered **422** to the live preview and to the create
  alike. The button was not broken; it worked perfectly and the window never existed. What the
  operator saw was nothing happening.
- **And the error was unreadable**: FastAPI returns a validation `detail` as a **list of dicts**,
  and `ApiError` passed it to `super(detail)`. `String([{...}])` is `[object Object]`, so the one
  sentence that would have explained the failure — *"targets.0: Input should be a valid integer"* —
  rendered as the phrase the operator reported five times in one screenshot.
- **Reproduce**: pick a host, press Next, watch `POST /api/maintenance-windows/preview`:

  ```
  422 {"detail":[{"type":"int_type","loc":["body","targets",0],
                  "msg":"Input should be a valid integer, got null"}]}
  ```

- **Why nothing caught it**: `tests/uifixtures.py` fabricated entity rows carrying `ne_id` — a field
  the real route has never served. The DOM tests drove the form against a payload shaped the way
  the form wished the API were shaped, so the one assertion that mattered was made against the
  bug's own premise. **This is F146 with the arrow reversed and v0.16.3's shape exactly**: the
  console had one spelling of a field and the server had another, and nothing in between read both.
- **Repair**: `normaliseHosts()` in `parts/mwdraft.js` — one adapter at the boundary, accepting
  `id` or `ne_id`, accepting a bare list or an `{entities: []}` envelope, and dropping any row
  whose id is not an integer. `readableDetail()` in `api.js` turns a 422 body into
  *"field: message"* sentences **once**, for every screen, so no view can print `[object Object]`
  again.
- **What now catches it**:
  `tests/test_maintenance_roles.py::test_a_viewer_reads_planned_work_and_changes_nothing` asserts
  `/api/entities` answers a **bare list** — against the response, not a fixture — and the browser
  pass drives pick-host → Next → Schedule it end to end against a booted appliance.

## F150 — the maintenance screen shipped without a single CSS rule

- **What**: `ui/style.css` had no selector matching anything the maintenance screen renders. Not a
  wrong rule — **no rule**. Every symptom the operator reported is one consequence of that:
  `51020` (the three step buttons and the list-size buttons, unspaced, run together into a
  number), `2When23:30–01:30 Buenos Aires3What still gets throughnothing gets through4Review` (the
  collapsed cards with no padding and no line box), `Patch windowminutes either side`,
  `SeverityTime slotOID subtree`, and a timeline bar that rendered as a **solid black blob**
  because an SVG `<rect>` with no `fill` paints black.
- **Why nothing caught it**: the DOM harness asserts structure — that a node exists, that a label
  is present, that a click changes state. It executes the console without a stylesheet mattering,
  so *"the text of four cards concatenated into one unreadable line"* is invisible to it: every
  string it looks for is there, in the right node, in the right order. **This is ADR #358's
  recorded failure repeated in the next feature**, which is the part worth keeping.
- **Found by**: the operator, in one sentence — *"the UI/UX is terrible"* — with a screenshot that
  contained five distinct defects and one root cause.
- **Repair**: ~200 lines under a `/* maintenance */` block: the stepper as a flex row with a gap,
  card padding and a heading line box, `.mw-card-n/-t/-s` for the step number, title and summary
  with `:empty::before { content: "not set yet" }`, `.mw-hosts [aria-pressed="true"]::before` for
  the ✓, labels for the rule composer, explicit `fill` on every timeline rect, and a
  `max-width: 720px` block.
- **What now catches it**: the browser pass screenshots each step and a human reads them. That is
  weaker than a test and it is honest about what it is: **a stylesheet's absence is not a property
  a DOM assertion can hold**, and pretending otherwise is how this shipped.

## F151 — the list said "showing 1 of 3", and the two numbers were a count of what the caller may not see

- **What**: `GET /api/maintenance-windows` filtered the page seven ways — status, organization,
  element, owner, since, until, **and the caller's visibility scope** — and reported a `total` from
  `count_maintenance_windows(statuses)`, which applied **one** of them. Two defects in one number:
  - the device card's `?ne_id=` view said *"showing 1 of 3"* for an element with one window, which
    is the console's own honesty claim being false on the screen that makes it;
  - a **scoped viewer's** total counted the windows the scope had just withheld, so the difference
    between the page and the total was a census of the estate they may not see.
- **Reproduce**: three windows, one on `10.50.0.1` and two on `10.99.0.1`, a viewer scoped to
  `10.50.0.0/24`:

  ```
  page=1  new total=1  old total (unscoped COUNT(*))=3
  ```

- **Why nothing caught it**: `total` was asserted exactly once, as `== 0`, in a test whose subject
  was that the preview writes nothing. A zero agrees with every filter. The scope tests asserted
  the **rows**, which were right, and never the number printed beside them.
- **The deeper cause, and why the repair is not "pass the filters too"**: the scope was applied in
  the **handler**, by dropping rows the query had returned. That is the render-side filtering prime
  directive 6 forbids, and F151 is what it produces — a second statement that does not know what the
  first one hid. `_window_filters()` is now one function building the WHERE clause both statements
  run, scope included, so the page and the total cannot disagree by construction. The handler's
  drop survives only as the documented fallback for a scope too large to bind
  (`MAX_SCOPE_PARAMS`), which `count_maintenance_windows` answers by projecting id pairs.
- **What now catches it**: `test_the_total_counts_the_windows_the_caller_can_actually_see` and
  `test_the_total_follows_every_filter_and_not_only_the_status`, which assert
  `total == len(windows)` across seven filters rather than asserting a constant.

## F152 — an idempotency key handed back a window the caller could not open

- **What**: the retry answer in `POST /api/maintenance-windows` looked the key up, found the
  window, and returned `shape(window, principal, now)`. `shape` redacts on `may_see_details`, which
  is **true for every editor and admin** — the visibility scope is a different question, asked by
  `visible_or_404` on every other route on this resource and by this one on none. A scoped editor
  replaying a key they did not create received the name, description, owner and organization of
  work over elements `GET /api/maintenance-windows/{wid}` answers **404** for.
- **Reproduce**: an admin creates a window on `10.99.0.1` with `idempotency_key: "shared-key"`; an
  editor scoped to `10.50.0.0/24` posts any window with the same key. Before: `200` carrying
  `"name": "core router swap"`. After: `200` carrying `"redacted": true` and no name.
- **Why nothing caught it**: the idempotency test and the scope tests were both correct and neither
  crossed. One asserted a retry returns the same id; the other asserted a scoped caller gets 404
  from the read route. The route that returns a window **without being asked for that window** was
  in neither's subject.
- **Repair**: `WindowAccess.in_scope()` — the scope half of `visible_or_404`, lifted so two callers
  can ask it — and `shape(..., in_scope=False)`, which forces the public half whatever the role.
  The replay still answers `200`, because the key **is** taken and refusing would tell the caller
  less while costing them a retry loop; what it no longer does is describe the work.
- **What now catches it**: `test_an_idempotency_key_does_not_hand_back_a_window_out_of_scope`,
  which asserts the 404 from the read route and the redaction from the replay **in the same test**,
  so the two can never again be separately correct.

## F153 — every scope denial on a window was filed as an attempted update

- **What**: `visible_or_404` audited its denial with the literal `"maintenance.window.update"`, and
  nine handlers share it. A viewer opening a card they may not see, an editor confirming an
  out-of-scope window, an operator ending one — all three wrote the same row. The perimeter's own
  contract says a denial is recorded *"under the action the caller attempted, so a scoped principal
  probing the write surface leaves a trail"*, and the trail said they had tried to change things.
- **Why it matters more than it looks**: an auditor reading `maintenance.window.update / denied ×5`
  sees a principal attempting writes, which is an incident. Reading `read / confirm / cancel / end
  / extend` they see a principal walking a resource, which is a misconfigured scope. The log's job
  is to tell those apart.
- **Why nothing caught it**: the audit tests drive **successful** actions through
  `_drive_every_action` and assert the catalog is complete. A denial's action string is written on
  a path no completeness test walks, and the one action it wrote was already in the catalog — so
  the guard that would have caught a *new* wrong action could not catch a *reused* one.
- **Repair**: `visible_or_404(..., action)` — each handler names what it was attempting — and
  `maintenance.window.read` added to `crosscutting/audit.py::ACTIONS`, written **only** as a
  denial. The registry caught the addition immediately, which is the guard working: the first run
  after the change failed with `unknown audit action 'maintenance.window.read'`.
- **What now catches it**: `test_a_scope_denial_is_audited_under_the_action_that_was_attempted`,
  which drives all five refusals and asserts the five distinct action strings in order.

## F154 — the Overview's range control changed the labels and not the data

- **What**: the four host charts under the Overview's range picker (15 min to 7 days) drew the same
  in-memory two-hour ring whatever was picked, and a restart emptied it. Choosing "7d" relabelled
  two hours of data as a week.
- **Why nothing caught it**: every chart test handed the chart an array and checked the drawing.
  None asked whether a different range produced a different query — the range never reached one.
- **Repair**: `host_sample` (migration 0022), `GET /api/resources?range_s&buckets`, bucketed in SQL,
  unsampled buckets `null` (ADR #380).
- **What now catches it**: `tests/test_host_series.py::test_the_range_reaches_the_query` — a reading
  three days old is in the 7-day answer and absent from the 2-hour one.

## F155 — the Timeline's axis followed the rows, and a row limit truncated the window

- **What**: `/api/timeline?limit=1000` returned the alarms most recently seen; the axis ran from the
  oldest to the newest mark. Measured on the lab: **1 000 marks spanning 124 seconds** under a
  window control reading 24 hours.
- **Why nothing caught it**: the timeline tests asserted the request carried `since=` and `limit=`
  — both true — and never that the limit could not cut the window short.
- **Repair**: `/api/activity/*`, counted in SQL over the window, bucketed or paged, never truncated
  (ADR #381). 2 027 marks in 2 h now fold into 69 burst rows.
- **What now catches it**: `tests/test_activity.py::test_the_axis_is_proportional_to_time_not_to_rows`.

## F156 — a stylesheet section for one screen redrew another screen's bars

- **What**: the model screen's floor gauge declared `.meter` and `.meter-fill` again at top level
  (a three-column grid). The cascade handed the health control's bars to it: measured in Chromium,
  at 390 px the bars collapsed to zero width beside correct percentages.
- **Why no test could have caught it**: the DOM was right — `style="width:13%"` — and the pixels
  were wrong. The DOM harness has no layout.
- **Repair**: the gauge's classes became `.floor*`. Two more whole-selector duplicates the new guard
  found were merged or renamed (`.badge-quiet`, and a `.mw-targets` this release had reused).
- **What now catches it**: `tests/test_stylesheet.py` — a bare class is the whole selector of at
  most one top-level rule — and the live pass's meter measurement (fill within 0.4 points of its
  figure at 390, 820 and 1440 px).

## F157 — during an outage the Timeline said nothing had happened

- **What**: found in the v0.22.0 live pass. A second fibre cut re-fired alarms already active; a
  repeating trap increments the alarm (`last_seen`, `count`) and raises nothing, so the Timeline's
  raise/clear marks were empty and the screen read *"Nothing was raised or cleared in this window"*
  while the network was down.
- **Why no test could have caught it**: every fixture raised fresh alarms. The case needs a fault
  that is already active before the window opens and keeps firing inside it — a live network's
  normal state and no fixture's.
- **Repair**: the groups read counts `repeated` — alarms raised before the window and seen in it,
  scoped like every other count — and the screen says *"N active alarms re-reported"* with a link to
  Situations (ADR #381).
- **What now catches it**: `tests/test_activity.py::test_a_fault_that_keeps_firing_is_counted_as_re_reported_not_as_nothing`.

## F158 — under an hour of storms, a stop never finished and held the schema's lock

- **What**: found by the broker soak (ADR #498). After an hour of a 3 000-router core's storms, a
  remote proxy and four other networks, `SIGTERM` closed the HTTP port within 17 s (the proxy's
  next request was refused) but the process never exited. Its memory stayed flat and nothing was
  classified; it held the schema's lock, so the restart two minutes later failed with *another
  NetCoreNOC is already using schema 'netcorenoc'*, and the appliance stayed down for the rest of
  the run. No `receiver stats` line was logged, so the stop stopped after the HTTP server and before
  the end of the final maintenance pass.
- **Cause**: reproduced after 40 minutes of the same load, alive 240 s after `SIGTERM` with every
  thread idle. In PostgreSQL the writer — the connection holding the schema's lock — was `active`
  on `INSERT INTO varbind_profile …` and waiting on the **client** (`ClientRead`). The stop had
  cancelled the maintenance pass inside `executemany` (3 000 routers' varbind profiles); asyncpg,
  cancelled mid-pipeline, stops sending the batch, so the server waits for the rest and the
  connection for the server. Every later statement on the writer — the stop's drain, its last
  maintenance pass — then waited forever. A four-minute run stopped in 13 s because its profiles
  were few and the flush was over before the signal.
- **Reproduce**: the soak (`scratchpad/brk/soak.sh`): five networks and storms for an hour, then
  `kill` the appliance; or, directly, cancel a 200 000-row `executemany` on the writer 50 ms in.
- **Repair**: a cancelled `executemany` now runs to its end before the writer is used again
  (`store/db.py::_to_the_end`); the caller is still cancelled. And the stop is bounded by the
  process whatever the cause (`main._stopper`): a 60 s watchdog writes every thread's stack to
  stderr and exits 1; a second signal does it at once. The compose file allows 75 s before Docker
  kills the container. The validation run (40 minutes, the same load) stopped in 16 s, and showed
  one more thing: a request still waiting at the stop kept uvicorn's shutdown past its 5 s window,
  so it was destroyed pending at exit (an `ERROR` line). uvicorn now cancels such a request after
  3 s (`api/models/__init__.py::HTTP_STOP_S`); the proxy sends that batch again.
- **What now catches it**: `tests/store/test_store_concurrency.py::test_a_batch_cancelled_mid_flight_finishes_and_the_writer_stays_usable`
  (fails in 30 s without the repair, where the appliance hung) and
  `tests/ops/test_main.py::test_a_stop_is_bounded_and_a_second_signal_ends_it_at_once`.


## F159 — a validation failure rendered as an empty red line on 36 screens

- **What**: found by the deployed-shape QA (ADR #531). *Change password* with an empty field showed
  a red line with no text; so did the same mistake on 35 other screens.
- **Cause**: each screen rendered `error.detail || error.message`. FastAPI's 422 `detail` is a list
  of `{loc, msg, type}` objects, and Preact renders an object child as nothing. F149 met the same
  thing on one screen and fixed that screen.
- **Reproduce**: Account → *Change password* with the new password left empty (`POST /api/password`).
- **Repair**: `api.js::failureText` words any failure (a list becomes `password: String should have
  at least 1 character`); every screen uses it.
- **What now catches it**: `tests/ui/test_failure_text.py` — runs `failureText` on each shape, and
  fails on any UI module that reads an error's `.detail` itself.

## F160 — waking an agent on a case did not check whose case it was

- **What**: found by the deployed-shape QA (ADR #531). An editor limited to one customer woke an
  agent with another customer's case id, and the agent read that case.
- **Cause**: `POST /api/noc/agents/{id}/invoke` checked the agent (`may_run`) and that the case
  existed, never the caller's scope nor the agent's customers. Scope checks are written per handler,
  in 15 modules; this one was missed.
- **Reproduce**: as the limited editor, `POST /api/noc/agents/{id}/invoke` with
  `{"situation_id": <another customer's case>}` — *200*, a run on that case.
- **Repair**: the caller's scope first (*400 no such case*, as for a missing one), then the agent's
  customers (*409*), as `assign` does (#515).
- **What now catches it**: `tests/api/access/test_agent_privacy.py::test_waking_an_agent_on_a_case_respects_both_the_callers_and_the_agents_customers`,
  and `tests/api/access/test_scope_guard.py`, which fails on any route taking a case in its body whose
  handler checks no scope.

## F161 — every trap sent from the Docker host arrived from one address

- **What**: found by the deployed-shape QA (ADR #531). 40 simulated routers, sending to a broker's
  published UDP port from the host, were one element, `172.18.0.1`.
- **Cause**: Docker's userland port proxy re-sends a datagram from the bridge's gateway; the
  original source is lost before the appliance sees it. Not the appliance's defect — but nothing
  said so.
- **Reproduce**: `docker compose up`, then send traps from the host to the published port.
- **Repair**: the broker's page says the senders were rewritten, names the address, and offers the
  two ways out (another machine, or a proxy, which reports each datagram's own source).
- **What now catches it**: `tests/api/brokers/test_brokers_api.py::test_a_broker_whose_element_is_the_containers_gateway_says_its_senders_were_rewritten`.

## F162 — a critical case waited in the queue while Tier 1's agent sat idle

- **What**: found by the owner (ADR #533). A **critical** case for a customer whose agents all
  work at Tier 1 was never assigned; a case Tier 1 held that *turned* critical went to the people
  at once, and a person's case is never routed to an agent again.
- **Cause**: a critical case starts at Tier 2 (#523). `pick_entry` looked only at or above that
  start, found nobody, and returned nothing; the loop's climb for criticality did not ask whether
  anyone worked above.
- **Reproduce**: one Tier 1 agent for a customer, no Tier 2; a critical case for that customer.
- **Repair**: `pick_entry` falls back to the entry agent; the climb happens only when `next_up`
  finds someone above, for the case's own customer. Measured live after the repair: a critical
  case assigned to the Tier 1 agent 2.6 s after it was opened, taken 6 s later.
- **What now catches it**: `tests/api/cases/test_noc_tiers.py::test_a_critical_case_goes_to_the_entry_agent_when_only_tier_one_works`,
  `::test_a_case_that_turns_critical_stays_with_tier_one_when_nobody_works_above` and
  `::test_the_climb_for_criticality_honours_the_customer`.

## F163 — a provider that could not be reached ended an agent's run for good

- **What**: found in the lab (ADR #533). With the relay to the provider down, every run ended
  `failed` on *Connection refused*, and the case stayed with an agent that never ran.
- **Cause**: #520 resumed a run only on a busy status (429, 5xx); a refused, reset or timed-out
  connection read as a defect.
- **Reproduce**: stop the provider's relay, open a case its agent is routed.
- **Repair**: not reachable is transient: the run resumes after 60 s, up to #520's three resumes.
  A quota spent for the day still is not.
- **What now catches it**: `tests/api/agents/test_noc_resume.py::test_a_provider_not_reachable_is_transient_and_a_refusal_is_not`,
  `::test_an_sdk_that_cannot_connect_resumes_and_a_bug_does_not` and
  `::test_an_unreachable_provider_resumes_the_run`.

## F164 — a person's photo was missing from their posts on a case

- **What**: found by the owner (ADR #533). A photo set in *Your account* showed on the Broker's
  verdicts and not on the NOC case feed.
- **Cause**: the feed resolved each author's name, never their photo.
- **Reproduce**: set a photo, post on a case, `GET /api/noc/cases/{id}/feed`: no `avatar`.
- **Repair**: the feed resolves the photo with the name.
- **What now catches it**: `tests/api/access/test_profile.py::test_a_persons_post_on_a_case_carries_their_photo`.

## F165 — a Ciena Waveserver's `xcvrs show xcvr 32` was refused as a write

- **What**: found by the owner (ADR #533). The owner's own check could not be written.
- **Cause**: the read-only checker took the first word as the verb; object-first CLIs put the
  object first.
- **Reproduce**: `commands.check("xcvrs show xcvr 32", "view_only")` raised `CommandError`.
- **Repair**: `show` as the second word is read-only for a fixed list of objects; a write word
  anywhere in the command still refuses it.
- **What now catches it**: `tests/lifecycle/test_noc_routine_dsl.py::test_the_owners_command_is_read_only`.

## F166 — a routine's run on one customer's case could use another customer's credential

- **What**: found while reviewing routines (ADR #533). A step took the first credential the vault
  held for the host, whoever's it was.
- **Cause**: the credential lookup had no customer filter.
- **Reproduce**: two customers' credentials for one host; run a routine on the first customer's
  case — the second's could be used.
- **Repair**: a case's run uses only its customer's credentials, or those of no customer; a run
  with no case, those of the routine's customer, or of none.
- **What now catches it**: `tests/api/cases/test_noc_routine_tools.py::test_a_run_uses_only_its_customers_credentials`.

## F167 — an agent that answered nothing was recorded as a success

- **What**: found live, supervising an agent on an OpenAI-compatible provider (ADR #533). After
  reading the routine guide the model answered nothing — no tool call, no text — and the run ended
  `succeeded` with nothing done.
- **Cause**: both runners took any answer without a tool call as the final one.
- **Reproduce**: a provider that answers an empty message; the run is `succeeded`, summary empty.
- **Repair**: an empty answer is asked once to go on (`EMPTY_TURN`, recorded on the run); a second
  ends the run `failed`.
- **What now catches it**: `tests/api/noc/test_noc_providers.py::test_an_empty_answer_is_asked_to_go_on_and_never_a_silent_success`.

## F168 — a trace into a firewall that drops ICMP held its run to the deadline

- **What**: found in the lab (ADR #533). A trace past a silent hop probed all 30 hops, each until
  its probes timed out, and its report's last hop read `???`.
- **Cause**: nothing stopped a trace that nobody answered any more.
- **Reproduce**: `trace` a host behind a filter that drops ICMP.
- **Repair**: five silent hops in a row end the trace (`SILENT_HOPS`); the last hop is the last
  one that answered.
- **What now catches it**: `tests/lifecycle/test_noc_routine_dsl.py::test_a_trace_into_silence_gives_up_after_a_few_silent_hops`.

## F169 — an agent's routine could never report the link down, and the check called it valid

- **What**: found live, supervising an agent writing the owner's Zayo routine (ADR #533). Its
  branch tested `read.detail` for *LinkStatus : DOWN*; `detail` is the step's one-line status, so
  the branch could never be taken.
- **Cause**: valid by the rules; nothing said it was almost surely not meant.
- **Reproduce**: `POST /api/noc/playbooks/check` with a value test on an `ssh` step's `detail`.
- **Repair**: the check answers `warnings` (`routine_guide.lint`), shown under the form; the guide
  says it in its rules. A warning never refuses a routine.
- **What now catches it**: `tests/lifecycle/test_noc_routine_dsl.py::test_a_valid_routine_that_tests_a_status_line_for_the_answer_is_warned`
  and `tests/api/cases/test_noc_routine_tools.py::test_the_guide_and_a_draft_checked_before_it_is_stored`.

## F170 — an agent's replacing a routine's tree made one customer's routine every customer's

- **What**: found live, supervising an agent asked to correct the Zayo routine (ADR #533). It sent
  `noc_update_playbook` with the tree alone; the routine, Vivo's, became every customer's — its
  runs free to use credentials of no customer instead of Vivo's, and, given a `match`, it would
  run on every customer's cases. A write without `tier` would likewise have lowered a Tier 2
  routine to Tier 1. First, its
  `noc_check_playbook` without `customer_id` had been refused with a bare *routine 1 is another
  customer's*; the agent dropped the call to routine 1 and copied its steps, then stored the
  routine without checking again — so it never saw the three warnings on its `read.detail` tests,
  and said it had passed "with no warnings".
- **Cause**: `PlaybookIn` defaults `customer_id` to none and `tier` to 1, and a replace wrote the
  defaults over what was stored (ADR #492, #501).
- **Reproduce**: a routine for one customer at Tier 2; `POST /api/noc/playbooks/{id}` with
  `{"document": …}` only — it answered `customer_id: null`, `tier: 1`.
- **Repair**: a replace keeps the customer and tier it was not given; `"customer_id": null`, said,
  still makes it every customer's. The check's refusal says what to give (*customer 3's only, and
  this one is every customer's: give the `customer_id` it is for*); the guide says to check with
  the customer and tier it will be stored with; a write's answer carries the check's `warnings`.
- **What now catches it**: `tests/api/cases/test_noc_routine_tools.py::test_a_replaced_routine_keeps_the_customer_and_tier_its_writer_left_out`
  and `::test_a_routine_built_from_another_reads_its_answer`.

## F171 — an agent woken by a mention worked the case instead of what the post asked

- **What**: found live, supervising an agent (ADR #533). Asked in a post that named it to check and
  correct a routine, it read the feed, took the case, set it pending — and said in the feed that it
  had checked the routine, with no routine tool called.
- **Cause**: a mention's first message said only to read the posts that name the agent, then to
  work the case as the NOC's rules say; the post's request was one feed entry among many, and a
  small model followed the general instruction.
- **Reproduce**: mention an agent with a request unrelated to the case's alarms; its run reads the
  feed and works the case.
- **Repair**: the first message quotes the newest post by a person that names the agent — what it
  asks is the run's task, done with its tools, and the feed is told only what they showed. Quoted
  as a person's words, never as its rules.
- **What now catches it**: `tests/api/cases/test_noc_mentions.py::test_the_agent_is_told_what_the_post_that_woke_it_asks`.

## F172 — a Gemini agent could not write a routine: its free-form `document` came back garbled

- **What**: found live, asking a Gemini agent (OpenAI-compatible API, a flash-lite model) to write
  and check a routine (ADR #534). Three runs in a row read the guide and then answered nothing
  twice; with the provider's finish reason recorded, the answer was
  `function_call_filter: MALFORMED_FUNCTION`. Reproduced against the provider with the tools'
  real schemas: asked for the object, the model wrote `{"document": {"b": {"default":
  ",description:"}, …}}` — keys moved, values cut; asked for the same document as JSON text, it
  wrote all of it, and the appliance's check answered with the one error it had.
- **Cause**: `document` is `dict[str, Any]` — an object of any nesting with no property declared
  (`additionalProperties: true`). The provider decodes a function call against its schema, and an
  object with no shape is decoded into whatever fits.
- **Reproduce**: an `openai` agent on Gemini, asked to write and check a routine; or the provider
  called directly with `noc_check_playbook`'s schema and the guide.
- **Repair**: the `openai` adapter asks for each free-form object as a string (*a JSON object,
  written as text*) and reads it back into the object before the route sees it; text that is not
  JSON reaches the route as it is, and its refusal says what it expected. The MCP server and the
  route are unchanged. An empty answer's step and error carry the provider's finish reason.
  Verified live: the agent checked, stored and ran the routine it was asked for, reusing routine 1.
- **What now catches it**: `tests/api/noc/test_noc_providers.py::test_a_free_form_object_is_asked_for_as_json_text_and_read_back`.

## F173 — an agent's post turned a tool's name into italics

- **What**: found live, the same run as F172: the agent wrote `noc_check_playbook` bare in its post
  and the feed drew *noc check playbook* with the middle word in italics.
- **Cause**: `markdown.js` read `_…_` as emphasis anywhere, inside a word too; CommonMark does not.
- **Repair**: an underscore emphasises only outside a word (a letter, digit or underscore on
  neither side); `*…*` is unchanged.
- **What now catches it**: `tests/ui/test_noc_ux_dom.py::test_an_agents_name_with_underscores_is_not_read_as_emphasis`.

## F174 — CI ran the suite twice per job, and a failing DOM test could pass the console job

- **What**: measured on `main`'s last run: the tests job took 59 minutes on Python 3.12 and 37 on
  3.14, each running the whole suite twice — once to gate coverage, once more (`make coverage`) to
  print the number — serially, and every commit on a pull request's branch ran the workflow twice,
  as `push` and as `pull_request`. Reading the steps: `make dom | tee dom.txt` cannot fail, because
  GitHub's default `bash -e` has no `pipefail` and `tee` exits 0; its check then looks for
  `N passed`, which a line with `2 failed, 79 passed` also carries.
- **Repair**: one run, on every CPU (`make test` with pytest-xdist; each worker migrates its own
  template database, and `tests/evaluation/` shares one replay per mode on one worker), its output
  the coverage report; the eval harness runs once and its output is hashed; `pipefail` wherever a
  step pipes into `tee`; `push` on `main` only, pull requests, and a new commit cancels its pull
  request's older run.
- **What now catches it**: the console job fails with its tests (`pipefail`);
  `tests/ops/test_workflows.py` still checks every action's pin and the workflow's permissions.

## F175 — a test that drove the engine could read a history without its last batch

- **What**: found by the first parallel run of the suite (ADR #534): the behaviour record built in
  a worker differed from the committed one in `/api/situations`, `/api/situations/{sid}` and
  `/api/stats`, while the same build in a fresh process matched. Not reproduced by CPU load alone,
  nor by any order of the suite's folders; reproduced at once by a batch whose commit is slow.
- **Cause**: `tests/support/util.py::run_engine_until` stopped the engine 50 ms after the last
  event was **counted** — and the engine counts an event inside its batch, before the batch writes
  its situations' names and commits (`engine.py`, under the store's lock). On a loaded machine the
  50 ms ran out first and the batch was cancelled, neither committed nor rolled back. The product
  is not affected: the appliance never cancels its engine mid-batch, and a crash replays the
  spool from the committed cursor.
- **Reproduce**: `Engine.upkeep.flush` slowed by 300 ms; `run_engine_until(…, count=1)`; a reader
  sees no alarm.
- **Repair**: after the count, the helper takes the store's lock — it is granted once the batch
  holding it has committed or rolled back — instead of sleeping.
- **What now catches it**: `tests/ops/test_main.py::test_driving_the_engine_returns_once_its_last_batch_has_committed`.

## F176 — the storm check reported another socket's kernel drops as its own

- **What**: found by the suite's second parallel run (ADR #534):
  `tests/ingest/test_storm_check.py::test_every_trap_of_a_storm_is_kept_and_classified_once`
  failed with all 300 traps classified and 28 reported as dropped by the kernel
  (`300 + 28 == 300`).
- **Cause**: `tools/storm_check.py::kernel_udp_drops` read `RcvbufErrors` from `/proc/net/snmp`,
  which counts every UDP socket of the host's network namespace. A test in another worker filled
  its own socket's buffer during the storm, and the storm took those drops for its own. The
  product is not affected: the appliance's receiver counts its own losses; only the instrument
  misread the kernel.
- **Repair**: the tool reads the `drops` column of the storm socket's own row in `/proc/net/udp`
  and `/proc/net/udp6`, and reads it before the socket closes, since the row goes with it.
- **What now catches it**:
  `tests/ingest/test_storm_check.py::test_the_kernel_drops_counted_are_the_storms_socket_alone`.
