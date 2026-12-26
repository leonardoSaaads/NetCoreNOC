"""What the provider says about people, applied here: accounts, roles and reach (ADRs #571, #572).

One place, because four things say it — a sign-in, a SCIM request, an admin changing the rules and
an admin moving an account — and they must all end in the same state:

* **Enabled exactly when** the provider says the person is active **and** one of their groups gives
  a role. A person whose last group goes is signed out and kept out in the same commit.
* **The role and the reach are the groups'**, so nobody edits them by hand: :func:`refuse_by_hand`
  is what every such route asks first, and the console shows where they come from instead.
* **A changed role or a lost access ends the person's sessions**, as an admin's change does.
* **One version of the visibility policy per change**, however many people it moves.

Every function runs inside the caller's write transaction, and the audit rows are written in it.
"""

from __future__ import annotations

import time
from collections.abc import Collection
from dataclasses import dataclass, field
from typing import Any

from fastapi import HTTPException, Request

from netcorenoc.api.access import scope_subject
from netcorenoc.api.core.context import AppContext
from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.sso.config import SsoConfig
from netcorenoc.crosscutting.sso.oidc import SignedIn
from netcorenoc.crosscutting.sso.provider import SsoError
from netcorenoc.crosscutting.sso.rules import Access, access_for

__all__ = ["By", "Settled", "admit", "groups_of", "refuse_by_hand", "settle"]


@dataclass(frozen=True)
class By:
    """Who a change is recorded as: a signed-in person, or `scim`, or the person signing in."""

    request: Request
    actor: str
    principal: auth.Principal | None = None


@dataclass
class Settled:
    """What a change of groups did, by username."""

    changed: list[str] = field(default_factory=list)
    lost: list[str] = field(default_factory=list)

    def public(self) -> dict[str, Any]:
        return {"changed": self.changed, "lost": self.lost}


async def groups_of(
    ctx: AppContext, people: list[dict[str, Any]]
) -> dict[int, tuple[str, ...] | None]:
    """The groups that count for each person: the ones the provider pushed them into, and the ones
    their last sign-in carried — which are never one it pushes (`admit`, `forget_claims`): a
    pushed group is current to the second, a claim as old as the sign-in. None when nobody has
    said anything yet."""
    pushes = bool(await ctx.store.sso_groups_pushed())
    pushed = await ctx.store.sso_groups_of([int(p["id"]) for p in people])
    out: dict[int, tuple[str, ...] | None] = {}
    for person in people:
        uid, claimed = int(person["id"]), person["claimed_groups"]
        unsaid = claimed is None and not pushes
        out[uid] = None if unsaid else (*pushed[uid], *(claimed or ()))
    return out


def _reach(access: Access) -> tuple[list[int] | None, list[int] | None]:
    brokers, customers = access.brokers, access.customers
    return (
        None if brokers is None else list(brokers),
        None if customers is None else list(customers),
    )


async def settle(
    ctx: AppContext, by: By, config: SsoConfig, user_ids: list[int] | None = None
) -> Settled:
    """Give these people — everyone the provider signs in, by default — what their groups give."""
    store, audit_row = ctx.store, ctx.perimeter.audit_row
    people = await store.sso_people(user_ids)
    groups, now, done = await groups_of(ctx, people), time.time(), Settled()
    reach: dict[str, tuple[list[int] | None, list[int] | None]] = {}
    for person in people:
        uid, name = int(person["id"]), str(person["username"])
        said = groups[uid]
        access = access_for(config.rules, said) if said is not None else None
        role = access.role if access is not None else str(person["role"])
        # Nobody has said which groups yet: the person stays as they are until a sign-in does.
        out = bool(person["disabled"]) if said is None else access is None
        disabled = out or not person["active"]
        if access is not None and not disabled:
            reach[f"user:{uid}"] = _reach(access)
        if (role, disabled) == (person["role"], bool(person["disabled"])):
            continue
        await store.set_user_access(uid, role, disabled, now)
        revoked = await store.revoke_user_sessions(uid)
        (done.lost if disabled and not person["disabled"] else done.changed).append(name)
        await audit_row(
            by.request,
            by.principal,
            "role.change" if role != person["role"] else "user.update",
            "ok",
            actor=by.actor,
            object_type="user",
            object_id=str(uid),
            details={
                "by": "groups",
                "role": role,
                "was": person["role"],
                "enabled": not disabled,
                "sessions_revoked": revoked,
            },
        )
    scoped = await scope_subject.set_many(store, reach, by.actor, "groups at the provider")
    if scoped is not None:
        await audit_row(
            by.request,
            by.principal,
            "scope.policy.update",
            "ok",
            actor=by.actor,
            object_type="governance_policy",
            object_id=str(scoped["after"]["policy_id"]),
            details=scoped,
        )
    return done


