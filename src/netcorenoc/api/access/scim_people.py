"""What a SCIM request does here: the people and the groups the provider pushes (ADR #572).

`scim.py` is the door — the token, the bodies, the answers; this is behind it. Every function runs
inside the caller's transaction and every write is audited in it, as `scim`.

Only accounts the provider signs in exist for it. One with a password is never shown, and creating
someone under its name is refused (409): whoever runs the provider's side must not be able to take
over, rename or switch off an account this appliance gave out — the super admin's above all.
"""

from __future__ import annotations

import time
from dataclasses import asdict
from typing import Any

from netcorenoc.api.access import sso_people
from netcorenoc.api.access.sso_people import By
from netcorenoc.api.core.context import AppContext
from netcorenoc.crosscutting.sso import scim
from netcorenoc.crosscutting.sso.scim import GroupData, ScimError, UserData

__all__ = [
    "ACTOR",
    "as_data",
    "create_group",
    "create_user",
    "delete_group",
    "delete_user",
    "find_group",
    "find_user",
    "list_groups",
    "list_users",
    "show_groups",
    "show_users",
    "update_group",
    "update_user",
]

ACTOR = "scim"
#: The attributes a filter may name, as each store query calls them.
USER_FILTERS = {
    "id": "user_id",
    "username": "username",
    "externalid": "external_id",
    "emails": "email",
    "emails.value": "email",
}
GROUP_FILTERS = {"id": "group_id", "displayname": "name", "externalid": "external_id"}


def _identifier(text: str) -> int:
    """An id of ours, or one nothing has: a client may ask about any text."""
    return int(text) if text.isascii() and text.isdigit() and len(text) < 10 else 0


def _query(text: str | None, known: dict[str, str]) -> dict[str, Any]:
    """The store's arguments for a filter; an attribute not in ``known`` cannot be searched by."""
    query: dict[str, Any] = dict.fromkeys(known.values())
    for name, value in scim.parse_filter(text) if text else ():
        if name not in known or not isinstance(value, str):
            raise ScimError(400, f"{name!r} cannot be filtered by here", "invalidFilter")
        query[known[name]] = _identifier(value) if name == "id" else value
    return query


async def _page(find: Any, query: dict[str, Any], start: int, count: int) -> Any:
    total, rows = await find(**query, skip=start - 1, take=max(count, 1))
    if not rows and start > 1:  # past the end: how many there are is still an answer
        total, _ = await find(**query, skip=0, take=1)
    return total, rows[:count]


# -- people --------------------------------------------------------------------------------------


async def show_users(ctx: AppContext, people: list[dict[str, Any]], base: str) -> list[Any]:
    groups = await ctx.store.sso_groups_with([int(p["id"]) for p in people])
    return [scim.user_resource(p, groups[int(p["id"])], base) for p in people]


async def list_users(
    ctx: AppContext, condition: str | None, start: int, count: int, base: str
) -> tuple[int, list[Any]]:
    query = _query(condition, USER_FILTERS)
    total, people = await _page(ctx.store.sso_page, query, start, count)
    return total, await show_users(ctx, people, base)


async def find_user(ctx: AppContext, given: str) -> dict[str, Any]:
    person = await ctx.store.sso_person(_identifier(given))
    if person is None:
        raise ScimError(404, f"no user {given[:40]!r}")
    return person


def as_data(person: dict[str, Any]) -> UserData:
    return UserData(
        username=str(person["username"]),
        external_id=person["external_id"],
        name=person["display_name"],
        email=person["email"],
        active=bool(person["active"]),
    )


async def _name_is_free(ctx: AppContext, username: str, but: int | None = None) -> None:
    holders = [uid for uid in await ctx.store.username_holders(username) if uid != but]
    if not holders:
        return
    if await ctx.store.sso_person(holders[0]) is not None:
        raise ScimError(409, f"{username!r} already exists", "uniqueness")
    raise ScimError(
        409,
        f"{username!r} is an account with a password here: an administrator moves it to single "
        "sign-on first (People & access)",
        "uniqueness",
    )


async def _audited(
    ctx: AppContext, by: By, action: str, kind: str, which: int, details: dict[str, Any]
) -> None:
    await ctx.perimeter.audit_row(
        by.request,
        None,
        action,
        "ok",
        actor=by.actor,
        object_type=kind,
        object_id=str(which),
        details=details,
    )


async def create_user(ctx: AppContext, by: By, data: UserData) -> int:
    await _name_is_free(ctx, data.username)
    now = time.time()
    uid = int(await ctx.store.create_sso_user(data.username, "scim", now))
    await _audited(
        ctx, by, "user.create", "user", uid, {"username": data.username, "by": "provisioning"}
    )
    await _write_user(ctx, by, uid, UserData(data.username), data)
    return uid


async def update_user(ctx: AppContext, by: By, person: dict[str, Any], after: UserData) -> None:
    before = as_data(person)
    uid = int(person["id"])
    if after == before:
        return
    if after.username != before.username:
        await _name_is_free(ctx, after.username, but=uid)
        await ctx.store.rename_user(uid, after.username, time.time())
    changed = [k for k, v in asdict(after).items() if v != asdict(before)[k]]
    await _audited(
        ctx,
        by,
        "user.update",
        "user",
        uid,
        {"by": "provisioning", "fields": changed, "active": after.active},
    )
    await _write_user(ctx, by, uid, before, after)


