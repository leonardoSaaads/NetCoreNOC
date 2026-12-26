# 476. The operators' review round: what the console said too little of

Release: v0.31.0

- **Decision**: from the same lab, worked as a Broker operator and a NOC operator for hours:
  **the NOC Overview shows equipment reachability** — the elements whose monitored management
  endpoint stopped answering, worst and longest first, from the vault's checks (a switch that loses
  power or its management path sends no trap, so no case ever said it); an address only to a role
  that sees addresses, the credential only to a custodian, the elements of the reader's scope only;
  **an element is named and put in its customer from its own page** on Entities (`label.write`,
  `organizations.write`), which the Customers screen already promised; **a situation's list row
  and the merge picker name its probable root** ("linkDown on tim-rjo-barra-crs326 (ether5)" —
  the port too, so two faults of one class on one router read as two), scoped as the row is, the
  port coarsened for a viewer when it is an address; **a member reads its port** (`ether5`, from
  the trap's own ifName or ifDescr) where it read its ifIndex; a gesture on a new situation says it
  opens its NOC case; the decision bar's buttons no longer inherit a health panel's margins, and
  the member table's actions cell stays a table cell; Secrets says its status counts in words; a
  24-hour chart's gridlines are whole counts; SNMP's grey light no longer promises a check that
  never runs. **A scalar's number is a reading, not an instance** (`ingest/receiver.py`): the
  instance heuristic skips a varbind whose OID ends in `.0` when its value is a number — MikroTik's
  `mtxrHlTemperature.0 = 810` made each temperature a new alarm that no trap clears; a scalar's text
  (the DWDM corpus's `snmpTrapAddress.0`) still identifies, and `make eval` is unchanged to the
  byte (skipping every scalar moved two DWDM scenarios' entity accuracy, so it was not done). **Every stop of the
  appliance is clean**: uvicorn is told to exit and given time to, where a SIGTERM cancelled it
  mid-serve and logged "Task was destroyed but it is pending!" with a traceback. The search test
  that failed Dependabot's PR measures how long a tick holds the event loop, not its wall time.
- **Reason**: the owner asked for a review of alignment, UI/UX and explanations, tested on an
  environment close to theirs with long runs, focused on people using both planes.
