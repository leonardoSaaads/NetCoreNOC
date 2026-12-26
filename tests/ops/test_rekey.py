"""`admin rekey`: a key rotation from start to end, against the database (ADR #544).

Everything a key seals is seeded under key A, the key files are rotated to "B, then A", and the
claims are the ones an operator relies on: nothing is re-sealed before the appliance has started
with the new files; while A is still held every value opens, every lookup matches and every
password signs in; after the run nothing sealed needs A, the audit chain checks under B alone — the
rows A sealed vouched for by the checkpoint — and what cannot be re-sealed is counted, not lost.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from typing import Any

import pytest

from netcorenoc import __main__ as cli
from netcorenoc.crosscutting.auditing import audit
from netcorenoc.crosscutting.auditing.audit_seal import REKEY_ACTION
from netcorenoc.crosscutting.identity import auth, totp
from netcorenoc.crosscutting.identity.avatar import Avatar
from netcorenoc.crosscutting.sealing import secretbox, vault
from netcorenoc.engine.integrations import catalogue
from netcorenoc.engine.noc import kinds
from netcorenoc.engine.operate import rekey
from netcorenoc.store import Store
from netcorenoc.store.core.sealing import KID_META, ROTATION_META, SECRETS_ROTATION_META

A, B = b"rotation test key A, 32 bytes!!!", b"rotation test key B, 32 bytes!!!"
BOX_A, BOX_B = b"rotation secrets key A, 32 byte!", b"rotation secrets key B, 32 byte!"
PASSWORD = "correct horse battery staple"
CODE = "AB12-CD34"
BINDING = ("ref-1", "ssh", "10.0.0.1", 22, "", "view_only")


@pytest.fixture
def keys() -> Iterator[None]:
    before_vault, before_box = vault.current(), secretbox.current()
    vault.configure(vault.Vault.from_key(A))
    secretbox.configure(secretbox.SecretBox.from_key(BOX_A))
    try:
        yield
    finally:
        vault.configure(before_vault)
        secretbox.configure(before_box)


def _rotate(*, drop_previous: bool = False) -> None:
    if drop_previous:
        vault.configure(vault.Vault.from_key(B))
        secretbox.configure(secretbox.SecretBox.from_key(BOX_B))
    else:
        vault.configure(vault.Vault.from_keys([B, A]))
        secretbox.configure(secretbox.SecretBox.from_keys([BOX_B, BOX_A]))


async def _event(store: Store, action: str) -> None:
    await audit.write_event(
        store, ts=time.time(), actor="t", role=None, source_ip=None, action=action, outcome="ok"
    )


async def _seed(store: Store) -> dict[str, Any]:
    """Under key A: a person with everything a key seals, a credential, an agent, the settings."""
    now = time.time() - 60
    async with store.lock:
        await store.open_vault()
        uid = await store.create_user("vera", auth.hash_password(PASSWORD), "admin", False, now)
        await store.set_user_email(uid, "vera@example.com", now)
        await store.set_display_name(uid, "Vera Lima", now)
        await store.set_summary(uid, "On call", now)
        await store.put_avatar(uid, Avatar("image/png", 1, 1, b"\x89PNG-ish", "0" * 64), now)
        await store.enroll_second_factor(
            uid, "JBSWY3DPEHPK3PXP", 0, [totp.recovery_digest(CODE)], now
        )
        await store.set_meta("config.email", '{"host": "mail.example.com"}')
        community = await store.community_hmac_key()
        box = secretbox.current()
        sealed = box.seal(kinds.binding(*BINDING), {"username": "noc", "password": "pw"})
        secret = await store.noc_create_secret(
            {
                "ref": BINDING[0],
                "name": "core",
                "description": "",
                "kind": BINDING[1],
                "access_level": BINDING[5],
                "host": BINDING[2],
                "port": BINDING[3],
                "protocol_version": BINDING[4],
                "sealed": sealed,
                "monitor": False,
            },
            now,
            "t",
        )
        agent = await store.noc_create_agent(
            {"name": "Iris", "role": "engineer", "adapter": "webhook", "entry": True}, now, "t"
        )
        await store.conn.execute(
            "UPDATE noc_agent SET token_sealed = ?, webhook_key_sealed = ? WHERE id = ?",
            (
                box.seal(f"noc-agent:{agent}:token", {"token": "agent-token"}),
                box.seal(f"noc-agent:{agent}:webhook", {"key": "hook-key"}),
                agent,
            ),
        )
        ref = "int_0123456789abcdef"
        integration = await store.integration_add(
            ref,
            "telegram",
            box.seal(catalogue.binding(ref, "telegram"), {"token": "bot-token"}),
            {
                "name": "Night shift",
                "config": {"chat": "-1"},
                "place": "Night shift",
                "events": ["opened"],
                "min_priority": "minor",
                "customers": None,
                "names": True,
            },
            now,
            "t",
        )
        await _event(store, "user.create")
        await _event(store, "user.update")
        await store.commit()
    return {
        "user": uid,
        "secret": secret,
        "agent": agent,
        "community": community,
        "integration": integration,
    }


async def _everything_opens(store: Store, seeded: dict[str, Any]) -> None:
    uid = seeded["user"]
    async with store.lock:
        user = await store.get_user(uid)
        assert user is not None
        assert (user["email"], user["display_name"], user["summary"]) == (
            "vera@example.com",
            "Vera Lima",
            "On call",
        )
        assert auth.verify_password(PASSWORD, str(user["password_hash"]))
        avatar = await store.get_avatar(uid)
        assert avatar is not None and avatar["image"] == b"\x89PNG-ish"
        assert await store.second_factor_secret(uid) == ("JBSWY3DPEHPK3PXP", 0)
        assert [r["id"] for r in await store.recovery_accounts("vera@example.com")] == [uid]
        assert await store.get_meta("config.email") == '{"host": "mail.example.com"}'
        assert await store.community_hmac_key() == seeded["community"]
        row = await store.noc_get_secret(seeded["secret"], sealed=True)
        assert row is not None
        box = secretbox.current()
        assert box.open(kinds.binding(*BINDING), str(row["sealed"]))["password"] == "pw"
        cur = await store.conn.execute(
            "SELECT token_sealed, webhook_key_sealed FROM noc_agent WHERE id = ?",
            (seeded["agent"],),
        )
        token, hook = await cur.fetchone()  # type: ignore[misc]
        agent = seeded["agent"]
        assert box.open(f"noc-agent:{agent}:token", token) == {"token": "agent-token"}
        assert box.open(f"noc-agent:{agent}:webhook", hook) == {"key": "hook-key"}
        told = await store.integration(seeded["integration"])
        assert told is not None
        where = catalogue.binding(told["ref"], told["kind"])
        assert box.open(where, told["sealed"]) == {"token": "bot-token"}
        chain = await audit.verify_chain(store)
        assert chain.ok, chain.render()


@pytest.mark.usefixtures("keys")
async def test_a_rotation_re_seals_everything_and_the_old_key_can_then_be_removed(
    store: Store,
) -> None:
    seeded = await _seed(store)
    _rotate()
    with pytest.raises(rekey.RekeyError, match="has not started with these key files"):
        await rekey.rekey(store)  # every process restarted first: nothing is re-sealed before
    before = await rekey.status(store)
    assert before.pending["app_user.email"] == 1 and before.pending["noc_agent.token"] == 1
    assert before.passwords == 1 and not before.done

    async with store.lock:
        await store.open_vault()  # the appliance starts with "B, then A"
        await store.commit()
        assert (await store.get_meta(ROTATION_META) or "").startswith(vault.current().kid.hex())
        assert (await store.get_meta(SECRETS_ROTATION_META) or "").startswith(
            secretbox.current().kid.hex()
        )
        assert await store.get_meta(KID_META) == vault.Vault.from_key(A).kid.hex()
        # During the rotation: a recovery code made under A still works, once.
        assert await store.take_recovery_code(seeded["user"], totp.recovery_digests(CODE), 1.0)
        fresh = [totp.recovery_digest("ZZ99-YY88")]  # a new set, under B
        await store.replace_recovery_codes(seeded["user"], fresh, time.time())
        await _event(store, "user.update")  # sealed under B, beside rows sealed under A
        await store.commit()
    await _everything_opens(store, seeded)

    report = await rekey.rekey(store)
    assert report.done, report.render()
    assert report.resealed["app_user.email"] == 1 and report.resealed["noc_secret.sealed"] == 1
    assert report.resealed["integration.sealed"] == 1
    assert report.resealed["meta"] == 3  # config.email, the community key, the audit anchor
    assert report.passwords == 1, "a password moves to B only at its owner's next sign-in"
    assert report.recovery_codes == 0, "the set made under A was replaced"
    assert "admin reset-password" in report.render()
    async with store.lock:
        assert await store.get_meta(KID_META) == vault.current().kid.hex()
        cur = await store.conn.execute(
            "SELECT outcome, object_id FROM audit_log WHERE action = ? ORDER BY id", (REKEY_ACTION,)
        )
        assert [tuple(r) for r in await cur.fetchall()] == [("ok", vault.current().kid.hex())]

    _rotate(drop_previous=True)  # A's lines removed from both files
    async with store.lock:
        await store.open_vault()  # the database's key is B now: no refusal
        await store.commit()
    async with store.lock:
        user = await store.get_user(seeded["user"])
        assert user is not None
        assert not auth.verify_password(PASSWORD, str(user["password_hash"])), "as reported"
        await store.replace_password(seeded["user"], auth.hash_password(PASSWORD), time.time())
        await store.commit()
    await _everything_opens(store, seeded)
    after = await rekey.status(store)
    assert after.done and not after.previous and after.passwords == 0


@pytest.mark.usefixtures("keys")
async def test_a_value_the_appliance_rewrote_meanwhile_is_left_as_it_is(store: Store) -> None:
    seeded = await _seed(store)
    _rotate()
    async with store.lock:
        await store.open_vault()
        await store.commit()
        page = await store.sealed_page("app_user.email", 0, 10)
        old = page[0][1]
        await store.set_user_email(seeded["user"], "new@example.com", time.time())
        await store.commit()
        assert not await store.reseal("app_user.display_name", seeded["user"], "nc1:x", "nc1:y")
        assert not await store.reseal_email(seeded["user"], old, "nc1:z", None)
    report = await rekey.rekey(store)
    assert report.done
    async with store.lock:
        user = await store.get_user(seeded["user"])
    assert user is not None and user["email"] == "new@example.com"


@pytest.mark.usefixtures("keys")
def test_the_command_counts_then_re_seals_and_says_what_is_left(
    db_url: str, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    monkeypatch.delenv("NETCORENOC_DB_SCHEMA", raising=False)
    monkeypatch.setenv("NETCORENOC_DATABASE_URL", db_url)
    monkeypatch.setattr(vault, "install", lambda _path: vault.current())

    async def seed_then_start() -> None:
        store = Store(db_url)
        await store.open()
        try:
            await _seed(store)
            _rotate()
            async with store.lock:
                await store.open_vault()
                await store.commit()
        finally:
            await store.close()

    asyncio.run(seed_then_start())
    monkeypatch.setattr(secretbox, "install", lambda _p, *, secret_key: secretbox.current())
    assert cli.main(["admin", "rekey", "--status"]) == 0
    counted = capsys.readouterr().out
    assert "STILL under a previous key: 1 in app_user.email" in counted
    assert cli.main(["admin", "rekey"]) == 0
    done = capsys.readouterr().out
    assert "nothing sealed needs the previous key(s)" in done
    for text in (counted, done):
        assert "vera@example.com" not in text and "agent-token" not in text


def test_the_report_says_what_a_removed_key_left_behind() -> None:
    """Seen in the lab: after the old line was removed, the report still said the recovery codes
    "stop working when it is removed" — they already had."""
    held = rekey.Report(previous=["ab0b3573"], passwords=1, recovery_codes=1).render()
    assert "stop working when it is removed" in held
    assert "their next sign-in moves it" in held
    gone = rekey.Report(passwords=1, recovery_codes=1).render()
    assert "previous key(s) held: none" in gone
    assert "made with a key no longer held: they no longer work" in gone
    assert "one made with a removed key needs `admin reset-password`" in gone
    assert "when it is removed" not in gone
