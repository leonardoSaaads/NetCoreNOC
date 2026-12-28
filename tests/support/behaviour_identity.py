"""The behaviour-identity harness (v0.15.1, DECISIONS #211).

**What it is for.** v0.15.1 moves 56 files and rewrites every import that names one. In a release
that is entirely moves, *"the tests pass"* is a weaker claim than *"the HTTP surface is unchanged"*,
and the difference is not academic: the assertions were written against the same code that produces
the shape, so a package reorganisation is exactly the change that could alter a response without
failing one of them. v0.7.3 proved 141 store method bodies unchanged by hash and that is what made
its move reviewable. This is the equivalent for the HTTP surface, and it did not exist.

**What it records.** Every route the app registers — all of them, reads, writes and the static
console alike — driven in registration order as each of the four principals the appliance has:
anonymous, viewer, editor and admin. A role is included because *a role that renders differently is
a behaviour*, and three of the four never see most of these responses in the suite.

For each request: the status, every response header except the four in `VOLATILE_HEADERS`, and the
SHA-256 and length of the canonicalised body. A hash rather than the body because the static surface
alone is 47 files and a committed record has to stay readable; a hash is no less byte-sensitive, and
`--bodies` dumps the text when a diff needs explaining.

**Determinism is bought at the source, not by canonicalising the output.** `time.time` is frozen
for the whole run, so every timestamp the engine, the perimeter, the audit chain and the routes
write is the same on every run rather than being erased afterwards. What remains genuinely random
is `secrets.token_urlsafe` — session ids and service-token values — and those are substituted **by
their exact captured value**, never by a pattern. Every substitution the run made is written into
the record's own header, with its reason, so the list is read from the evidence rather than trusted.

**The failure mode this file has to avoid** is an over-broad canonicaliser: one regex over anything
numeric would make the diff pass by deleting the evidence it exists to preserve. Two properties
guard against it — `test_behaviour_identity.py` asserts the record reproduces byte for byte across
two runs *in separate processes* (so an incomplete list shows up as a diff), and it asserts that a
deliberately altered response produces one (so a list that erased everything would fail too).

Run it directly to rewrite the committed record:

    python tests/support/behaviour_identity.py --write
    python tests/support/behaviour_identity.py --bodies GET /api/stats
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import os
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx

from netcorenoc.crosscutting.identity import auth, totp
from netcorenoc.engine.noc import providers
from netcorenoc.store import Store
from netcorenoc.store.upkeep.availability import AvailabilityMixin

import paths

REPO_ROOT = paths.REPO_ROOT

# `util` imports `trap_replay` from `tools/`, which pytest's `pythonpath` provides for a test run.
# This module is also a command-line program (`python tests/support/behaviour_identity.py`), so it
# does the same for itself — before importing the two helpers, which is what the E402s below are.
for _extra in (paths.TOOLS, paths.EVAL):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

import authutil  # noqa: E402
import pgtemp  # noqa: E402
import util  # noqa: E402

RECORD = paths.FIXTURES / "behaviour-identity.txt"

#: The one clock. A round number in the past, chosen so that nothing in the tree treats it as
#: "recent" by accident and so that the value is recognisable in a dumped body.
EPOCH = 1_700_000_000.0

#: The seed. `fiber_cut` is the scenario the eval corpus is anchored on and the one whose shape the
#: console was designed against: two devices, a link failure, and the entity inference that follows.
#: Replayed through `receiver.parse_trap` and the real batch loop, never injected into the store.
SCENARIO = "fiber_cut.json"

#: scrypt work factor, lowered exactly as `conftest._fast_scrypt` lowers it. Set here as well so a
#: run under pytest and a run from the command line produce the same record; the parameters live
#: inside each stored hash, so this changes cost and nothing else, and no response exposes it.
SCRYPT_N = 2**14

ROLES = ("anonymous", "viewer", "editor", "admin")

#: ADR #540: what `/api/availability` reads of the PostgreSQL it runs on, pinned in
#: `_frozen_clock` — a lone primary, its settings at their defaults. The version is not a value at
#: all, so a dumped body cannot be mistaken for any one server's.
LONE_PRIMARY: dict[str, Any] = {
    "standby": False,
    "version": "<the server's>",
    "synchronous_commit": "off",
    "synchronous_standby_names": "",
    "archive_mode": "off",
    "wal_level": "replica",
    "summarize_wal": "off",
    "monitor": False,
    "replicas": [],
    "archiver": {
        "archived_count": 0,
        "failed_count": 0,
        "last_archived_at": None,
        "last_failed_at": None,
    },
    "slots": [],
}

#: The password `POST /api/password` moves the acting principal to, so a later re-authentication
#: uses the credential that now exists rather than the one the route just replaced.
NEW_PASSWORD = "a different long password"

#: Routes that end or replace the acting principal's session. After one of these the pass
#: re-authenticates (see `_reauthenticate`); they are named rather than detected, because
#: "the response set a cookie" is true of a successful login too and says nothing about whether
#: the session the pass is holding still exists.
SESSION_ENDING = frozenset(
    {("POST", "/api/login"), ("POST", "/api/logout"), ("POST", "/api/password")}
)

#: The one route this harness does not drive, named rather than skipped silently.
#:
#: `GET /api/events` is a server-sent-events stream that, to a principal holding `events.stream`,
#: stays open for the life of the connection and re-authorizes on every snapshot (F30). It has no
#: response to record: `httpx.ASGITransport` reads a response to completion, so the first version
#: of this harness hung on it for as long as it was given. **The suite has never driven it over
#: HTTP either** — `test_governance.py` and `test_declaration.py` call the endpoint function with a
#: constructed ASGI scope, for this reason. Its presence and its position in registration order
#: stay pinned by `test_architecture.ROUTE_ORDER_BASELINE`, and the record below carries a line
#: for it so that "not driven" is visible rather than absent.
NOT_DRIVEN = frozenset({("GET", "/api/events")})

#: **What this record does not see, declared rather than left to be discovered** (v0.17.0,
#: DECISIONS #325). v0.17.0 leans on this instrument harder than any release before it — it is the
#: thing that makes a restructure reviewable — so its blind spots are written where the next release
#: reads the instrument, and the one that is mechanically checkable is checked.
#:
#: **1. Query parameters — none are driven.** `_request` builds every URL from the route's path
#: template and sends no query string at all, so each of these routes is recorded at its *defaults*
#: only. Measured at v0.21.0: **twenty-two parameters across six routes** (eleven across four
#: at v0.20.0), and `q` is the server-side
#: situation search added in v0.16.1. A regression in search, in `status` filtering, or in the
#: timeline's `since`/`until`/`ne_id` window leaves this record byte-identical. That is the largest
#: gap in it, and until v0.17.0 it was not written down anywhere — unlike `NOT_DRIVEN`, which at
#: least writes a line into the record for the route it skips.
#:
#: `test_behaviour_identity.py` **derives** the live set from `route.dependant.query_params` and
#: compares it with this table, so a parameter added to a route goes red until someone either drives
#: it or declares it here. A table nobody checks would be the hand-written list this project has
#: shipped six times (F92, F98, F112, F113, F114).
#:
#: **2. One scenario seeds it.** `fiber_cut.json` and nothing else, so a behaviour that only appears
#: under a storm, a flap or a quarantined v1 trap is invisible except as that seed happens to
#: produce it.
#:
#: **3. `time.monotonic` stays real.** Only `time.time` is frozen (see `_frozen_clock`), so anything
#: keyed on the monotonic clock — the rate limiter's window, the engine's drain deadline — is not
#: pinned by this record and cannot be.
#:
#: **4. It records responses, not decisions.** Correlation, scoring and capture appear only insofar
#: as a response reflects them. `make eval` is the instrument for those, and it has its own blind
#: spot: measured in v0.17.0's Phase 0, halving the class-affinity term changed no aggregate metric,
#: because no link on this corpus crossed the threshold differently.
#:
#: **5. The console's bytes, not its behaviour.** Every static module is served and hashed here, so
#: an edit to one moves the record — but what the JavaScript *does* is `make dom`'s question.
#:
#: **6. Route docstrings are IN, which surprises people.** FastAPI publishes them as OpenAPI
#: descriptions, so `/openapi.json` carries them and editing a handler's prose moves this record.
#: Measured: renaming `store/situations/idle.py` left the record byte-identical; rewriting one route
#: docstring that mentioned the module moved it by four lines.
UNDRIVEN_QUERY_PARAMS: dict[tuple[str, str], tuple[str, ...]] = {
    # ADR #514: recorded with no broker (the top bar's every-broker view); one broker's autonomy is
    # driven by `tests/model/test_decider.py`.
    ("GET", "/api/autonomy"): ("broker_id",),
    ("GET", "/api/autonomy/decisions"): ("broker_id",),
    # ADR #516: recorded at its default period (24 hours).
    ("GET", "/api/quarantine/summary"): ("hours",),
    # v0.29.0 (ADR #441): `brief` is the Overview's form of the Judge's body. Recorded here at its
    # default (the full body); the brief shape is driven by `tests/ui/test_ui_judge.py`.
    ("GET", "/api/judge"): ("brief", "broker_id"),
    # v0.22.0 adds `ne_id` (the element panel's situations), driven by
    # `tests/api/network/test_elements.py` rather than here.
    ("GET", "/api/situations"): (
        "broker_id",
        "limit",
        "ne_id",
        "q",
        "status",
    ),
    # ADR #489: recorded at its default (`new`); `open` is driven by
    # `tests/api/situations/test_related.py`.
    ("GET", "/api/situations/{sid}/related"): ("status",),
    # v0.20.0 adds `buckets` and `range_s`, which switch this route from marks to per-bucket
    # counts (F144). Undriven like the other four: this record builds every URL from the
    # path template and sends no query string, so the route is recorded at its defaults —
    # which is the marks shape, unchanged. The bucketed shape is driven by
    # `tests/support/uifixtures.py` and asserted by the DOM invariants instead.
    ("GET", "/api/timeline"): (
        "broker_id",
        "buckets",
        "limit",
        "ne_id",
        "range_s",
        "since",
        "until",
    ),
    ("GET", "/api/quarantine"): ("limit",),
    # ADR #486: the audit log's filters, recorded at their defaults like the timeline's.
    # ADR #611: a customer's own rows, recorded at their defaults; its filters and what a shorter
    # time would erase are driven by `tests/lifecycle/test_customer_records.py`.
    ("GET", "/api/noc/customers/{customer_id}/audit"): (
        "before",
        "limit",
        "outcome",
        "q",
        "since",
        "until",
    ),
    ("GET", "/api/noc/customers/{customer_id}/records"): ("cases_days", "files_days"),
    ("GET", "/api/audit"): (
        "actor",
        "before",
        "limit",
        "outcome",
        "q",
        "section",
        "since",
        "until",
    ),
    # v0.21.0. The window list's filters, undriven for the reason every entry above is: this
    # record builds each URL from the path template alone, so the route is recorded at its
    # defaults — an empty estate's first page. **`offset` and `limit` are the two worth naming**:
    # a paging regression leaves this record byte-identical, and the list is the screen D7 is
    # about. They are driven instead by `tests/api/network/test_maintenance_api.py`, over a real
    # estate with more windows than one page holds, which is the shape this harness cannot build.
    ("GET", "/api/maintenance-windows"): (
        "broker_id",
        "limit",
        "mine",
        "ne_id",
        "offset",
        "organization_id",
        "since",
        "status",
        "until",
    ),
    # `q` is the city search and `at` is the instant the offsets are computed for — the second is
    # the one that matters, because a window across a DST transition has two offsets and `at` is
    # how the console asks for the right one. Recorded at its default (now, frozen by this
    # harness), and driven against a real transition by `tests/api/network/test_timezones.py`.
    ("GET", "/api/timezones"): ("at", "limit", "q"),
    # v0.22.0. Every one of these is a window, a page or a filter, recorded here at its default
    # for the reason every entry above is. They are driven instead where the shape can be built:
    # `range_s`/`buckets` reach SQL in `tests/api/network/test_host_series.py` and
    # `tests/api/network/test_activity.py`; the catalogue's `q`/`under`/`node`/`source` and paging
    # in `tests/api/network/test_catalogue.py`; the import's `dry_run` in
    # `tests/api/network/test_catalogue_import.py`.
    ("GET", "/api/resources"): ("buckets", "range_s"),
    ("GET", "/api/activity/severity"): ("broker_id", "buckets", "range_s"),
    ("GET", "/api/activity/lanes"): (
        "broker_id",
        "buckets",
        "ne_id",
        "oid",
        "organization_id",
        "range_s",
        "sid",
        "top",
    ),
    ("GET", "/api/activity/groups"): (
        "broker_id",
        "class_id",
        "kind",
        "limit",
        "ne_id",
        "offset",
        "oid",
        "organization_id",
        "range_s",
        "sid",
    ),
    # v0.23.0, for the same reason: windows, a band list and the narrow filters, recorded at their
    # defaults. The sweep, the ranking by band, the filters' arc boundaries and their scope are
    # driven in `tests/api/network/test_active.py`.
    ("GET", "/api/activity/active"): (
        "broker_id",
        "buckets",
        "ne_id",
        "oid",
        "organization_id",
        "range_s",
    ),
    ("GET", "/api/activity/top"): (
        "bands",
        "broker_id",
        "buckets",
        "limit",
        "organization_id",
        "range_s",
    ),
    ("GET", "/api/catalogue"): ("limit", "offset", "q", "under"),
    ("GET", "/api/catalogue/rules"): ("limit", "offset", "source"),
    ("GET", "/api/catalogue/tree"): ("node",),
    ("POST", "/api/catalogue/import"): ("dry_run",),
    # ADRs #459-#461: the queue's views, the KPI window and the feed's paging, recorded at their
    # defaults; every view, `mine`, the windows and `before` are driven in
    # `tests/api/cases/test_noc_cases.py` and `tests/api/core/test_declaration.py`.
    # ADR #470: the severity and tier filters, driven in `tests/api/noc/test_noc_overview.py`.
    ("GET", "/api/noc/cases"): ("limit", "mine", "priority", "tier", "view"),
    # ADR #481: one customer's credentials, or those of none.
    ("GET", "/api/noc/secrets"): ("customer_id", "unassigned"),
    ("GET", "/api/noc/cases/kpis"): ("days",),
    ("GET", "/api/noc/cases/{sid}/feed"): ("before", "limit"),
    # ADR #602: a file's part, and its name and post; `tests/api/cases/test_noc_case_files.py`.
    ("GET", "/api/noc/cases/{sid}/files/{file_id}/text"): ("find", "first", "lines"),
    ("POST", "/api/noc/cases/{sid}/files"): ("name", "post"),
    # ADR #500: an email's draft — a reply's, a reply all's, the customer update's — recorded at
    # its defaults (the record's cases have no customer); driven in
    # `tests/api/customers/test_noc_customer_mail.py`.
    ("GET", "/api/noc/cases/{sid}/email/draft"): ("all_", "reply_to", "update"),
    # ADR #465: an agent's activity window, recorded at its default; driven in
    # `tests/api/agents/test_noc_agents.py`.
    ("GET", "/api/noc/agents/{agent_id}"): ("days",),
    # ADR #473: the circuits' search and paging, a document's text page, and an upload's name and
    # labels — recorded at their defaults (the record holds no customer); driven over real books in
    # `tests/api/customers/test_noc_customers.py` and `tests/api/core/test_declaration.py`.
    ("GET", "/api/noc/circuits"): ("limit", "q"),
    # ADR #614 adds `state`, and a port's `hours`: `tests/api/network/test_circuit_ports.py`.
    ("GET", "/api/noc/customers/{customer_id}/circuits"): (
        "limit",
        "offset",
        "q",
        "state",
        "status",
    ),
    ("GET", "/api/noc/customers/{customer_id}/circuits/{circuit_id}/ports/{port_id}"): ("hours",),
    # ADR #587: a customer's month and whether to name every circuit, driven in
    # `tests/api/customers/test_sla.py`.
    ("GET", "/api/noc/customers/{customer_id}/sla"): ("every", "month"),
    ("GET", "/api/noc/customers/{customer_id}/docs/{doc_id}"): ("limit", "offset"),
    ("POST", "/api/noc/customers/{customer_id}/docs"): ("category", "name", "title"),
    # ADR #492: a customer's routines and those that apply to a case, recorded unfiltered; both
    # filters, and the tier ceiling beneath them, are driven in
    # `tests/api/cases/test_noc_routines.py`.
    ("GET", "/api/noc/playbooks"): ("customer_id", "situation_id"),
    # ADR #496: `broker_id` narrows each of these to one broker's network. Recorded unfiltered —
    # the record holds the Default broker alone, so the narrowed answer is the same bytes; the
    # filter is driven over two brokers sharing addresses in
    # `tests/api/brokers/test_brokers_api.py`.
    ("GET", "/api/stats"): ("broker_id",),
    ("GET", "/api/graph"): ("broker_id",),
    ("GET", "/api/entities"): ("broker_id",),
    ("GET", "/api/inventory"): ("broker_id",),
    ("GET", "/api/events"): ("broker_id",),
    ("GET", "/api/decider"): ("broker_id",),
    ("GET", "/api/search"): ("broker_id",),
}

#: Headers dropped from the record, with the reason each one is not a behaviour of this project.
#:
#:   * `date`, `server` — the wall clock and the ASGI server's own name.
#:   * `last-modified`, `etag` — Starlette derives both from the **file's mtime on disk**, so both
#:     change when the repository is cloned, unpacked or checked out and neither says anything
#:     about what the appliance serves. What it serves is pinned exactly, by the body's SHA-256 and
#:     its length, which is the stronger of the two claims and the one this harness is for.
#:
#: Everything else is kept, `set-cookie` included: the flags on a session cookie are a security
#: behaviour, and only the opaque id inside it is substituted.
VOLATILE_HEADERS = ("date", "server", "last-modified", "etag")


class Substitution:
    """One canonicalisation, and the reason it is allowed to exist.

    A substitution is a **literal** — a value captured from this run — mapped to a placeholder.
    Never a pattern: a pattern is what erases the evidence along with the noise.
    """

    def __init__(self, literal: str, placeholder: str, reason: str) -> None:
        self.literal = literal
        self.placeholder = placeholder
        self.reason = reason


# --- driving the surface -------------------------------------------------------------------


class Recorder:
    """One principal's pass over the whole surface, against its own freshly seeded database."""

    def __init__(self, role: str, dump: tuple[str, str] | None = None) -> None:
        self.role = role
        self.dump = dump
        self.substitutions: list[Substitution] = []
        self.lines: list[str] = []
        self.dumped: str | None = None
        self.token_id: str | None = None
        self._session: str | None = None
        self._password = authutil.PW

    def _canonical(self, text: str) -> str:
        for sub in self.substitutions:
            text = text.replace(sub.literal, sub.placeholder)
        return text

    def _record(self, method: str, path: str, response: httpx.Response) -> None:
        try:
            raw = response.content.decode("utf-8")
            body = self._canonical(raw)
            payload = body.encode("utf-8")
        except UnicodeDecodeError:  # pragma: no cover - no route serves non-UTF-8 today
            payload = response.content
            raw = body = ""
        # A body a substitution changed is recorded with its canonical length: the raw
        # `content-length` would carry the length of what was substituted — the test database's
        # socket directory (ADR #540), named at random — into the record.
        resized = body != raw
        headers = sorted(
            (
                name,
                str(len(payload))
                if resized and name.lower() == "content-length"
                else self._canonical(value),
            )
            for name, value in response.headers.items()
            if name.lower() not in VOLATILE_HEADERS
        )
        digest = hashlib.sha256(payload).hexdigest()
        rendered = " ".join(f"{name}={value!r}" for name, value in headers)
        self.lines.append(
            f"{self.role:9} {method:6} {path:34} {response.status_code} "
            f"len={len(payload):<7} sha={digest} [{rendered}]"
        )
        if self.dump == (method, path):
            self.dumped = body

    async def run(self, tmp: Path) -> list[str]:
        url = pgtemp.create()  # one fresh database per principal (ADR #452)
        store = Store(url)
        await store.open()
        # ADR #540: `/api/availability` names the host the appliance writes to. Here that is the
        # test database's address — in CI a socket directory pgtemp names at random per process.
        self.substitutions.append(
            Substitution(
                store.failover_status()["server"],
                "<database-host>",
                "the test database's address (a random socket directory under pgtemp); the "
                "machine's, not a behaviour — that the host is shown is recorded",
            )
        )
        try:
            engine, queue, app = await authutil.make_env(store)
            await util.drive(engine, queue, util.fixture_events(SCENARIO, EPOCH))
            await self._drive_http(app, store)
        finally:
            await store.close()
            pgtemp.drop(url)
        return self.lines

    async def _drive_http(self, app: object, store: Store) -> None:
        client = authutil.new_client(app)
        try:
            await self._reauthenticate(client)
            targets = await _targets(store)
            for method, path in _surface(app):
                await self._request(client, method, path, targets)
        finally:
            await client.aclose()

    async def _reauthenticate(self, client: httpx.AsyncClient) -> None:
        """Restore the pass's own principal after a route that ended its session.

        `/api/logout` sits second in registration order, so without this every one of the 42 routes
        after it is driven anonymously and all four passes collapse into the same record — which is
        exactly what the first run of this harness produced, and what made it worth building.
        Re-authenticating rather than replaying the cookie is the point: the server has revoked
        that session, and a revoked cookie is not the principal.
        """
        client.cookies.clear()
        self._session = None
        if self.role == "anonymous":
            return
        response = await authutil.login(client, self.role, password=self._password)
        assert response.status_code == 200, (self.role, response.status_code, response.text)
        self._session = client.cookies["netcorenoc_session"]
        self._substitute_session(self._session)

    def _substitute_session(self, value: str) -> None:
        if any(sub.literal == value for sub in self.substitutions):
            return
        self.substitutions.append(
            Substitution(
                value,
                f"<session:{self.role}:{len(self.substitutions)}>",
                "an opaque session id from secrets.token_urlsafe; the cookie's presence, its "
                "flags and the id's length are recorded, its value cannot be",
            )
        )

    async def _request(
        self, client: httpx.AsyncClient, method: str, path: str, targets: dict[str, str]
    ) -> None:
        concrete = path
        for name, value in {**targets, "tid": self.token_id}.items():
            if value is not None:
                concrete = concrete.replace("{" + name + "}", value)
        if "{" in concrete:
            # **v0.16.1 (F91): named, never skipped.** This branch used to `return`, so a route the
            # seed cannot address left NO LINE AT ALL — and an absent line is indistinguishable
            # from a route that does not exist. `DELETE /api/tokens/{tid}` was absent from three of
            # the four records, so an authorization change on it for a viewer, an editor or an
            # anonymous caller would not have moved this file, which is the one thing it is for.
            # The harness already had the mechanism — `NOT_DRIVEN` writes a `not-driven` line —
            # and this branch bypassed it. The unfilled parameter is named in the record rather
            # than in this comment, so a reader of the record can see WHY the route was not driven
            # and a later seed that can fill it produces a visible diff.
            unfilled = ",".join(part.split("}")[0] for part in concrete.split("{")[1:])
            self.lines.append(
                f"{self.role:9} {method:6} {path:34} not-driven (unfilled: {unfilled})"
            )
            return
        body = dynamic_body(path, targets) or REQUEST_BODIES.get((method, path))
        if path == "/api/users/{uid}/delete" and self.role in authutil.ROLE_USER:
            # Round 4: deleting a person takes a step-up — this principal's own username, its
            # password as the walk has left it, and the code its authenticator shows at the frozen
            # clock. Without it the record would pin a 422 and never reach the handler.
            body = {
                "stepup": {
                    "username": authutil.ROLE_USER[self.role],
                    "password": self._password,
                    "otp": authutil.code(),
                }
            }
        if (method, path) in NOT_DRIVEN:
            self.lines.append(f"{self.role:9} {method:6} {path:34} not-driven (see NOT_DRIVEN)")
            return
        if method == "GET":
            response = await client.get(concrete)
        elif method == "DELETE":
            response = await client.delete(concrete)
        else:
            response = await client.post(concrete, json=body if body is not None else {})
        # Register what this response minted BEFORE recording it, so the record never carries a
        # random value — and restore the principal afterwards. `/api/login` and `/api/logout` are
        # ordinary routes on this walk, and without the restore every route registered after them
        # would be driven as whoever that login named, which would collapse the four passes into
        # one. The walk keeps registration order because FastAPI matches in it.
        self._capture_secrets(method, path, response)
        self._record(method, path, response)
        if (method, path) in SESSION_ENDING:
            if (method, path) == ("POST", "/api/password") and response.status_code == 200:
                self._password = NEW_PASSWORD
            await self._reauthenticate(client)

    def _capture_secrets(self, method: str, path: str, response: httpx.Response) -> None:
        for value in response.headers.get_list("set-cookie"):
            # Sign-out clears the cookie as `netcorenoc_session=""`: no id, and taking `""` for one
            # would replace every empty string in the bodies after it — a pattern, not a literal.
            if value.startswith("netcorenoc_session=") and (
                minted := value.split("=", 1)[1].split(";", 1)[0].strip('"')
            ):
                self._substitute_session(minted)
        # ADR #482: the sign-in's challenge is 256 random bits, by design; its presence and the
        # rest of the answer are recorded, its value cannot be.
        if (method, path) == ("POST", "/api/login") and response.status_code == 200:
            challenge = response.json().get("challenge")
            if (
                isinstance(challenge, str)
                and challenge
                and not any(sub.literal == challenge for sub in self.substitutions)
            ):
                self.substitutions.append(
                    Substitution(
                        challenge,
                        f"<challenge:{self.role}>",
                        "a sign-in challenge from secrets.token_urlsafe; random by design",
                    )
                )
        # A minted service token is the only other value `secrets` produces that reaches a body.
        if (method, path) == ("POST", "/api/tokens") and response.status_code == 200:
            payload = response.json()
            minted = payload.get("token")
            if isinstance(minted, str) and minted:
                self.substitutions.append(
                    Substitution(
                        minted,
                        f"<token:{self.role}>",
                        "a freshly minted service-token value; the route returns it exactly once "
                        "and it is random by design",
                    )
                )
            # …and the id it was given, so `DELETE /api/tokens/{tid}` names a real token.
            if isinstance(payload.get("id"), int):
                self.token_id = str(payload["id"])


