# 601. The NOC is asked once whether a fault is over

Release: v0.34.0

- **Context**: when a situation resolves, its case goes to *Validate resolution* and the agent that holds it is woken
  to confirm (#521). Taking the case to confirm it makes it *Working*, and the loop, seeing a live case with a
  resolved situation, asked again half a minute later: an agent that did not resolve at once was woken without end,
  each time with a new OTDR scan and new tokens. A person could not keep such a case, nor let it wait for its RCA.
- **Decision**: the NOC is asked once each time a situation ends. `noc_case.confirm_asked_at` says when, written by a
  trigger on the status, as `restored_at` is. After that the case stays where its owner puts it: worked, pending, or
  back in the queue for another to confirm.
- **With nobody to ask, it resolves by itself**: also a case that a routine set to wait before anyone took it, which
  went to *Validate resolution* with no owner and stayed there.
- **What is left to do is said the whole time**: while its situation is over, a case being worked still reads
  *Confirm the service is restored, then resolve it*, and an agent given it later is told the same.
- **Found in the lab**, on Kubernetes, with a fibre cut, repaired, and an agent that measured again and stopped.
- **Trade-off**: a case nobody resolves after that waits for its owner. Its clocks and its escalation still run.
