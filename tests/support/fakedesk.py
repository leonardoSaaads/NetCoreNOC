"""A customer's ticket desks, simulated: Jira Cloud, ServiceNow and a TMF621 system (ADR #584).

Each keeps its tickets as its own people see them and answers as the real one does where the
difference matters: Jira takes a field only when the project has it, and moves an issue by the
steps its workflow has now; ServiceNow answers *every* incident to a query it does not understand
and wants a token that expires; a TMF621 system wants what its standard calls mandatory, and a Merge
Patch puts a list in the place of the one there was. `fakechat.py` is the server in front.
"""

from __future__ import annotations

import base64
import itertools
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, urlsplit

JIRA, NOW = "acme.atlassian.net", "acme.service-now.com"
TMF, LOGIN = "tickets.acme.example", "login.acme.example"
TMF_API = f"https://{TMF}/tmf-api/troubleTicket/v5"
JIRA_TOKEN = "jira-token-0123456789"
CLIENT, CLIENT_SECRET = "noc-client", "client-secret-0123456789"

Reply = tuple[int, Any, dict[str, str]]
_JIRA_STATUS = {"To Do": "new", "In Progress": "indeterminate", "Done": "done"}
_NOW_STATE = {"1": "New", "2": "In Progress", "6": "Resolved", "7": "Closed", "8": "Canceled"}


def _basic(user: str, password: str) -> str:
    return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()