async def _targets(store: Store) -> dict[str, str]:
    """The path parameters, resolved from the seeded database rather than invented.

    A literal id would make most of these routes 404 and the record would then pin the perimeter
    rather than the handler. Each is the lowest id of its kind, so the choice is deterministic.
    """
    async with store.lock:
        situations = await store.list_situations(None, 50)
        nes = await store.list_ne()
        users = await store.list_users()
        members = (
            await store.situation_member_ids(min(int(s["id"]) for s in situations))
            if situations
            else []
        )
    out: dict[str, str] = {}
    if situations:
        out["sid"] = str(min(int(s["id"]) for s in situations))
        # v0.16.0. The second situation, for a `move` and a `merge` — both name **two** of them,
        # which is why they are two routes rather than one (DECISIONS #255). The highest id rather
        # than "the other one", so the value is defined however many the seed forms.
        out["sid2"] = str(max(int(s["id"]) for s in situations))
    if members:
        # `POST /api/alarms/{aid}/clear` names an alarm, not a situation. Resolved from the seed
        # like every other target here: a literal would make the route 404 and the record would
        # then pin the perimeter rather than the handler.
        out["aid"] = str(min(members))
    if nes:
        out["ne_id"] = str(min(int(n["id"]) for n in nes))
        # v0.16.3: `DELETE /api/labels/{kind}/{target_id}` — the revert. Both parameters are
        # filled, because a route the record cannot address is a route the record does not cover,
        # and saying so in a `not-driven` line (F91) is the fallback rather than the goal. `ne` is
        # the scoped kind, so it is the one whose posture is worth recording.
        out["kind"] = "ne"
        out["target_id"] = out["ne_id"]
    # The viewer account, never the acting principal except on the viewer pass — where every route
    # that names it refuses before the handler. Picking the highest id instead would have the admin
    # pass delete the admin it is authenticated as, midway through its own walk.
    viewer = next((u for u in users if u["username"] == authutil.ROLE_USER["viewer"]), None)
    if viewer is not None:
        out["uid"] = str(int(viewer["id"]))
    return out


