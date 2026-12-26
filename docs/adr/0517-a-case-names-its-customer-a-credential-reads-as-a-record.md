# 517. A case names its customer; a credential reads as a record page

Release: v0.31.0

- **Decision**: every case carries the customer its broker belongs to (and the broker): a column in
  the queue, a link in the case's heading. A credential in Access opens as a record page — its acts
  in the header, the reason its light shows, three cards (connection, access, custody), its leases
  and history, and deletion at its foot.
