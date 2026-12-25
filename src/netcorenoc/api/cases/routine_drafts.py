"""A routine's draft, kept while its author checks it (ADR #539).

`noc_check_playbook` keeps what it checked and answers its `draft_id`; the next check sends only
what changes — a JSON merge patch (RFC 7396) — and `noc_create_playbook` or `noc_update_playbook`
names the draft instead of carrying the tree again. A change to a routine starts from the routine
itself (`playbook_id`): the author sends no tree at all, only the patch.

The rules, written once for the check and the two writes:

* **A draft is its author's alone** (`principal.ref`): another caller's, or one past its day, is
  the 404 of one that does not exist. A caller with no ref (none signs in without one) checks as
  before, a tree sent whole and nothing kept.
* **A draft of a routine is read under that routine's gates** — tier and customer, every time it
  is used, so a routine moved above an agent's tier is no longer patched by it.
* **An update from a draft refuses a routine that changed under it** (409): the draft names the
  version it was taken from, and a write never silently undoes somebody else's.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException

from netcorenoc.api.cases.routine_access import RoutineAccess
from netcorenoc.api.core.context import AppContext
from netcorenoc.api.models.cases import PlaybookIn, RoutineCheckIn
from netcorenoc.crosscutting.identity import auth
from netcorenoc.engine.noc import routine_draft
from netcorenoc.engine.noc.routine_draft import DraftError

NO_DRAFT = (
    "no such draft: a draft is kept a day, for the caller who wrote it — send the tree as "
    "`document` alone to start one"
)
NO_REF = "drafts are kept for a signed-in caller; send the routine whole as `document`"


@dataclass(frozen=True)
class Draft:
    """What a check checks: the tree, where it is kept, and whom and what tier it is for."""

    tree: Any
    draft_id: int | None
    playbook_id: int | None
    customer_id: int | None
    tier: int


class RoutineDrafts:
    """The drafts of the routine routes, over one app's store and the routines' gates."""

    def __init__(self, ctx: AppContext, access: RoutineAccess) -> None:
        self.ctx = ctx
        self.store = ctx.store
        self.access = access

    async def own(self, draft_id: int, principal: auth.Principal) -> dict[str, Any]:
        """The caller's draft, still fresh — or the 404 of one that does not exist."""
        if principal.ref is None:
            raise HTTPException(status_code=400, detail=NO_REF)
        async with self.store.reading():
            row = await self.store.noc_draft(
                draft_id, principal.ref, time.time() - routine_draft.TTL_S
            )
        if row is None:
            raise HTTPException(status_code=404, detail=NO_DRAFT)
        if row["playbook_id"] is not None:  # still the caller's to read
            await self.access.visible(int(row["playbook_id"]), principal)
        return row

    async def checked(self, body: RoutineCheckIn, principal: auth.Principal) -> Draft:
        """The tree a check checks, kept as the caller's draft: the body's `document`, the draft it
        names or the routine it names, with its `patch` applied. A patch that leaves no routine to
        keep — not an object, or over 64 KiB — is the caller's mistake: 400, nothing kept."""
        routine: dict[str, Any] | None = None
        playbook_id: int | None = None
        base_version: int | None = None
        base: Any = body.document
        if body.playbook_id is not None:
            if principal.ref is None:
                raise HTTPException(status_code=400, detail=NO_REF)
            routine = await self.access.visible(body.playbook_id, principal)
            playbook_id, base_version = int(routine["id"]), int(routine["version"])
            base = json.loads(routine["document"])
        elif body.draft_id is not None:
            draft = await self.own(body.draft_id, principal)
            if body.document is None:  # with a document, the draft's tree is replaced
                base = routine_draft.loads(draft["document"])
            if draft["playbook_id"] is not None:
                playbook_id = int(draft["playbook_id"])
                routine = await self.access.visible(playbook_id, principal)
        try:
            tree = base if body.patch is None else routine_draft.merge_patch(base, body.patch)
            text = routine_draft.draft_text(tree)
        except DraftError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        given = body.model_fields_set
        customer_id = (
            body.customer_id
            if "customer_id" in given or routine is None
            else routine["organization_id"]
        )
        tier = body.tier or (int(routine["tier"]) if routine is not None else 1)
        draft_id = None
        if principal.ref is not None:
            draft_id = await self._keep(
                body.draft_id, principal.ref, text, playbook_id, base_version
            )
        return Draft(tree, draft_id, playbook_id, customer_id, tier)

    async def _keep(
        self,
        draft_id: int | None,
        owner: str,
        text: str,
        playbook_id: int | None,
        base_version: int | None,
    ) -> int:
        now = time.time()
        async with self.ctx.write_txn():
            saved = await self.store.noc_draft_save(
                draft_id,
                owner,
                text,
                now,
                playbook_id=playbook_id,
                base_version=base_version,
                keep=routine_draft.MAX_DRAFTS,
                fresh_after=now - routine_draft.TTL_S,
            )
        if saved is None:  # gone between the read and the write: past its day, or pruned
            raise HTTPException(status_code=404, detail=NO_DRAFT)
        return saved

    async def tree(
        self, body: PlaybookIn, principal: auth.Principal, playbook_id: int | None = None
    ) -> tuple[Any, dict[str, Any] | None]:
        """The tree a write stores — the body's, or the draft it names — and that draft. A draft
        taken from one routine does not replace another."""
        if body.draft_id is None:
            return body.document, None
        draft = await self.own(body.draft_id, principal)
        source = draft["playbook_id"]
        if playbook_id is not None and source is not None and int(source) != playbook_id:
            raise HTTPException(
                status_code=400,
                detail=f"that draft is a change to routine {source}, not to routine {playbook_id}",
            )
        return routine_draft.loads(draft["document"]), draft

    @staticmethod
    def current_or_409(draft: dict[str, Any] | None, stored: dict[str, Any]) -> None:
        """ADR #539: an update from a draft of this routine, taken from the version it is at."""
        if draft is None or draft["playbook_id"] is None:
            return
        if int(draft["base_version"]) != int(stored["version"]):
            raise HTTPException(
                status_code=409,
                detail=f"routine {stored['id']} changed since the draft was taken from it "
                f"(version {draft['base_version']}, now {stored['version']}): check your change "
                "again with `playbook_id`, from the routine as it is now",
            )

    @staticmethod
    def audited(body: PlaybookIn) -> dict[str, int]:
        """What a write's audit row says of its draft: which one, when it came from one."""
        return {} if body.draft_id is None else {"draft": body.draft_id}

    async def done(self, draft: dict[str, Any] | None, principal: auth.Principal) -> None:
        """The draft is stored as a routine — dropped in the write's own transaction."""
        if draft is not None and principal.ref is not None:
            await self.store.noc_draft_drop(int(draft["id"]), principal.ref)
