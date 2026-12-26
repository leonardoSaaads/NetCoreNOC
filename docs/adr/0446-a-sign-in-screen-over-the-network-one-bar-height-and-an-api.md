# 446. A sign-in screen over the network, one bar height, and an API reference

Release: v0.30.0

- **Decision**: the sign-in card holds only what signing in needs, over a self-hosted artwork
  (`login-bg.svg`, drawn by `tools/login_art.py`; `img-src 'self'`). The two declarations it carried
  made the first-run card taller than a laptop: two-factor moved to Your account → Password, "cannot
  get in" became one line or the recovery link. The wordmark and the top bar share `--bar-h`, so
  their rules meet. Every route has a one-line reference entry (`api/reference.py`) written into the
  OpenAPI schema with its capability and scope read from the tables; Service tokens draws a
  searchable reference from it (`GET /api/reference`), narrowed to what a chosen role or token may
  call, and Visibility shows the common policies as complete documents.
