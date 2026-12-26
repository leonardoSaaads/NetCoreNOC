# 561. Signing in is one card that never scrolls, asking one thing at a time

Release: v0.31.0

- **Context**: the first sign-in put the password card and the whole enrolment — QR code, recovery
  codes, checkbox, code — side by side. At 1768x892, an ordinary laptop, the second panel ran past
  the window and its last field, the code, was below the fold. The forced change asked again for the
  username and one-time password typed a second earlier. A wrong code answered *"Your session has
  ended. Sign in again."*: the client words every 401 that way, and dropped the server's *"That code
  is not right. 4 more tries."*
- **Decision** (replaces the layouts of #446 and #482, not their rules):
  - One centred card for every step; the second step takes the first one's place. The product's
    column of text goes: somebody signing in already has the product.
  - The first time is three stages with a mark each — **Scan, Recovery, Code** — one on screen. The
    sixth digit submits. "I've kept them" opens once the codes were copied, saved or shown, in place
    of a checkbox that recorded a claim.
  - The forced change shows who is signing in and asks only what is new.
  - Three heights in the stylesheet: ordinary, `short` (680 px) and `flat` (480 px, a phone on its
    side, two columns). `100svh`, so a phone's address bar is counted.
  - A 401 before a session exists is the server's sentence (`signingIn`), never an ended session.
- **Consequences**: measured in Chromium, all ten states at eight sizes from 1768x892 to 320x568 and
  667x375: none scrolls. The server's contract is untouched — the challenge, its five tries and the
  codes shown once are #482's. Password managers file the new password under the right name.
