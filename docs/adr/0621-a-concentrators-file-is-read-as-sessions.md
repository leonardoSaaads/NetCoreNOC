# 621. A concentrator's file is read as sessions

Release: v0.35.0

- **Context**: for a fibre the case draws the OTDR trace (#595). For subscribers that fell, the evidence is the RADIUS
  file of the concentrator, thousands of lines in which the answer — how many, when, why, on which port, and whether
  they came back — has to be counted by hand.
- **Decision**: a text in a case is also read as sessions when it is one of the files the open-source platforms write:
  accel-ppp's log, VyOS's (the same lines in the system log), and FreeRADIUS's `detail`, `radacct` and `radius.log`.
  The case says the worst moment in a sentence and draws who was online, why sessions ended and how sign-ins went,
  with a table by port. *Picture* saves it, as of a trace.
- **Told by what ended it**: the line, the concentrator, or somebody who asked for it; the `Acct-Terminate-Cause` of
  RFC 2866 is beside it. The colour is never the only word.
- **No subscriber is named**, in the picture or in the answer. Shared secrets and password fields are hidden before the
  file is stored, as in every file (#603).
- **A routine gets the same numbers** (`online`, `peak`, `lost`, `lost_place`, `lost_cause`, `back`, `unanswered`), to
  decide and to write in the case.
- **Its clock is the writer's**: where the file names no time zone the screen says so, and converts nothing.
- **Not done**: a live connection to a RADIUS server. The NOC reads what is brought to it, by a person or a routine.
