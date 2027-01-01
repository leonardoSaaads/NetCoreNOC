# 618. A service is back when its last alarm cleared

Release: v0.35.0

- **Context**: in the laboratory a fibre was spliced at 05:38, the ports came back in seconds and the last alarm
  cleared at 05:38:32. The three outages on the case ended at 05:43:40. A situation whose alarms all cleared waits five
  minutes for a bounce (#410), up to an hour when one keeps coming back (#433), and the case hears of it only then. That
  moment was written as the restoration: each outage in the customer's report (#587) and the case's time to restore
  (#466) were that much longer than the fault.
- **Decision**: when a case is set to *Validate resolution* or resolved, its service came back when the last alarm of
  its situation cleared. The wait still decides when the NOC is asked, and no longer what is measured.
- **With an alarm still on**, the moment is the person's who says it is over, as before.
- **A case that goes on loses it**, as before; if nothing came back, it is the same moment again.
- **What is already written stays**. An outage of an earlier release keeps its end, and *Change* corrects it.
- **Trade-off**: a case that was pending when its alarms cleared still counts the rest of that wait as paused, so its
  time to restore may be a few minutes short.
