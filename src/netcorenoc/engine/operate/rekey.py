"""Key rotation: re-seal what a previous key sealed, and say what still needs it (ADR #544).

``python -m netcorenoc admin rekey`` runs it, beside the appliance, once **every** process was
restarted with the new key files — the new key on the first line, the old one on the second. It
refuses before the appliance has started under them (`sealing.ROTATION_META` and
`SECRETS_ROTATION_META`, noted at start): a value re-sealed under a key the running appliance does
not hold would not open there.

What it does, in batches of `BATCH` rows, each its own transaction:

1. **Checks the audit chain** under every key held, and stops on a break: a checkpoint written over
   a broken chain would vouch for it.
2. **Re-seals** each value a previous key sealed — personal data, the authenticator secrets, the
   `meta` secrets, the NOC's credentials (both layers, under a fresh data key) — and recomputes the
   address digests. A value the appliance rewrote meanwhile is left: it is under the new key.
3. **Appends a checkpoint** to the audit log, sealed under the key in use (`audit_seal.py`), and
   records the key in use as the database's (`sealing.KID_META`).

What it cannot re-seal is reported, never guessed at: a **password** is keyed with a pepper, and
only its owner's next sign-in rewrites it (`auth.needs_rehash`); a **recovery code** is a digest of
a code nobody stored. Both still work while the previous key is in the file; once it is removed,
those passwords need `admin reset-password` and those codes a new set. ``--status`` says how many.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.auditing import audit
from netcorenoc.crosscutting.auditing.audit_seal import REKEY_ACTION
from netcorenoc.crosscutting.identity import auth
from netcorenoc.crosscutting.sealing import secretbox, vault
from netcorenoc.engine.integrations import catalogue
from netcorenoc.engine.noc import kinds
from netcorenoc.store.core.keyring import SEALED_COLUMNS
from netcorenoc.store.core.sealing import (
    AUDIT_ANCHOR_META,
    EMAIL,
    KID_META,
    ROTATION_META,
    SECRET_META,
    SECRETS_ROTATION_META,
    email_index,
)

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["BATCH", "RekeyError", "Report", "rekey", "status"]

BATCH = 200
#: The vault place each column is sealed for; a credential's is its binding (`_binding`).
_PLACES = {
    "app_user.email": EMAIL,
    "app_user.display_name": "app_user.display_name",
    "app_user.summary": "app_user.summary",
    "user_avatar.image": "user_avatar.image",
    "app_user.totp": "app_user.totp",
}
_CREDENTIALS = (
    "noc_secret.sealed",
    "noc_agent.token",
    "noc_agent.webhook",
    "integration.sealed",
)


class RekeyError(Exception):
    """A rotation that must not go on — said, with what to do."""


@dataclass
class Report:
    """What a rotation re-sealed, and what still needs a previous key."""

    resealed: dict[str, int] = field(default_factory=dict)
    #: Values still sealed under a previous key, by column (after a run: changed meanwhile).
    pending: dict[str, int] = field(default_factory=dict)
    #: Accounts whose password only a sign-in (or `admin reset-password`) moves to the key in use.
    passwords: int = 0
    #: Accounts holding unused recovery codes made under a previous key.
    recovery_codes: int = 0
    previous: list[str] = field(default_factory=list)

    @property
    def done(self) -> bool:
        """Nothing sealed needs a previous key any more (passwords and codes aside)."""
        return not any(self.pending.values())

    def render(self) -> str:
        lines = [f"previous key(s) held: {', '.join(self.previous) or 'none'}"]
        lines += [f"re-sealed {n} value(s) in {name}" for name, n in self.resealed.items() if n]
        lines += [f"STILL under a previous key: {n} in {k}" for k, n in self.pending.items() if n]
        if self.passwords and not self.previous:
            lines.append(
                f"{self.passwords} account(s) have a password in an older form: one made unkeyed "
                "or with the key in use still works and its next sign-in moves it; one made with "
                "a removed key needs `admin reset-password`"
            )
        elif self.passwords:
            lines.append(
                f"{self.passwords} account(s) have a password made with a previous key: their next "
                "sign-in moves it; remove the key before that and they need `admin reset-password`"
            )
        if self.recovery_codes and self.previous:
            lines.append(
                f"{self.recovery_codes} account(s) hold recovery codes made with a previous key: "
                "they stop working when it is removed — ask for a new set first"
            )
        elif self.recovery_codes:  # the lab: the line was removed with these codes still unused
            lines.append(
                f"{self.recovery_codes} account(s) hold recovery codes made with a key no longer "
                "held: they no longer work — ask for a new set"
            )
        if self.previous and self.done:
            lines.append("nothing sealed needs the previous key(s): remove their line(s)")
        return "\n".join(lines)


def _kid(name: str, token: str) -> bytes | None:
    """The key the value is sealed under that the rotation moves: for a credential, both."""
    if name in _CREDENTIALS:
        kids = secretbox.SecretBox.token_kids(token)
        return None if kids is None else kids[0] + kids[1]
    return vault.token_kid(token)


def _current(name: str) -> bytes:
    if name in _CREDENTIALS:
        return secretbox.current().kid + vault.current().kid
    return vault.current().kid


def _binding(name: str, row: int, secret: dict[str, Any] | None) -> str:
    if name == "integration.sealed":
        assert secret is not None
        return catalogue.binding(str(secret["ref"]), str(secret["kind"]))
    if name == "noc_secret.sealed":
        assert secret is not None
        return kinds.binding(
            str(secret["ref"]),
            str(secret["kind"]),
            str(secret["host"]),
            int(secret["port"]),
            str(secret["protocol_version"]),
            str(secret["access_level"]),
        )
    return f"noc-agent:{row}:{name.rsplit('.', 1)[1]}"  # `agent_hire.binding`


def _resealer(name: str, bindings: dict[int, dict[str, Any]]) -> Callable[[int, str], str]:
    if name in _CREDENTIALS:
        box = secretbox.current()

        def credential(row: int, token: str) -> str:
            where = _binding(name, row, bindings.get(row))
            return box.seal(where, box.open(where, token))

        return credential
    place, keyring = _PLACES[name], vault.current()
    return lambda _row, token: keyring.seal(place, keyring.open(place, token))


async def _bindings(store: Store, name: str, ids: list[int]) -> dict[int, dict[str, Any]]:
    """What each row's seal names besides its number, for the columns where it does."""
    if name == "noc_secret.sealed":
        return await store.noc_secret_bindings(ids)
    if name == "integration.sealed":
        return await store.integration_bindings(ids)
    return {}