def _surface(app: object) -> list[tuple[str, str]]:
    """Every (method, path) the app registers, in registration order.

    Registration order is behaviour — FastAPI matches in it — so the record walks the surface in
    the order the app declares rather than in a sorted order that would hide a reordering.
    """
    out: list[tuple[str, str]] = []
    for route in app.routes:  # type: ignore[attr-defined]
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None)
        if not path or not methods:
            continue
        for method in sorted(methods):
            if method in ("HEAD", "OPTIONS"):
                continue
            out.append((method, path))
    return out


#: Request bodies for the write routes, declared rather than generated. A route absent from this
#: table is still driven — with `{}` — and what the record then pins is the validation refusal,
#: which is a behaviour too and moves if a response model moves.
_SCORER_PARAMS = {
    "w_t": 0.5,
    "w_a": 0.3,
    "w_e": 0.2,
    "tau_s": 60.0,
    "threshold": 0.5,
    "note": "behaviour-identity harness",
}

REQUEST_BODIES: dict[tuple[str, str], dict[str, Any]] = {
    ("POST", "/api/login"): {"username": authutil.ROLE_USER["viewer"], "password": authutil.PW},
    ("POST", "/api/password"): {"old_password": authutil.PW, "new_password": NEW_PASSWORD},
    ("POST", "/api/users"): {
        "username": "harness",
        "password": "another long password",
        "role": "viewer",
    },
    ("POST", "/api/users/{uid}/role"): {"role": "editor"},
    ("POST", "/api/tokens"): {"name": "svc", "role": "viewer"},
    ("POST", "/api/config"): {"allowlist": "10.0.0.0/8", "retention_days": 30.0},
    ("POST", "/api/dataset/retention"): {
        "sink_days": 30.0,
        "sink_rows": 100_000,
        "training_days": 90.0,
        "audit_days": 365.0,
        "preview": True,
    },
    ("POST", "/api/situations/{sid}/feedback"): {"verdict": "confirm"},
    ("POST", "/api/situations/{sid}/close"): {"verdict": "confirm"},
    # v0.16.3: `kind="ne"`, and the id is filled from the seed by `dynamic_body` below
    # rather than pinned at 1 — a literal made this route 404 the moment the two id
    # sequences stopped agreeing, and the record would then pin the perimeter rather
    # than the handler (DECISIONS #281).
    ("POST", "/api/labels"): {"kind": "ne", "id": 1, "label": "harness"},
    ("POST", "/api/scorer/preview"): dict(_SCORER_PARAMS),
    ("POST", "/api/scorer"): dict(_SCORER_PARAMS),
    ("POST", "/api/scorer/rollback"): {"config_id": 1},
    ("POST", "/api/promotion"): {"model_version_id": 1, "note": "harness"},
    ("POST", "/api/rbac"): {"clear": True, "note": "harness"},
    ("POST", "/api/scope"): {"clear": True, "note": "harness"},
    ("POST", "/api/audit/prune"): {"before": EPOCH - 86400},
}


