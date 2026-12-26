# 483. The Overview before the first trap: three pictures instead of a paragraph

Release: v0.31.0

- **Decision** (`ui/app/views/parts/firstrun.js`): with no device, alarm or situation yet, the
  Overview shows three panels, each a drawing first — (1) equipment pointing its traps at the
  appliance, with the trap destination to copy and a live "waiting" mark; (2) alarms grouped into a
  situation, confirmed, then *Start working this* opening a NOC case; (3) the NOC working it to the
  end. A test trap command and where to look when nothing arrives are folded below. The screen
  becomes the real Overview by itself when the first trap arrives.
- **Reason**: the person who sees this screen is the one who knows least; a paragraph was the
  wrong medium for three steps.
