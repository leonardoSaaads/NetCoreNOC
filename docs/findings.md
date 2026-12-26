# Open findings

Every finding this project has issued and not closed: what it is, how to reproduce it, what the
reproduction printed, why it matters or what would repair it, and its disposition. The series is
continuous and never renumbered; **the next one is F177**.

**A finding leaves this page when it is closed** ([decision #565](adr/0565-the-readme-shows-the-product-working-for-five-minutes.md)). A closed one
named anywhere — a docstring, a test, the `CHANGELOG` — is read with its reproduction and its
measurement in the last version that carried it:

```sh
git show 0006424:docs/findings.md | sed -n '/^## F138 /,/^## /p'
```

F1–F55, F57, F59 and F60 are older still: the reviews that issued and closed them are at commit
`3ecf237` (see [`record.md`](record.md)).

Run every command below from the repository root with the virtualenv active.

---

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
