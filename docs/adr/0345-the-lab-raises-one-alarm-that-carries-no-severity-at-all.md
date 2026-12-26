# 345. The lab raises one alarm that carries no severity at all

Release: v0.17.1

- **Decision**: `testbed/scenarios/pon_fiber_cut.json` gains a cut-phase rectifier fault
  (`1.3.6.1.4.1.2011.6.128.1.1.4.7`) whose varbinds are an identifier and a sentence of English —
  no severity column — and which has **no clear in the repair phase**, so it is still active when
  the demo settles.
- **Reason**: measured after #337 went in, the lab read `placed {0: 2, 1: 9, 2: 1}` and
  **`unplaced 0`**, because every event in the scenario carried the ALARM-MIB column. That number is
  true and it is about a corpus chosen to make it true. A lab that places everything demonstrates
  half the census and hides the half prime directive 2 is about: the appliance's willingness to say
  it does not know. The console's `—` had nothing to render.
- **Why it never clears**: an unplaced alarm that disappears on repair is not there when an operator
  looks. It is also the realistic case — a subsystem that never implemented ALARM-MIB does not start
  reporting severity because the fibre was fixed.
- **Trade-off accepted**: `make lab-demo` now settles with one permanently active alarm. That is a
  true statement about the modelled estate, and the scenario's `role` and `notes` both say so.
- **What it is for**: it is the alarm an operator **declares** a severity on. That gesture is the
  only evidence in the building (`PREREGISTRATION-0.10.0.md` §6), and the lab now has somewhere to
  make it.
- **Measured**: cut phase 5 events -> 6; one carries no severity column; `repair` still clears the
  span on the first cycle and the ONUs from the third.
