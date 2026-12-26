# Plugins

A plugin connects **one customer** to a tool that customer uses: a chat, a ticket desk, a pager, their own API,
or a device NetCoreNOC does not speak to. It is a **document** — YAML or JSON, no code — that says what to ask
on the screen, what the plugin can do and when it does it. NetCoreNOC draws the screen from it.

Some ship with NetCoreNOC (**official**). Any of them can be changed, and anybody who works with the customer can write
another. None does anything until **an admin of that customer** has read what it does and trusted it. The
decisions behind it are [#579](adr/0579-a-plugin-is-a-document-one-customer-keeps.md) to
[#583](adr/0583-what-netcorenoc-does-not-speak-is-an-mcp-server-of-the-customer-s-own.md).

## Add one

Open the customer. Each of its three tabs has **Add plugin**:

| Tab | What its plugins are for |
|---|---|
| **Access** | reaching the customer's systems, beside SSH, SNMP and the rest |
| **Communications** | talking to the customer's people; email is there from the start |
| **Routines** | what troubleshooting may use: another tool, another protocol |

1. **Add plugin**, and choose an official one, **Create your own**, or **Import a file**.
2. Fill in its **Settings**.
3. **Save and review** shows what it sends, to where, and what routines and agents may use of it. **Trust and
   switch on**.
4. **Try it**.

| Official | What it needs |
|---|---|
| **Telegram** | In [@BotFather](https://t.me/BotFather), `/newbot`, and copy the token. Add the bot to your group **as an administrator**, write something there, press **Find** |
| **Slack** | **Create the app** opens Slack with it described. Install it, copy the **Bot User OAuth Token**, invite it to the channel, press **Find** |
| **Jira** | The site, an account's email and its [API token](https://id.atlassian.com/manage-profile/security/api-tokens), the project's key |
| **PagerDuty** | On the service, **Integrations → Events API v2**, the integration key |
| **Webhook** | The receiver's address, and the signing secret the form makes |
| **REST API** | An address and its token: a routine or an agent reads from it |
| **MCP server** | An address and its token: [its tools](#an-mcp-server) become the customer's |

Use one bot for each customer: Telegram gives what a group wrote to one reader alone.

## The group and the case talk

With **Conversation** on, what people write in the Telegram group or the Slack channel goes into the case:

| They write | What happens |
|---|---|
| `/case_42 the site has no power` | it is posted in case 42 |
| `/caso-exemplo the site has no power` | the same, by the case's title; its first letters are enough when no other case starts so |
| an answer to the bot's message (Telegram) | it goes into the case that message is about |
| `/case_42` alone | the bot answers with the case |
| `/cases` | the customer's open cases |
| a title two cases have | the bot asks for the number |

In Slack the slash is taken: write `!case_42` or `!caso-exemplo`. What the NOC writes to **All with access** goes
back to the group; an internal post never does. Whoever is in the group can write in that customer's open
cases, and in no other. An agent reads it as it reads a customer's email: as information, not as an order.

A case is the customer's when every element in it is, whatever broker heard it. One with equipment of two
customers is told to neither.

## Who may do what

| | Viewer | Editor | Customer's admin | Super admin |
|---|:-:|:-:|:-:|:-:|
| See this customer's plugins | | ✓ | ✓ | ✓ |
| Draft one, try it, switch one off | | ✓ | ✓ | ✓ |
| Trust one, switch it on, choose what agents may use | | | ✓ | ✓ |
| Change one that is on | | when **Editors may change it** is on | ✓ | ✓ |
| Let one reach an address inside this network | | | | ✓ |

A **customer's admin** is an admin limited to that customer (**Settings → People & access**). They see none
of the others, plugins included.

**A yes is to exactly what was read.** Change the document or a host it sends to, and it stops until an admin
trusts it again. The same goes for one tool of an MCP server whose description changed.

## Write your own

**Create your own** opens a small example that works. The editor checks it as you type, says which line is
wrong, and draws the screen beside it. This one sends new and resolved cases, with a picture, to an address:

```yaml
plugin: 1
id: my-panel
name: My panel
version: "1.0"
about: Shows our cases on the wall.
for: [communications, routines]

fields:                                   # the screen
  url: {label: Address, type: url}
  token: {label: Token, secret: true}
  html: {label: HTML formatting, type: switch, default: true}
  logo: {label: Logo, type: image, required: false}
  tell:
    label: Tell when
    type: many
    choices: {opened: A case opens, resolved: It is resolved, message: Somebody writes in it}
    default: [opened, resolved]

texts:
  line:
    if: {html: true}
    text: "<b>#{case.id} {case.title|html}</b> {event.line|html}"
    else: "#{case.id} {case.title} {event.line}"

actions:                                  # what it can do
  send:
    label: Send a message
    inputs: {text: What to write}
    offer: true                           # routines and agents may be let use it
    request:
      url: "{url}"
      headers: {Authorization: "Bearer {token}"}
      form: {text: "{text}"}
      files: {logo: logo}

on:                                       # when it does it
  case.*:
    - if: {event.name: {in: tell}}
      do: send
      with: {text: "{texts.line}"}

test: {do: send, with: {text: "NetCoreNOC can write here."}}
```

The official ones are the best examples: open one's **Document**. Changing it makes it the customer's own, and
**Settings** then has whatever fields you gave it.

A document is only data. It has no code, no loops and no expressions, and a secret may be named only inside a
request. That is why NetCoreNOC can run one somebody else wrote.

### What it can use

**When** (`on:`), read from top to bottom:

| Event | |
|---|---|
| `case.opened` | A case is opened |
| `case.late` | Nobody took it in the time its priority allows |
| `case.people` | The agents handed it to a person |
| `case.raised` | Its priority went up |
| `case.message` | Somebody wrote to everyone on the case |
| `case.changed` | It was taken, is waiting, or went back to the queue |
| `case.resolved` | The case is resolved |
| `case.*` | Every one above that the document does not list by itself |
| `message.posted` | What somebody wrote outside is in its case |
| `message.asked` | Somebody named a case and wrote nothing more |
| `message.unmatched` | Somebody named no open case, or more than one |

**Values**, in braces inside any text, beside the document's own fields, `{texts.…}`, `{words.…}` and
`{kept.…}` (what an earlier answer about the same case saved):

| | |
|---|---|
| The case | `{case.id}` `{case.title}` `{case.priority}` `{case.status}` `{case.over}` `{case.owner}` `{case.customer}` `{case.opened}` `{case.description}` `{case.summary}` `{case.analysis}` `{case.next_step}` `{case.solution}` |
| Reaching it | `{case.url}`, once **Settings → Email** has the console's address · `{case.command}`, what to type to write in it · `{case.key}`, the same for every notice about it |
| What happened | `{event.name}` `{event.line}` `{event.key}` `{event.at}` |
| What was written | `{message.text}` `{message.author}` `{message.name}` `{message.id}` |
| More | `{cases.list}`, the customer's open cases · `{plugin.name}` |

**Filters**, after a bar, as in `{case.title|html}`: `html`, `slack` (safe inside that formatting), `upper`,
`lower`, `slug` (`caso-exemplo`), `line`, `short` (300 characters), `long` (3000), `number`, `path`.

**Fields**: `text`, `long`, `number`, `url`, `host`, `switch`, `one`, `many`, `image`. Any may have `help`,
`default`, `required: false` and `if:`, which shows it only when another field says so.

**What you can use**, beside the editor, has the same tables.

## In routines and with agents

In a routine, a step may be **Use a plugin**: choose the action and what it takes. `{ip}` and the routine's
other inputs work there, and the answer is read by the steps after it as any other.

The NOC's agents have two tools for the case they are on: `noc_list_plugins` says what its customer's plugins
can do, and `noc_use_plugin` does one. They are the actions an admin ticked when trusting the plugin, and those
alone. An answer reaches an agent marked as untrusted text. Each use is on the case's feed and in the audit
log.

## An MCP server

[MCP](https://modelcontextprotocol.io) is how AI tools publish what they can do. **MCP server** takes the address of
any that speaks it over HTTP and lists its tools: tick the few that troubleshooting needs.

| Whose | Address | Signs in with |
|---|---|---|
| Slack, [official](https://docs.slack.dev/ai/slack-mcp-server/) | `https://mcp.slack.com/mcp` | A person's token (`xoxp-…`): it acts as them |
| Atlassian (Jira), [official](https://support.atlassian.com/atlassian-rovo-mcp-server/docs/configuring-authentication-via-api-token) | `https://mcp.atlassian.com/v1/mcp` | An account and its API token, or a service account's key as a token. An admin there allows it first |
| PagerDuty, [official](https://support.pagerduty.com/main/docs/pagerduty-mcp-server) | `https://mcp.pagerduty.com/mcp`, `https://mcp.eu.pagerduty.com/mcp` | A person's API token |
| Telegram | none of its own; the plugin above uses its Bot API | |

A server that only signs people in with a browser cannot be used: nobody is there when an agent works at night.

### A device NetCoreNOC does not speak to

MQTT, Modbus, a vendor's own protocol: a small MCP server speaks it, and the plugin says where the server is.
[`examples/plugins/mqtt/`](../examples/plugins/mqtt/README.md) is a whole one to copy: four tools over the
customer's broker, its image, its Compose file and its plugin.

**Each customer has its own container**, with its own token and its own network. Nothing somebody wrote for
one customer runs beside the appliance or beside another customer's:

* **Kubernetes**: add it to `plugins.servers` in the chart's values. It gets a Deployment that writes nothing
  and holds no Kubernetes token, and a NetworkPolicy that lets only the appliance in and lets it out only to
  the addresses you list.
* **Compose**: `compose.yaml` in the example, one service, network and pair of secrets for each customer.

## When the other side does not answer

What it is owed waits, in order, and is tried again: after 5 seconds, then twice as long each time, up to 5
minutes, or after what the other side asked. The customer's other plugins, and everybody else's, are not held back.
After 3 minutes it is a warning in the bell and on **Settings → System → Availability**.

- A case that ended meanwhile is not told as new, and neither is "nobody took it" once somebody has.
- What the other side will never accept, or did not take in a day, is **Not sent**: **Activity** says why, and
  offers **Send again**.
- After fixing something there, **Try it**: once it arrives, what waits goes at once.

Each thing is told **at least once**. If the appliance stops between sending one and writing that down, it goes
again: PagerDuty and a webhook's receiver recognise it by its key; a chat shows it twice. What was sent is kept
for 30 days.

## A webhook, for the receiver

Each event is a `POST` signed as [Standard Webhooks](https://www.standardwebhooks.com) describes, so its
libraries verify one in most languages. Answer any `2xx`; anything else is tried again with the same
`webhook-id`. The signature is `v1,` and the base64 of HMAC-SHA256 over `<id>.<timestamp>.<body>`, with the
bytes after `whsec_` (base64) as the key:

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

The body is the plugin's own to say: open its **Document**, or change it.

`http://` is accepted only for an address inside your network; anywhere else needs `https://`. On Kubernetes
with `networkPolicy.egress.restrict`, the appliance goes out on port 443 alone: add another to
`networkPolicy.egress.extra`. What protects tokens, and what leaves, is in
[`security.md`](security.md#the-customers-plugins-adrs-579-583).
