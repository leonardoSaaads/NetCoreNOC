# 588. A merge is one window that draws its result

Release: v0.34.0

- **Context**: *Merge another situation in* asked *New or Open?*, then listed situations under a paragraph each, and
  its confidence slider pushed *Clear all* onto a second line when it reached 100 %. Operators reported not knowing
  what would happen to which situation.
- **Decision**: one window. New and Open are one list, most likely first, each row with the facts that rank it
  (devices in common, the same customer, how close they started). Picking a row draws which situation joins which and
  how many alarms the result holds, and the button says it. Nothing is sent before the button.
- **Which one survives is not asked**: an Open situation always does, since it is confirmed work and may have a case.
  Asking *New or Open* first made the operator answer a question the server already knew.
- **Three words for how sure**: *Unsure*, *Likely*, *Certain* carry 40, 80 and 100 %. The API still takes any
  percentage, and below 50 % a gesture still teaches nothing. **Trade-off**: the console no longer gives a value in
  between, and the models weigh three levels of what an operator says instead of a hundred.
- **What others do**: [PagerDuty](https://support.pagerduty.com/docs/edit-incidents) and
  [incident.io](https://docs.incident.io/incidents/merging) merge from the incident, search the target in the same
  window and say what becomes of the one merged;
  [Microsoft Defender](https://learn.microsoft.com/en-au/defender-xdr/merge-incidents-manually) names the survivor.
- **Fifty members at a time**: one storm's situation held 1 458 alarms and its card was a page 56 616 px tall. Fifty
  rows are drawn, then a hundred more or all of them. The header's box still marks every member, drawn or not.
- **Measured**: that page is 2 448 px tall now.