#: v0.16.0. Bodies that name ids the seed produced, so the three restructuring gestures reach their
#: **handler** rather than stopping at a 422 from the request model. A static dict cannot hold them
#: — the ids are resolved from the seeded database, exactly as the path targets are — so the two
#: sources are composed at request time and this one wins where both have a key.
def dynamic_body(path: str, targets: dict[str, str]) -> dict[str, Any] | None:
    """The body for a route whose payload names a seeded id, or `None`."""
    sid2, aid = targets.get("sid2"), targets.get("aid")
    if path == "/api/situations/{sid}/move" and sid2 and aid:
        return {"alarm_id": int(aid), "to_situation_id": int(sid2), "confidence": 0.8}
    if path == "/api/situations/{sid}/merge" and sid2:
        return {"from_situation_id": int(sid2), "confidence": 0.8}
    if path == "/api/situations/{sid}/split" and aid:
        return {"alarm_ids": [int(aid)], "confidence": 0.8}
    if path == "/api/situations/{sid}/name":
        return {"name": "harness"}
    # v0.16.3: the declaration, against the NE the seed actually holds. Without this the record
    # pinned a 422 for the release's own central route, which is the perimeter and not the
    # handler — F91's lesson applied to a body rather than to a path parameter.
    if path == "/api/labels" and targets.get("ne_id"):
        return {"kind": "ne", "id": int(targets["ne_id"]), "label": "harness"}
    return None


