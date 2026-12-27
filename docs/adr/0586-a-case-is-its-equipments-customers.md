# 586. A case is the customer's whose equipment is in it

Release: v0.33.0

- **Context**: a case's customer had two answers. The heading, the queue, the agents it was given to and who could be
  mentioned took it from the **broker** that heard it; plugins, tickets, email and who may open it took it from the
  **equipment** in it. One broker often hears equipment of several customers, and then the two disagree: the console
  said one customer while the other's Jira got the ticket, and an agent hired for the right one was not given it.
- **Found with it**: in a case with equipment of two customers, a reader limited to one was shown the other's name and
  the summary written for it.
- **Decision**: one answer, the equipment's, in one place: `store/noc/whose.py`, read by every statement that asks.
  `customers` is every one with an element in the case; `customer` is the one, and none when there are two. The broker
  that heard it is still shown, as the broker, to whoever may see its customer.
- **Two customers in one case**: it is neither's alone. No plugin or ticket is told of it, an agent works it only if it
  serves both, and each reader is shown the customers of their own scope, their summary and nothing of the other.
- **A closed case keeps whose it was**: a trigger writes `noc_case.customers` as it closes. Elements change hands and
  alarms are pruned; what a record says happened does not. One closed before this release answers as an open one does.
- **Left as it was**: a routine still acts for the customer of the case's root element alone. It is the equipment it
  signs in to, so it is the only one whose credentials it may use.
- **Trade-off**: the customer of an open case follows its elements, so moving an element to another customer moves its
  cases. That is the point of moving it.
