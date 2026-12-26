# Integrations

The NOC tells your team about its cases where the team already is: **Telegram**, **Slack**, **PagerDuty**,
or any system that takes a signed HTTP request. Everything is on **NOC → Integrations**; an admin sets it up.
The decisions behind it are [#579](adr/0579-what-leaves-the-noc-waits-in-an-outbox.md) to
[#582](adr/0582-one-screen-connects-a-system-and-tries-it-first.md).

## Connect one

1. **Add integration**, and choose the system.
2. Fill in **where** it writes; the table below says where each value comes from.
3. Choose **what it hears**. It starts on what most teams want.
4. **Send a test and save.** What cannot be reached is not saved: the other side's reason is shown instead.

| System | What it needs |
|---|---|
| **Telegram** | In [@BotFather](https://t.me/BotFather), `/newbot`, and copy the **token**. Press **Find**, add the bot to your group with the button that appears, and the group is chosen by itself. One person works too: write to the bot first |
| **Slack** | **Create the Slack app** opens Slack with the app already described: create it, **Install to workspace**, and copy the **Bot User OAuth Token** (`xoxb-…`). Then the channel, `#noc`. A private channel needs `/invite @NetCoreNOC` |
| **PagerDuty** | On the service, **Integrations → Events API v2**, and copy the **integration key**. Then the region your account is in |
| **Webhook** | The receiver's address, and the signing secret the form makes. Copy it: it is shown once |

On Kubernetes with `networkPolicy.egress.restrict`, the appliance goes out on port 443 alone. For a webhook
on another port, add it to `networkPolicy.egress.extra`.

## What it hears

| | Told when |
|---|---|
| **New case** | a case is opened, or becomes as serious as the priority you chose |
| **Not taken in time** | nobody took it within its [target](console.md#noc--work): 25 minutes for a critical one, 1 hour, 2 hours |
| **Needs a person** | the agents handed it to the NOC team |
| **Priority raised** | it became more serious |
| **Taken, waiting, back in the queue** | it changed hands, or waits for somebody |
| **Resolved** | it is over, with how it ended and how long it took |

**Priority** and **Customers** narrow it. **Names: Hide** sends the number, the priority, the status and the link, and
keeps the case's title, the customer and the people here.

**One message for each case.** Telegram and Slack get one message, kept up to date in silence; what you chose
to hear answers it, with a sound. PagerDuty gets one incident, acknowledged when somebody takes the case and
resolved with it. Nothing is read back: acknowledging in PagerDuty does not take the case here.

Notices carry a link once this console has an address (**Settings → Email**).

## When one does not answer

Its notices wait, in order, and are tried again: after 5 seconds, then twice as long each time, up to
5 minutes, or after what the other side asked. The others are not held back. After 3 minutes it is a warning
in the bell and on **Settings → System → Availability**.

- A case that ended meanwhile is not told, and neither is "nobody took it" once somebody has.
- A notice the other side will never accept, or not taken in a day, is **Not sent**: the integration's page
  says why and offers **Send again**.
- After fixing something on the other side, **Send a test**: once it arrives, what waits goes at once.

A notice is told **at least once**. If the appliance stops between sending one and writing that down, it goes
again: PagerDuty and a webhook's receiver recognise it by its id; a chat shows it twice.

## A webhook, for the receiver

Each notice is a `POST` signed as [Standard Webhooks](https://www.standardwebhooks.com) describes, so its
libraries verify one in most languages.

```http
webhook-id: int_4f…_change_812
webhook-timestamp: 1798300800
webhook-signature: v1,K5oZfzN95Z9UVu1EsfQmfVNQhnkZ2pj9o9NDN/H/pI4=

{"type":"case.opened","timestamp":"2026-12-26T16:00:00Z",
 "data":{"message":"New critical case",
         "case":{"id":128,"priority":"critical","status":"NOC queue","resolved":false,
                 "title":"Fibre cut core-1 → core-2","customer":"Acme Telecom","owner":null,
                 "url":"https://noc.example.com/#/cases/128"}}}
```

`type` is `test` or `case.` and one of `opened`, `late`, `people`, `raised`, `moved`, `resolved`. Answer any
`2xx`; anything else is tried again, with the same `webhook-id`. The signature is
`v1,` and the base64 of HMAC-SHA256 over `<id>.<timestamp>.<body>`, with the bytes after `whsec_` (base64) as
the key:

```python
import base64, hashlib, hmac, time


def from_netcorenoc(secret: str, headers, body: bytes) -> bool:
    stamp = headers["webhook-timestamp"]
    if abs(time.time() - int(stamp)) > 300:
        return False
    key = base64.b64decode(secret.removeprefix("whsec_"))
    signed = f"{headers['webhook-id']}.{stamp}.".encode() + body
    mine = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(f"v1,{mine}", headers["webhook-signature"])
```

`http://` is accepted only for an address inside your network; anywhere else needs `https://`.
What protects tokens, and what leaves, is in [`security.md`](security.md#what-leaves-the-appliance-adrs-579-582).
