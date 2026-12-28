# 611. Each customer says how long it is kept, and reads its own audit

Release: v0.34.0

- **Context**: a closed case was kept for good, for everybody. A contract may ask for less, another for more; and a
  customer's admin could not see who had touched its data, since the log is the whole appliance's.
- **Decision**: under *Records*, on the customer's page, for how long after it closes a case keeps its **files**, and
  **what was written in it**: for good until somebody says otherwise, from thirty days to ten years. What stays is what
  the year's figures and the contract need: dates, priority, cause, resolution and outages.
- **A case of two customers waits for both.** One that asks for good keeps it for good. A case closed before cases said
  whose they are (migration 66) is never erased.
- **What it would erase today is counted before it is saved**, and erasing anything asks for the person's own proof.
- **The database erases, not the application** (`erase_cases`): a closed case is read-only to the appliance's role, and
  stays so. A batch at a time, each one in the audit log.
- **An audit row says whose it is**, worked out from what it is about in one place, and **the hash covers it**: taking a
  customer out of a row breaks the chain. A row about nobody's data (settings, people, brokers without a customer) is
  the appliance's. Retention never touches the log.
- **The customer's export proves each line, not that none is missing**: only the whole chain does, and it names
  everybody. Somebody with the whole log can check one against the other.
- **Trade-off**: rows written before this release name no customer, so a customer's part of the log begins with it. No
  period is suggested: Brazil's LGPD sets none, and the contract does.