async def _write_user(ctx: AppContext, by: By, uid: int, before: UserData, after: UserData) -> None:
    store, now = ctx.store, time.time()
    if after.name != before.name:
        await store.set_display_name(uid, after.name, now)
    if after.email != before.email:
        await store.set_user_email(uid, after.email, now)
    await store.set_sso_attributes(uid, active=after.active, external_id=after.external_id, now=now)
    await sso_people.settle(ctx, by, await store.sso_config(), [uid])


async def delete_user(ctx: AppContext, by: By, person: dict[str, Any]) -> None:
    uid = int(person["id"])
    await ctx.store.revoke_user_sessions(uid)
    await ctx.store.delete_user(uid)
    await _audited(
        ctx,
        by,
        "user.delete",
        "user",
        uid,
        {"username": person["username"], "by": "provisioning"},
    )


# -- groups --------------------------------------------------------------------------------------


async def show_groups(
    ctx: AppContext, groups: list[dict[str, Any]], base: str, *, members: bool
) -> list[Any]:
    found = await ctx.store.sso_group_members([int(g["id"]) for g in groups]) if members else {}
    return [scim.group_resource(g, found.get(int(g["id"])), base) for g in groups]


async def list_groups(
    ctx: AppContext, condition: str | None, start: int, count: int, base: str, *, members: bool
) -> tuple[int, list[Any]]:
    query = _query(condition, GROUP_FILTERS)
    total, groups = await _page(ctx.store.sso_group_page, query, start, count)
    return total, await show_groups(ctx, groups, base, members=members)


async def find_group(ctx: AppContext, given: str) -> tuple[dict[str, Any], GroupData]:
    """A group and what a client may change of it."""
    gid = _identifier(given)
    group = await ctx.store.sso_group(gid)
    if group is None:
        raise ScimError(404, f"no group {given[:40]!r}")
    members = (await ctx.store.sso_group_members([gid]))[gid]
    data = GroupData(
        name=str(group["display_name"]),
        external_id=group["external_id"],
        members=frozenset(uid for uid, _name in members),
    )
    return group, data


async def _group_name_is_free(ctx: AppContext, name: str, but: int | None = None) -> None:
    if await ctx.store.sso_group_named(name) not in (None, but):
        raise ScimError(409, f"the group {name!r} already exists", "uniqueness")


async def create_group(ctx: AppContext, by: By, data: GroupData) -> int:
    await _group_name_is_free(ctx, data.name)
    gid = int(await ctx.store.create_sso_group(data.name, data.external_id, time.time()))
    await _write_group(ctx, by, gid, GroupData(data.name, data.external_id), data, "created")
    return gid


async def update_group(
    ctx: AppContext, by: By, group: dict[str, Any], before: GroupData, after: GroupData
) -> None:
    if after == before:
        return
    gid = int(group["id"])
    await _group_name_is_free(ctx, after.name, but=gid)
    await ctx.store.set_sso_group(gid, after.name, after.external_id, time.time())
    await _write_group(ctx, by, gid, before, after, "changed")


async def _write_group(
    ctx: AppContext, by: By, gid: int, before: GroupData, after: GroupData, what: str
) -> None:
    store = ctx.store
    known = {int(p["id"]) for p in await store.sso_people(sorted(after.members))}
    moved = before.members ^ known
    if moved:
        await store.set_sso_group_members(gid, sorted(known))
    await _audited(
        ctx,
        by,
        "sso.group",
        "sso_group",
        gid,
        {
            "what": what,
            "name": after.name,
            "members": len(known),
            "added": len(known - before.members),
            "removed": len(before.members - known),
            # A member this appliance does not have — not provisioned yet, or an account with a
            # password. Said here, because the client is told nothing is wrong (RFC 7644 §3.5.2).
            "unknown": len(after.members - known),
        },
    )
    # From its first member on, the group is the provider's to say: what sign-ins said about it is
    # forgotten, under the names it had and has, and that can move anyone.
    names = {n for g in (before, after) for n in (g.name, g.external_id) if n}
    claims = await store.forget_claims(gid, sorted(names))
    renamed = (before.name, before.external_id) != (after.name, after.external_id)
    everyone = claims or (renamed and bool(before.members))
    if moved or everyone:
        config = await store.sso_config()
        await sso_people.settle(ctx, by, config, None if everyone else sorted(moved))


async def delete_group(ctx: AppContext, by: By, group: dict[str, Any], data: GroupData) -> None:
    await ctx.store.delete_sso_group(int(group["id"]))
    details = {"what": "deleted", "name": data.name, "removed": len(data.members)}
    await _audited(ctx, by, "sso.group", "sso_group", int(group["id"]), details)
    if data.members:
        config = await ctx.store.sso_config()
        await sso_people.settle(ctx, by, config, sorted(data.members))
