# 44. The external-API scoring criterion is rejected on the correlation hot path

Release: v0.6.0

- **Decision**: no outbound call ever decides a link; an external signal, if ever wanted, is
  advisory or offline. (v0.6.0)
- **Reason**: a per-decision network call at trap rate is a self-inflicted denial of service and an
  SSRF surface on the one path this project treats as sacred. The right answer to *"the formula is
  too rigid"* is a swappable **local** scorer. The strictest option is not having the socket, and
  `score()` is typed pure so the type system forecloses it.
