"""What the network is, besides what it says: who answers, who is wired to whom, how a port is.

Traps say what a device noticed. This domain asks the rest: whether each element still answers
(`silence.py`, ADR #605), which element is on the other end of each port (`wiring.py`, ADR #608),
and how the ports that circuits pass are (`ports.py`, ADR #614). It signs in with **the broker's
own access** (`access.py`, `reader.py`, ADR #612), never with the NOC's vault, which it does not
import; the trap path never waits for it.
"""
