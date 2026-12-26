# 179. `RuntimeConfig` does not grow; the config route reports precedence instead

Release: v0.13.0

- **Decision**: report the three columns from the existing route. (v0.13.0)
- **Reason**: every addition to the live-reloadable holder is a live-reload path in a running
  receiver. Reporting adds no route, no capability, no audit action and no migration.
