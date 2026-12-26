# 580. Each system is an adapter, and a case is one message there

Release: v0.33.0

- **Decision**: a kind of destination is one module with a description (its fields, where each value comes from,
  its pace) and one function that sends a `Notice`. It knows no database, no case and no loop, so a new system
  brings no storage, no retries and no screen of its own.
- **Telegram, Slack, PagerDuty and a signed webhook first.** WhatsApp is not one of them: it needs a business
  account verified by Meta, templates it approves, and a price for each message. Telegram needs a bot anybody
  makes in a minute.
- **One message for each case**: edited in silence as the case moves, and answered, with a sound, by what the
  team asked to hear. Five messages about one fault teach people to mute the channel.
- **PagerDuty's incident follows the case** (trigger, acknowledge, resolve), keyed by the integration and the
  case, so a repeat changes nothing.
- **The webhook is Standard Webhooks'**: a published contract with libraries, instead of one more signature to
  implement. The agents' own webhook keeps its earlier format.
- **What a device sent is text**: every value is escaped for its system, so a trap cannot write markup or a
  link, or call a whole channel.
- **Nothing is read back.** An acknowledgement there would act here without the person's role or name.
