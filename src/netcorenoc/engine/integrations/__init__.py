"""What the NOC tells other systems about its cases, and how it gets there (ADRs #579-#582).

* `model` — the words of the domain: an event, a notice, a field of the form, what a kind is;
* `catalogue` — every kind of destination, and what one's settings must be;
* `telegram`, `slack`, `pagerduty`, `webhook` — one adapter each: a notice into that system's own
  request, and its refusals into a sentence. An adapter knows no database, no case and no loop;
* `fanout` — which destination hears what, from what changed on a case;
* `notice` — a delivery and its case into the notice an adapter sends;
* `outbox` — the loop: what changed is written to the outbox, and the outbox is sent, in order,
  until each notice is taken.

A new system is a new adapter and a line in the catalogue: its form, its test, its retries and its
history are already there.
"""
