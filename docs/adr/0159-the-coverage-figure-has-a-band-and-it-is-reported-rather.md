# 159. The coverage figure has a band, and it is reported rather than removed

Release: v0.10.1

- **The cause is exact**: the receiver's fuzz properties feed random bytes to the BER decoder with
  no derandomisation, so which malformed-datagram branches get exercised varies. **Nothing else in
  the suite drifts at all.**
- **Decision**: report the band — `96.10 %–96.21 %` over two runs, ±0.11 points, with the receiver
  named as the whole of it. (v0.10.1)
- **Reason**: derandomising trades **a real fuzzer for a stable number** — the value of random bytes
  against a BER decoder is that it tries inputs nobody thought of. Excluding the module hides the
  variance instead of measuring it, and the receiver is the ingest path.
