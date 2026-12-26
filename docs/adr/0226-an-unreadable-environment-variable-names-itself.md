# 226. An unreadable environment variable names itself

Release: v0.15.2

- **Decision**: `Settings.from_env` reads each numeric variable through one helper that catches the
  conversion error and re-raises a `SettingsError` naming the variable, the value it was given and
  what it expects; `parse_allowlist` does the same for the entry it could not parse. One message
  shape, the one `legacy_env_error` already uses.
- **Reason**: the project's own rule is that a setting must never fail silently, and it built two
  careful messages to honour it. Five variables were never given one, and an operator who blanks a
  line in `.env` gets a 20-line traceback naming `''`.
- **Measured**: F69. Five variables, five bare `ValueError`s; the two documented refusals name the
  variable and its replacement.
