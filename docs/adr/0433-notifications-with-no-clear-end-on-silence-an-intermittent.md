# 433. Notifications with no clear end on silence; an intermittent fault is held

Release: v0.28.0

- **Context**: `coldStart`, `warmStart`, `authenticationFailure`, `entConfigChange`,
  `upsTrapOnBattery` (resent each minute while on battery) and `upsTrapTestCompleted` define no
  clear, so their alarms stayed active and every reboot left a `new` situation for good. And a port
  bouncing every ten minutes opened one situation per bounce — the #410 hold had always expired.
- **Decision** (`occurrence.settled`, replacing the clear-hold query in the sweep): alarms of the
  bundled, cited `known_oids.OCCURRENCE_NOTIFICATIONS` end after `CLEAR_HOLD_S` of silence and leave
  the window like a received clear; all other classes keep #274's rule. A cleared situation holding
  a fingerprint with three activations in the flap detector's hour (its second bounce) stays live
  until that is no longer true, so later bounces rejoin it. A single bounce keeps #410's hold. The
  flap memory is in process: after a restart the ordinary hold applies.
