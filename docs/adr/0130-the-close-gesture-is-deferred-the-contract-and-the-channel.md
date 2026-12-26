# 130. The close gesture is deferred; the contract and the channel ship

Release: v0.9.1

- **Decision**: ship the endpoint and the channel column; do not add the buttons. (v0.9.1)
- **Reason**: two more buttons would put **five** near-identical click targets in one row, two
  differing only in a trailing word, on the one path where a mis-click is not an annoyance but a
  **silently wrong label**. Repurposing an existing control is worse: an operator who has clicked
  Confirm a thousand times would start closing situations by doing it.
