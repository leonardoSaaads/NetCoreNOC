"""A warning as the bell says it: a few words, and the screen where it is dealt with (ADR #589).

Every warning is written once, as a sentence for the log and for the screen it belongs to. A bell is
read in passing, so it shows a headline instead: what is wrong, in a line, and a link. The sentence
travels beside it and is what the screen behind the link explains.

``RULES`` is read in order; a warning no rule names is shown by its own first clause, so a warning
written tomorrow is still short and is never lost. ``tests/api/cases/test_headlines.py`` holds each
rule to a warning the source can write.
"""

from __future__ import annotations

import re
from typing import NamedTuple

__all__ = ["RULES", "Headline", "headline"]

AVAILABILITY = "#/settings/availability"
ENVIRONMENT = "#/settings/environment"
#: A headline is one line of the bell's panel.
LONGEST = 80


class Headline(NamedTuple):
    """What the bell shows, and where pressing it leads (``None``: there is no screen for it)."""

    title: str
    href: str | None


RULES: tuple[tuple[str, str, str | None], ...] = (
    (r"^Trap allowlist is empty", "Traps are accepted from any address", "#/settings"),
    (r"^HTTP is not using TLS", "The console is not using HTTPS", ENVIRONMENT),
    (
        r"^The database is on another host",
        "The database connection is not verified",
        ENVIRONMENT,
    ),
    (r"^The secrets key and the secret key", "Both secret keys are in one folder", ENVIRONMENT),
    (r"^The data filesystem is (?P<n>\d+)%", "Data disk {n}% full", AVAILABILITY),
    (r"^The trap spool holds (?P<n>\d+)%", "Trap queue {n}% full", AVAILABILITY),
    (r"^No successful backup is recorded", "No backup yet", AVAILABILITY),
    (
        r"^The last successful backup finished (?P<when>.+?) ago",
        "Last backup {when} ago",
        AVAILABILITY,
    ),
    (r"^No restore has been rehearsed", "No restore rehearsed yet", AVAILABILITY),
    (
        r"^The last restore was rehearsed (?P<when>.+?) ago",
        "Last restore rehearsal {when} ago",
        AVAILABILITY,
    ),
    (r"^No outside monitor has checked", "The outside monitor went quiet", AVAILABILITY),
    (
        r"^The proxy of broker (?P<name>.+) dropped (?P<n>\d+) trap",
        "{name}: its proxy dropped {n} traps",
        "#/brokers",
    ),
    (r"^Broker (?P<name>.+)'s network ", "{name}: no traps arriving", "#/brokers"),
    (r"^UDP port (?P<n>\d+) could not be opened", "UDP port {n} is not listening", "#/brokers"),
    (r"^(?P<n>\d+) trap\(s\) refused", "{n} traps refused by the allowlist", "#/settings"),
    (
        r"^(?P<n>\d+) situations? nobody has touched",
        "Situations waiting for over an hour: {n}",
        "#/situations?status=open",
    ),
    (r"^Since start, ", "Some traps were classified late", "#/overview"),
    (r"^(?P<n>\d+) trap record\(s\) could not be classified", "{n} traps set aside unread", None),
    (
        r"^The stored capability policy could not be read",
        "Role permissions could not be read",
        "#/access?tab=roles",
    ),
    (
        r"^The stored visibility scope could not be read",
        "Visibility rules could not be read",
        "#/access?tab=visibility",
    ),
    (r"^Background task '(?P<name>[^']+)' crashed", "Background task “{name}” restarted", None),
    (r"^The ingest process stopped", "Trap intake was restarted", None),
    (r"^Your account has no recovery email", "Add a recovery email to your account", "#/account"),
    (r"batch\(es\) failed to persist", "The database refused some writes", AVAILABILITY),
    (r"Link scorer fell back", "Grouping runs on the built-in model", None),
)


def headline(text: str) -> Headline:
    """``text``, one warning's sentence, as a line for the bell."""
    for pattern, title, href in RULES:
        found = re.search(pattern, text)
        if found:
            return Headline(title.format(**found.groupdict()), href)
    clause = re.split(r"(?<=[^\d])[.:;](?:\s|$)", text, maxsplit=1)[0].strip()
    return Headline(clause if len(clause) <= LONGEST else f"{clause[: LONGEST - 1]}…", None)