async def _column(store: Store, name: str, write: bool) -> tuple[int, int]:
    """``(re-sealed, still under a previous key)`` for one column."""
    done = left = after = 0
    current = _current(name)
    while True:
        async with store.lock:
            page = await store.sealed_page(name, after, BATCH)
            stale = [(row, token) for row, token in page if _kid(name, token) != current]
            if write and stale:
                ids = [row for row, _ in stale]
                again = _resealer(name, await _bindings(store, name, ids))
                for row, token in stale:
                    try:
                        new = again(row, token)
                    except vault.VaultError:  # under no key held: reported, never guessed at
                        left += 1
                        continue
                    if name == "app_user.email":
                        plain = vault.current().open_text(EMAIL, token)
                        ok = await store.reseal_email(row, token, new, email_index(plain))
                    else:
                        ok = await store.reseal(name, row, token, new)
                    done += ok
                    left += not ok
                await store.commit()
            elif not write:
                left += len(stale)
        if len(page) < BATCH:
            return done, left
        after = page[-1][0]


async def _meta(store: Store, write: bool) -> tuple[int, int]:
    keys = sorted(SECRET_META | {AUDIT_ANCHOR_META})
    keyring = vault.current()
    done = left = 0
    async with store.lock:
        for key, token in (await store.meta_sealed(keys)).items():
            if vault.token_kid(token) == keyring.kid:
                continue
            if not write:
                left += 1
                continue
            place = f"meta:{key}"
            ok = await store.meta_reseal(
                key, token, keyring.seal(place, keyring.open(place, token))
            )
            done, left = done + ok, left + (not ok)
        await store.commit()
    return done, left


async def _pending_people(store: Store, report: Report) -> None:
    async with store.lock:
        hashes = await store.password_hashes()
        rotation = await store.get_meta(ROTATION_META)
        since = float(rotation.split(":", 1)[1]) if rotation else None
        report.recovery_codes = await store.recovery_codes_before(since) if since else 0
    report.passwords = sum(1 for h in hashes if auth.needs_rehash(h))


async def _sweep(store: Store, write: bool) -> Report:
    report = Report(previous=[k.hex() for k in vault.current().kids[1:]])
    for name in SEALED_COLUMNS:
        done, left = await _column(store, name, write)
        report.resealed[name], report.pending[name] = done, left
    report.resealed["meta"], report.pending["meta"] = await _meta(store, write)
    await _pending_people(store, report)
    return report


async def status(store: Store) -> Report:
    """What still needs a previous key. Writes nothing."""
    return await _sweep(store, write=False)


async def rekey(store: Store, *, now: Callable[[], float] = time.time) -> Report:
    """Re-seal under the keys in use; see the module's docstring. Raises :class:`RekeyError`."""
    keyring, box = vault.current(), secretbox.current()
    async with store.lock:
        recorded = await store.get_meta(KID_META)
        rotation = await store.get_meta(ROTATION_META) or ""
        secrets_rotation = await store.get_meta(SECRETS_ROTATION_META) or ""
    started = recorded == keyring.kid.hex() or rotation.startswith(keyring.kid.hex() + ":")
    if box.previous and not secrets_rotation.startswith(box.kid.hex() + ":"):
        started = False
    if not started:
        raise RekeyError(
            "the appliance has not started with these key files yet: restart every appliance "
            "process with the new key files first, then run this again"
        )
    async with store.lock:
        chain = await audit.verify_chain(store)
    if not chain.ok:
        raise RekeyError(f"the audit chain does not check, so no checkpoint: {chain.render()}")
    report = await _sweep(store, write=True)
    async with store.lock:
        await audit.write_event(
            store,
            ts=now(),
            actor="cli",
            role=None,
            source_ip=None,
            action=REKEY_ACTION,
            outcome="ok" if report.done else "error",
            object_type="vault",
            object_id=keyring.kid.hex(),
            details={
                "previous": report.previous,
                "chain_rows": chain.checked,
                "resealed": {k: n for k, n in report.resealed.items() if n},
                "still_previous": {k: n for k, n in report.pending.items() if n},
            },
        )
        if report.done:
            await store.set_meta(KID_META, keyring.kid.hex())
        await store.commit()
    return report
