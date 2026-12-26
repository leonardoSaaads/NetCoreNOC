# 285. The disagreement prompt interrupts on two steps, and a cancel does not write

Release: v0.16.3

- **Decision** (decision 6): the confirmation appears **only** when the row's learned
  `severity_rank` is non-null, **is itself inside the 0–4 vocabulary scale**, and differs from the
  declared rank by **≥ 2**. Confirm writes the declaration; **cancel does not write it**.
- **Correcting the brief**: §IV.2 reads the decline as *"kept, with the disagreement recorded"*. A
  cancel that writes anyway is not a confirmation — it is a notification wearing a dialog's
  clothes, and the second one an operator meets is dismissed unread. The prompt is rare by
  construction precisely so that it can afford to mean something.
- **Where the disagreement is recorded**: server-side and without trusting the client. A
  `kind='severity'` write records `declared_rank` and the distinct learned ranks of that class's
  alarms in its `label.set` audit row. No training row — decision 286.
- **Why an out-of-scale learned rank does not prompt**: F99's integer scale (ranks 10, 20, 30) is
  not the declaration's scale, so the appliance holds no *comparable* opinion and has nothing to
  interrupt with. The guard is `|declared − learned| ≥ 2` **on 0–4**, not on whatever integers a
  vendor chose.
- **Measured**: on the corpus, **0 of 2 252** alarms resolve a severity at all, so the prompt is
  unreachable there. It is rare by construction and the measurement says so rather than the design.