# --- the frozen clock ----------------------------------------------------------------------


@contextmanager
def _frozen_clock() -> Iterator[None]:
    """`time.time` only. `time.monotonic` stays real, because the engine's drain deadline and the
    rate limiter loop on it and a frozen monotonic would hang or short-circuit them.

    Every call site in `src/` reaches the clock as `time.time()` after `import time`, so patching
    the attribute on the module reaches all of them — verified by `ast`, not assumed.
    """
    from netcorenoc.engine.model import league_judge

    real_time, real_n = time.time, auth.SCRYPT_N
    real_latency = league_judge.measure_latency
    real_guard = totp.REPLAY_GUARD
    time.time = lambda: EPOCH
    auth.SCRYPT_N = SCRYPT_N
    # ADR #482: every sign-in takes an authenticator code, and the record signs each role in more
    # than once inside one frozen 30-second step. The suite lets a code be reused for the same
    # reason (`conftest._frozen_authenticator`); the codes are still checked against the secret.
    totp.REPLAY_GUARD = False
    # ADR #487: "Detect" dials the usual addresses of a local Ollama; what answers depends on the
    # machine the record is made on, so the record is made with none to try.
    real_candidates = providers.ollama_candidates
    providers.ollama_candidates = list
    # v0.27.0: each league member's scoring time is MEASURED at engine start (ADR #423) and shows
    # in `/api/decider` and `/api/judge`. A measurement is a clock reading, so it is pinned with the
    # clock: every member reads one fixed figure, inside the budget, and the record still serves the
    # league this build packages.
    league_judge.measure_latency = lambda member, vectors: 1.0
    # ADR #540: `/api/availability` shows the PostgreSQL the record is made on — its version, its
    # settings, its replication: 16 on one machine, 18 on CI's. The query still runs and every key
    # it answers is kept; the values are one fixed answer, a lone primary. The answers of a real
    # server are driven in `tests/api/settings/test_availability_api.py`.
    real_role = AvailabilityMixin.database_role

    async def lone_primary(self: AvailabilityMixin) -> dict[str, Any]:
        return {**await real_role(self), **LONE_PRIMARY}

    AvailabilityMixin.database_role = lone_primary  # type: ignore[method-assign]
    try:
        yield
    finally:
        time.time = real_time
        auth.SCRYPT_N = real_n
        totp.REPLAY_GUARD = real_guard
        providers.ollama_candidates = real_candidates
        league_judge.measure_latency = real_latency
        AvailabilityMixin.database_role = real_role  # type: ignore[method-assign]


