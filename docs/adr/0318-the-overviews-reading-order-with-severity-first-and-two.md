# 318. The Overview's reading order, with severity first and two prose blocks gone

Release: v0.16.7

- **Decision** (decisions 4 and 6): **severity becomes band 1** and everything else moves down one.
  The order is: **(1) how bad is it** — active alarms by band; **(2) what is happening** —
  situations and alarms over time; **(3) where** — the estate map; **(4) which element is worst**;
  **(5) is the appliance keeping up**; **(6) what has it learned**.
- **What left, and what it answered**: the *"Your labelling"* block — a heading, a 24-word
  paragraph and two stat tiles — is **deleted from the Overview**. It answered *"how many situations
  can I judge"*, which the Labelling screen answers with the situations themselves in front of the
  operator; a counter on a different screen was a number with nowhere to act on it. The link stays,
  in the Operations group of the sidebar, where every other screen is reached. The *"Open
  situations"* list **stays**: it is not prose, it is the eight most recent situations with their
  ages, and it is the only place on this screen an operator can open one.
- **Reason**: *"how many critical alarms are active right now"* is the question that decides whether
  an operator gets out of their chair, and it was on no screen. It goes above everything that
  describes it.
- **Trade-off accepted**: an editor loses a count they had. They gain it back in one click, on the
  screen where the count is actionable.
- **Measured**, in Chromium against this release's own booted appliance holding 1 716 active alarms,
  v0.16.6 before: the Overview is **2 606 px at 390 px — 3.09 viewports** on an 844 px phone, with
  **8 charts, 4 stat tiles and 122 words of body prose** as admin (105 as editor, 74 as viewer), and
  **nothing above the fold counts an alarm**.
