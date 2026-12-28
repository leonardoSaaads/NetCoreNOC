"""What the network is, besides what it says: who answers, who is wired to whom, whom a cut hits.

Traps say what a device noticed. This domain asks the rest: whether each element still answers
(`silence.py`, ADR #605), which element is on the other end of each port (`lldp.py`, ADR #608),
and which circuits and customers run over what is down (`impact.py`, ADR #609). It reads the store
and may use the NOC's vault; the trap path never waits for it.
"""