# --- the record ----------------------------------------------------------------------------


_KEY_FILES = (
    ("NETCORENOC_SECRET_KEY_FILE", "secret.key", b"netcorenoc test secret key 32 b!"),
    ("NETCORENOC_SECRETS_KEY_FILE", "secrets.key", b"netcorenoc test secrets key 32b!"),
)


@contextmanager
def _no_host_readings() -> Iterator[None]:
    """`/api/config`'s `limits` read as `{}`: cgroup values belong to the host and the moment (a CI
    runner reports its CPU seconds), not to the HTTP surface this record pins (#541). And the
    instance name reads as `netcorenoc`: it is the host's name (`/api/availability`, ADR #542)."""
    from netcorenoc.api.access import admin
    from netcorenoc.engine.operate import takeover

    real = vars(admin)["read_limits"], takeover.INSTANCE
    setattr(admin, "read_limits", dict)  # noqa: B010 - the name is imported, not exported
    takeover.INSTANCE = "netcorenoc"
    try:
        yield
    finally:
        setattr(admin, "read_limits", real[0])  # noqa: B010
        takeover.INSTANCE = real[1]


@contextmanager
def _suite_key_files(tmp: Path) -> Iterator[None]:
    """The two key-file variables the suite's autouse fixture sets, set for the build and put back
    after. `/api/config` reports each variable as set or not (#541), and the record is built both
    where that fixture has not run (a script; a session-scoped fixture) and where it has."""
    saved = {variable: os.environ.get(variable) for variable, _, _ in _KEY_FILES}
    for variable, name, key in _KEY_FILES:
        path = tmp / name
        path.write_text(base64.b64encode(key).decode("ascii") + "\n")
        path.chmod(0o600)
        os.environ[variable] = str(path)
    try:
        yield
    finally:
        for variable, value in saved.items():
            if value is None:
                os.environ.pop(variable, None)
            else:
                os.environ[variable] = value


