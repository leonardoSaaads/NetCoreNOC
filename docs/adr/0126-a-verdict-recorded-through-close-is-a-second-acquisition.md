# 126. A verdict recorded through `close` is a **second acquisition channel**

Release: v0.9.1

- **Decision**: record the channel, and it is not optional; report per channel, never averaged.
  (v0.9.1)
- **Reason**: closing a situation **selects for resolved incidents** — a different population from
  spontaneous browsing. The failure mode is **retroactive**: two populations in one undifferentiated
  column destroy the bias characterisation for rows *already written*. A release that raises the
  labelling rate without recording which population it raised has **damaged the corpus while
  appearing to improve it**.
