# NetCoreNOC documentation

New here? Start with the project [`README.md`](../README.md) and its film: one
command gets the appliance running. Then pick the page for what you are doing.

## Using it

| I want to… | Read |
|---|---|
| Install it, or install it another way | [`install.md`](install.md) |
| Sign in, send traps, work situations and NOC cases, set up AI agents, back up | [`operate.md`](operate.md) |
| Keep it up: watch it from outside, back up and restore to a moment | [`runbook.md`](runbook.md) |
| Try it, or develop, with no network equipment (Linux and Windows) | [`simulate.md`](simulate.md) |
| Change a port, the allowlist, TLS, retention, the database | [`configure.md`](configure.md) |
| Connect a customer to Telegram, Slack, Jira, ServiceNow, an API or a device of its own, or write a plugin | [`plugins.md`](plugins.md) |
| Give a customer a month's availability, circuit by circuit | [`operate.md`](operate.md) |
| Have people sign in with the company's accounts (Keycloak, Entra ID, Okta, SAML), and provision them | [`sso.md`](sso.md) |
| Know what a screen is for | [`console.md`](console.md) |
| Fix something that is not working | [`troubleshoot.md`](troubleshoot.md) |
| Know what is protected, and how | [`security.md`](security.md) |
| Upgrade from an older version | [`MIGRATION.md`](../MIGRATION.md) |

## Understanding how it works

| | |
|---|---|
| [`correlation.md`](correlation.md) | How alarms are grouped, and how to read the breakdown |
| [`architecture.md`](architecture.md) | The layers, the modules and the rules between them |

## Contributing

Read [`CONTRIBUTING.md`](../CONTRIBUTING.md) first: setup, the repository map and the rules. Each
development folder explains itself: [`tests/`](../tests/README.md), [`eval/`](../eval/README.md),
[`tools/`](../tools/README.md), [`tests/lab/`](../tests/lab/README.md). The project's own record:

| | |
|---|---|
| [`docs/adr/`](adr/README.md) | Every design decision, one file each, with its reason ([by release](adr/INDEX.md)) |
| [`changelog/`](changelog/) | Every release in full; the summary of the newest is [`CHANGELOG.md`](../CHANGELOG.md) |
| [`release.md`](release.md) | How a version is released, signed and checked; the repository's settings |
| [`findings.md`](findings.md) | Defects still open, each with its reproduction |
| [`plans/`](plans/README.md) | What is not built yet, and what the built plans left open |
| [`analysis/`](analysis/) | Pre-registered analysis plans: written before the data, hash-guarded, never edited |
| [`record.md`](record.md) | Where removed documents and files went, and how to read an old citation |

No documentation build step: plain Markdown, and every relative link is checked by
`tests/repo/test_structure.py`.