def build(tmp: Path, dump: tuple[str, str] | None = None) -> tuple[str, str | None]:
    """The whole record, as text. Returns (record, dumped body if one was asked for)."""
    from netcorenoc.crosscutting.sealing import secretbox, vault

    try:
        vault.current()
    except vault.VaultError:  # run as a script: the suite's fixed key, so the record is the same
        vault.configure(vault.Vault.from_key(b"netcorenoc test secret key 32 b!"))
    try:
        secretbox.current()
    except vault.VaultError:  # and the suite's fixed secrets key (ADR #455)
        secretbox.configure(secretbox.SecretBox.from_key(b"netcorenoc test secrets key 32b!"))

    async def go() -> tuple[list[str], list[Substitution], str | None]:
        lines: list[str] = []
        subs: list[Substitution] = []
        dumped: str | None = None
        for role in ROLES:
            recorder = Recorder(role, dump)
            lines.extend(await recorder.run(tmp))
            subs.extend(recorder.substitutions)
            dumped = dumped or recorder.dumped
        return lines, subs, dumped

    with _frozen_clock(), _suite_key_files(tmp), _no_host_readings():
        lines, subs, dumped = asyncio.run(go())

    header = [
        "# The behaviour-identity record (DECISIONS #211). Regenerate with",
        "#     python tests/support/behaviour_identity.py --write",
        f"# scenario={SCENARIO} epoch={EPOCH} roles={','.join(ROLES)}",
        f"# dropped headers: {', '.join(VOLATILE_HEADERS)}",
        "# host readings: /api/config limits read as {} (cgroup values vary by host and moment),",
        "#     the instance name as netcorenoc (it is the host name)",
        "# substitutions, every one a literal captured from the run:",
    ]
    header += [f"#   {sub.placeholder} — {sub.reason}" for sub in subs]
    header.append("#")
    return "\n".join([*header, *lines]) + "\n", dumped


def main(argv: list[str]) -> int:
    import tempfile

    dump: tuple[str, str] | None = None
    if "--bodies" in argv:
        at = argv.index("--bodies")
        dump = (argv[at + 1], argv[at + 2])
    with tempfile.TemporaryDirectory() as tmp:
        record, dumped = build(Path(tmp), dump)
    if dumped is not None:
        sys.stdout.write(dumped + "\n")
        return 0
    if "--write" in argv:
        RECORD.write_text(record, encoding="utf-8")
        sys.stdout.write(f"wrote {RECORD.relative_to(REPO_ROOT)}\n")
    else:
        sys.stdout.write(record)
    sys.stderr.write(f"sha256 {hashlib.sha256(record.encode()).hexdigest()}\n")
    return 0


if __name__ == "__main__":  # pragma: no cover - the command-line half
    raise SystemExit(main(sys.argv[1:]))
