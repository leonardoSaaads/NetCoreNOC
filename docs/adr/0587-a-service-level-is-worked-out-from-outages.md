# 587. A service level is worked out from outages, and is optional

Release: v0.33.0

- **Context**: a customer's contract says how its circuits are measured, and no two say it alike: the availability of
  the month, the mean time to repair, its 95th percentile, the time one 10G wavelength was down in six months. And an
  alarm system is a poor judge of it: a trap may never arrive, one may be lost while being processed, and the port
  that is down may carry no circuit at all.
- **What contracts do**: carriers count from the trouble ticket, not from the alarm ([Verizon's wavelength
  SLA](https://www.verizon.com/business/service_guide/reg/cp_wss_plus_sla.pdf), [CALNET category
  23](https://www.crowncastle.com/pdfs/category-23-service-level-agreements-(sla).pdf)): availability per circuit and
  calendar month, planned maintenance and the customer's side left out. Monitoring tools that work it out from alarms
  disagree on what to do with a time they have no data for;
  [SAP](https://support.sap.com/en/alm/sap-focused-run/expert-portal/service-availability-management.html) has a
  person confirm an outage before it counts.
- **Decision**: keep the **outage** — a circuit, from then to then, and how much of it counts, with why — and work
  every measure out from it when a month is read. An outage is put on a case by a person, or written by hand when no
  alarm came. No alarm makes one by itself, and nothing is sent to a customer: somebody reads the month first.
- **Optional, and not what the console is for**: off for every customer until turned on, a link in its circuits, no
  item in the navigation. It is two tables, `noc_sla` and `noc_outage`, that nothing else reads.
- **Six measures, not a language**: availability, time down, mean and 95th percentile of the time to repair, the
  longest, how many; each over 1, 3, 6 or 12 months, of the circuits some words find. Whoever measures in another way
  takes the outages as a CSV, or from `GET /api/noc/customers/{id}/sla`.
- **On a case, its times are the case's**: it begins at the first alarm of the fault, or when the case was opened, as
  the contract says, and ends when the case is restored. A trigger keeps it so (0066), through a case that comes back
  or is merged into another. A time a person wrote stays.
- **It says what it cannot know**: the page ends with the outages still open, when this appliance dropped traps, and
  that a trap that never arrived is not there. A figure is never rounded up: 99.9996 % is not 100 %.
- **Whose**: every statement names the customer, and an outage goes on a case only while that customer has equipment
  in it. It is for whoever works cases, never for an agent, viewer or plugin.
- **A circuit with outages is not removed**, or last month's report would change: the day it ceased is written instead.
- **Trade-off**: a month is only as good as what people recorded, and it is worked out each time it is read, so
  correcting an outage changes a month already printed. The audit log has who corrected what, and from what.
- **Left out**: latency, loss and traffic, which no trap carries; service credits and penalties, which are the
  contract's arithmetic and not the network's; sending the report by itself; a copy of each month as it was sent.