def _claims(signed: SignedIn, pushed: Collection[str]) -> list[str]:
    """The groups the sign-in names and is believed about: not those the provider provisions."""
    return [group for group in signed.groups or () if group not in pushed]


async def _new_person(
    ctx: AppContext, by: By, config: SsoConfig, signed: SignedIn, pushed: set[str], now: float
) -> int:
    """A first sign-in nobody announced: an account, if a group gives it something to do."""
    store = ctx.store
    if await store.username_holders(signed.username):
        # **Never tied by name to an account with a password**: whoever can choose a username at
        # the provider would choose an administrator's. An admin moves the account, knowingly.
        raise SsoError("conflict", f"{signed.username!r} is an account with a password here")
    if access_for(config.rules, _claims(signed, pushed)) is None:
        raise SsoError("no-access", _why_no_access(config, signed.groups, pushed))
    uid = await store.create_sso_user(signed.username, "sign-in", now)
    await ctx.perimeter.audit_row(
        by.request,
        None,
        "user.create",
        "ok",
        actor=by.actor,
        object_type="user",
        object_id=str(uid),
        details={"username": signed.username, "by": "first sign-in through the provider"},
    )
    return uid


def _why_no_access(
    config: SsoConfig, groups: Collection[str] | None, pushed: Collection[str] = ()
) -> str:
    if groups is None:
        return f"no group gives a role: the sign-in carries no {config.groups_claim!r} claim"
    if elsewhere := [group for group in groups if group in pushed]:
        # Provisioned groups are believed over the token: the assignment there is what is missing.
        return (
            f"no group gives a role: the sign-in names {elsewhere[0]!r}, whose members the "
            "provider provisions here, and this person is not among them"
        )
    return f"no group gives a role: the sign-in carries {len(groups)}, and none is in the rules"


async def admit(
    ctx: AppContext, by: By, config: SsoConfig, signed: SignedIn, now: float
) -> dict[str, Any]:
    """The account of the person the provider just signed in, brought up to date with it — or an
    :class:`SsoError` saying why they may not come in. What was learned about them (their groups,
    and the access those take away) is the caller's to commit even then."""
    store = ctx.store
    if signed.second_factor is None and config.second_factor == "proved":
        raise SsoError("second-factor", "the sign-in does not say a second factor was used")
    pushed = await store.sso_groups_pushed()
    claimed = _claims(signed, pushed)
    person = await store.sso_match(signed.subject, signed.username)
    uid = int(person["id"]) if person else await _new_person(ctx, by, config, signed, pushed, now)
    await store.sso_signed_in(uid, signed.subject, claimed, now)
    if person is None or person["username"] != signed.username:
        await _rename(ctx, by, uid, signed.username, now)
    if signed.name and not (person and person["display_name"]):
        await store.set_display_name(uid, signed.name, now)
    if signed.email and signed.email != (person["email"] if person else None):
        await store.set_user_email(uid, signed.email, now)
    await settle(ctx, by, config, [uid])
    person = await store.sso_person(uid)
    assert person is not None
    if not person["active"]:
        raise SsoError("disabled", "the provider switched this account off")
    if person["disabled"]:
        raise SsoError("no-access", _why_no_access(config, signed.groups, pushed))
    return person


async def _rename(ctx: AppContext, by: By, uid: int, username: str, now: float) -> None:
    """The provider's name for the person, when nobody else here has it; else the old one stays."""
    user = await ctx.store.get_user(uid)
    if user is None or user["username"] == username:
        return
    if set(await ctx.store.username_holders(username)) - {uid}:
        return
    await ctx.store.rename_user(uid, username, now)
    await ctx.perimeter.audit_row(
        by.request,
        by.principal,
        "user.update",
        "ok",
        actor=by.actor,
        object_type="user",
        object_id=str(uid),
        details={"field": "username", "was": user["username"], "now": username},
    )


async def refuse_by_hand(ctx: AppContext, user_id: int, what: str) -> None:
    """409 when this account is the provider's: ``what`` ("the role is set") happens there. The
    caller is inside `write_txn` or `store.reading()`."""
    if await ctx.store.sso_person(user_id) is None:
        return
    name = (await ctx.store.sso_config()).name or "the identity provider"
    raise HTTPException(
        status_code=409, detail=f"this account signs in with {name}: {what} there, not here"
    )
