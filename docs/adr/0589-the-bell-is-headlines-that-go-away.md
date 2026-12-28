# 589. The bell is headlines that go away

Release: v0.34.0

- **Context**: the bell printed each warning in full, kept every mention until its case was opened, and counted
  standing warnings, so its number never reached zero. It was reported as more of a nuisance than a help.
- **Decision**: a line is a headline of a few words and the link to the screen that deals with it, and every line has
  a ×. *Clear all* does the rest. The full sentence stays in the log and on that screen.
- **A mention** is one line per case however many there were, leaves when its case is opened or closed, or after 14
  days, and the row is deleted once read. The case keeps the conversation.
- **A warning** is a condition, not a message: × hides it from that person for seven days, and it comes back if it is
  still true. Security ones too, which is why the hiding ends. It leaves by itself when fixed.
- **The number counts what is new to you**: mentions, and traps being lost now. Standing warnings are a dot.
- **A warning is known by its rule**, not by its text: "the last backup finished 27 h ago" is the same warning an hour
  later, and hashing the sentence brought it back every hour after it was hidden.
- **Reason**: notification centres agree on short titles that link, on dismissing one or all, and on expiry:
  [SAP Fiori](https://www.sap.com/design-system/fiori-design-web/v1-145/ui-elements/notification-center/usage),
  [Visa](https://design.visa.com/patterns/notification-tray),
  [Apple](https://developer.apple.com/design/human-interface-guidelines/notifications.md),
  [Courier](https://www.courier.com/guides/how-to-build-a-notification-center/chapter-3-best-practices-for-notification-centers).
- **Trade-off**: there is no archive of past notifications. The audit log and the case are the record.