class Desks:
    def __init__(self) -> None:
        #: Every ticket by its name for people: NOC-1, INC0000002, or a TMF621 system's ID.
        self.issues: dict[str, dict[str, Any]] = {}
        self.incidents: dict[str, dict[str, Any]] = {}
        self.troubles: dict[str, dict[str, Any]] = {}
        #: The tokens given and not expired yet, and how many were ever asked for.
        self.tokens: set[str] = set()
        self.signed_in = 0
        #: How this customer's own systems are set up.
        self.labels = True  # the Jira project has them
        self.appends = False  # the TMF621 system adds a note merged into it to those there were
        self._ids = itertools.count(1)
        self._ticks = itertools.count()

    def _at(self) -> str:
        """Now, and never the same twice."""
        now = datetime.now(UTC).timestamp() + next(self._ticks) / 1000
        return datetime.fromtimestamp(now, UTC).isoformat(timespec="milliseconds")

    # -- what their people do ------------------------------------------------------------------

    def says(self, name: str, text: str, who: str = "Rita", **more: Any) -> None:
        """Somebody there writes on a ticket."""
        at, made = self._at(), str(next(self._ids))
        if issue := self.issues.get(name):
            note = {"id": made, "body": text, "author": {"displayName": who}, "created": at}
            issue["comments"].append({**note, "jsdPublic": True, **more})
            issue["updated"] = at
        elif incident := self.incidents.get(name):
            stamp = at[:19].replace("T", " ")
            note = {"sys_id": made, "value": text, "sys_created_by": who, "sys_created_on": stamp}
            note |= {"element": "comments", "element_id": incident["sys_id"], **more}
            incident["journal"].append(note)
            incident["mods"] += 1
        else:
            self.troubles[name]["note"].append(
                {"id": made, "text": text, "author": who, "date": at, "@type": "Note"}
            )

    def moves(self, name: str, status: str) -> None:
        """Somebody there changes a ticket's status."""
        if issue := self.issues.get(name):
            issue |= {"status": status, "updated": self._at()}
        elif incident := self.incidents.get(name):
            incident["state"] = status
            incident["mods"] += 1
        else:
            self.troubles[name]["status"] = status

    def said(self, name: str) -> list[str]:
        """What is written on a ticket, in order."""
        if issue := self.issues.get(name):
            return [c["body"] for c in issue["comments"]]
        if incident := self.incidents.get(name):
            return [n["value"] for n in incident["journal"]]
        return [n["text"] for n in self.troubles[name]["note"]]

    def issue(self, summary: str = "Opened by hand") -> str:
        """An issue nobody asked NetCoreNOC for."""
        made = next(self._ids)
        key = f"NOC-{made}"
        self.issues[key] = {
            "id": str(10_000 + made),
            "key": key,
            "summary": summary,
            "description": "",
            "labels": [],
            "status": "To Do",
            "updated": self._at(),
            "comments": [],
        }
        return key

    # -- what they answer ----------------------------------------------------------------------

    def answer(
        self, method: str, host: str, path: str, headers: dict[str, str], body: Any
    ) -> Reply | None:
        """The answer of the desk at ``host``; None when none is there."""
        parts = urlsplit(path)
        query = {k: v[0] for k, v in parse_qs(parts.query).items()}
        who, rest = headers.get("Authorization", ""), parts.path.strip("/")
        if host == LOGIN or rest == "oauth_token.do":
            return self._sign_in(body)
        if host.endswith(".atlassian.net"):
            return self._jira(method, rest, query, who, body)
        if host.endswith(".service-now.com"):
            return self._servicenow(method, rest, query, who, body)
        if host == TMF:
            return self._tmf621(method, rest, query, headers, who, body)
        return None

    def _sign_in(self, body: dict[str, Any]) -> Reply:
        if (body.get("client_id"), body.get("client_secret")) != (CLIENT, CLIENT_SECRET):
            return 401, {"error": "invalid_client", "error_description": "Unknown client"}, {}
        self.signed_in += 1
        token = f"token-{self.signed_in:020d}"
        self.tokens.add(token)
        return 200, {"access_token": token, "expires_in": 1799, "token_type": "Bearer"}, {}

    def _known(self, who: str) -> bool:
        return who.removeprefix("Bearer ") in self.tokens or who == _basic("noc", "pass-0123456789")

    def _jira(
        self, method: str, path: str, query: dict[str, str], who: str, body: dict[str, Any]
    ) -> Reply:
        if who != _basic("noc@acme.example", JIRA_TOKEN):
            return 401, {"message": "Client must be authenticated to access this resource."}, {}
        version, _, rest = path.removeprefix("rest/api/").partition("/")
        by_id = {issue["id"]: issue for issue in self.issues.values()} | self.issues
        if rest == "myself":
            return 200, {"displayName": "Acme NOC"}, {}
        if rest == "issue":
            assert version == "2", "a description in plain text is version 2's"
            fields = body["fields"]
            if fields.get("labels") and not self.labels:
                why = "Field 'labels' cannot be set. It is not on the appropriate screen."
                return 400, {"errorMessages": [], "errors": {"labels": why}}, {}
            key = self.issue(fields["summary"])
            more = {"description": fields["description"], "labels": fields.get("labels", [])}
            self.issues[key] |= more
            return 201, {"id": self.issues[key]["id"], "key": key}, {}
        if rest == "search/jql":
            label = query["jql"].partition('"')[2].rstrip('"')
            found = [i for i in self.issues.values() if label in i["labels"]]
            return 200, {"issues": [self._shown(i) for i in found[:1]], "isLast": True}, {}
        if rest == "issue/bulkfetch":
            asked = [by_id[i] for i in body["issueIdsOrKeys"] if i in by_id]
            return 200, {"issues": [self._shown(i) for i in asked], "issueErrors": []}, {}
        name, _, what = rest.removeprefix("issue/").partition("/")
        issue = by_id.get(name)
        if issue is None:
            return 404, {"errorMessages": ["Issue does not exist"], "errors": {}}, {}
        if what == "comment" and method == "POST":
            assert version == "2", "a comment in plain text is version 2's"
            self.says(issue["key"], body["body"], "Acme NOC")
            return 201, {"id": issue["comments"][-1]["id"]}, {}
        if what == "comment":
            return 200, {"comments": issue["comments"][::-1][: int(query["maxResults"])]}, {}
        if what == "transitions" and method == "POST":
            self.moves(issue["key"], list(_JIRA_STATUS)[int(body["transition"]["id"]) // 10 - 1])
            return 204, None, {}
        if what == "transitions":
            steps = [
                {"id": f"{n}1", "name": to, "to": {"name": to, "statusCategory": {"key": kind}}}
                for n, (to, kind) in enumerate(_JIRA_STATUS.items(), 1)
            ]
            return 200, {"transitions": [s for s in steps if s["name"] != issue["status"]]}, {}
        return 200, self._shown(issue), {}

    @staticmethod
    def _shown(issue: dict[str, Any]) -> dict[str, Any]:
        kind = {"key": _JIRA_STATUS[issue["status"]]}
        fields = {"status": {"name": issue["status"], "statusCategory": kind}}
        return {
            "id": issue["id"],
            "key": issue["key"],
            "fields": {**fields, "updated": issue["updated"]},
        }

    def _servicenow(
        self, method: str, path: str, query: dict[str, str], who: str, body: dict[str, Any]
    ) -> Reply:
        if not self._known(who):
            why = {"message": "User is not authenticated", "detail": "Required to provide Auth"}
            return 401, {"error": why, "status": "failure"}, {}
        table, _, sys_id = path.removeprefix("api/now/table/").partition("/")
        asked = query.get("sysparm_query", "")
        if table == "sys_journal_field":
            its = asked.partition("element_id=")[2].partition("^")[0]
            found = [n for i in self.incidents.values() for n in i["journal"]]
            newest = [n for n in found if n["element_id"] == its][::-1]
            return 200, {"result": newest[: int(query["sysparm_limit"])]}, {}
        if method == "POST":
            made = next(self._ids)
            number = f"INC{made:07d}"
            own = {"sys_id": f"{made:032x}", "number": number, "state": "1", "mods": 0}
            self.incidents[number] = {**body, **own, "journal": []}
            return 201, {"result": self._row(self.incidents[number], query)}, {}
        if sys_id:
            one = next((i for i in self.incidents.values() if i["sys_id"] == sys_id), None)
            if one is None:
                return 404, {"error": {"message": "No Record found", "detail": "ACL"}}, {}
            if text := body.pop("comments", None):
                self.says(one["number"], text, "netcorenoc.integration")
            one |= body
            one["mods"] += 1
            return 200, {"result": self._row(one, query)}, {}
        field, _, value = asked.partition("=")
        rows = list(self.incidents.values())
        if asked.startswith("sys_idIN"):
            rows = [i for i in rows if i["sys_id"] in asked.removeprefix("sys_idIN").split(",")]
        elif field == "number":
            rows = [i for i in rows if i["number"] == value]
        # Any other field: this instance knows none of it, and answers as if it was not asked.
        rows = rows[: int(query["sysparm_limit"])]
        return 200, {"result": [self._row(i, query) for i in rows]}, {}

    @staticmethod
    def _row(incident: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
        values = {**incident, "sys_mod_count": str(incident["mods"])}
        words = {**values, "state": _NOW_STATE[incident["state"]]}
        out: dict[str, Any] = {}
        for name in query["sysparm_fields"].split(","):
            value, word = values.get(name, ""), words.get(name, "")
            both = {"value": value, "display_value": word}
            how = query.get("sysparm_display_value", "false")
            out[name] = {"all": both, "true": word}.get(how, value)
        return out

    def _tmf621(
        self,
        method: str,
        path: str,
        query: dict[str, str],
        headers: dict[str, str],
        who: str,
        body: Any,
    ) -> Reply:
        def no(status: int, why: str) -> Reply:
            return status, {"@type": "Error", "code": str(status), "reason": why}, {}

        if not self._known(who):
            return no(401, "Sign in first")
        its = path.removeprefix("tmf-api/troubleTicket/v5/troubleTicket").strip("/")
        mine = query.get("externalIdentifier.id")
        if method == "POST":
            lacking = [
                f for f in ("description", "severity", "ticketType", "@type") if f not in body
            ]
            if lacking:
                return no(400, f"mandatory: {', '.join(lacking)}")
            made = f"TT-{next(self._ids)}"
            notes = [{**n, "id": str(next(self._ids)), "date": self._at()} for n in body["note"]]
            self.troubles[made] = {**body, "id": made, "status": "acknowledged", "note": notes}
            return 201, self.troubles[made], {}
        if not its:
            every = self.troubles.values()
            found = [t for t in every if mine in (None, t["externalIdentifier"][0]["id"])]
            return 200, found[: int(query["limit"])], {}
        ticket = self.troubles.get(its)
        if ticket is None:
            return no(404, "There is no such ticket")
        if method == "PATCH" and headers["Content-Type"] == "application/json-patch+json":
            for change in body:
                assert (change["op"], change["path"]) == ("add", "/note/-")
                self.says(its, change["value"]["text"], change["value"]["author"])
        elif method == "PATCH":
            assert headers["Content-Type"] == "application/merge-patch+json"
            notes = body.pop("note", None)
            ticket |= body
            if notes is not None and not self.appends:
                ticket["note"] = []
            for note in notes or ():
                self.says(its, note["text"], note["author"])
        return 200, ticket, {}
