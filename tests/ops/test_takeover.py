"""The standby's wait and the leader's watch (ADR #542, `engine/operate/takeover.py`).

What a pod does about the other one: the standby hands over what its spool still holds and answers
its orchestrator's probes; the leader drains what was handed over, heartbeats, and steps down when
it lost the schema or the database.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import socket
import threading
import time
from pathlib import Path
from typing import Any

import asyncpg
import pytest

import kubefake
from netcorenoc.crosscutting.process import standby_http
from netcorenoc.crosscutting.process.kube import Kube, KubeError
from netcorenoc.crosscutting.process.settings import Settings, SettingsError
from netcorenoc.engine.operate import spoolid, takeover, watchdog
from netcorenoc.ingest.pipeline import records, spool
from netcorenoc.ingest.pipeline.process import IngestProcess
from netcorenoc.store import Store

import util


def _spool_with(directory: Path, count: int) -> int:
    writer = spool.SpoolWriter(directory, 1 << 40)
    try:
        events = [util.event(device=f"10.8.0.{i}", ts=time.time()) for i in range(count)]
        return writer.append([records.encode(e) for e in events])
    finally:
        writer.close()


async def test_a_standby_hands_its_spool_over_once_and_moves_its_cursor_past_it(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "spool"
    last = _spool_with(directory, 1200)
    monkeypatch.setattr(takeover, "BATCH", 500)
    assert await takeover.hand_over(store, directory) == 1200
    assert await takeover.hand_over(store, directory) == 0, "never twice"
    async with store.reading():
        rows = await store.handed_over(5000)
    name, cursor = await spoolid.resume(store, directory)
    assert [seq for _, seq, _ in rows] == list(range(1, last + 1))
    assert {spool_id for spool_id, _, _ in rows} == {name}
    assert cursor == last, "led again later, this pod replays none of them"


async def test_a_hand_over_stops_at_its_limit_so_the_lock_is_tried_again_soon(
    store: Store, tmp_path: Path
) -> None:
    directory = tmp_path / "spool"
    _spool_with(directory, 30)
    first = await takeover.hand_over(store, directory, limit=10)
    rest = await takeover.hand_over(store, directory)
    assert (first, rest) == (10, 20)


async def test_the_standby_hook_reports_itself_and_survives_a_schema_not_ready(
    store: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(takeover, "POLL_S", 0.0)
    directory = tmp_path / "spool"
    _spool_with(directory, 3)
    hook = takeover.Standby(store, directory)
    await hook()
    async with store.reading():
        rows = await store.instances()
    assert [(r["name"], r["role"]) for r in rows] == [(takeover.INSTANCE, "standby")]
    assert hook.handed == 3

    async def refused(*_args: Any) -> None:
        raise asyncpg.exceptions.UndefinedTableError('relation "appliance_instance" does not exist')

    monkeypatch.setattr(store, "report_instance", refused)
    hook._next = 0.0
    await hook()  # logged, not raised: the wait goes on
    hook._next = 0.0
    await hook()
    said = [r for r in caplog.records if "could not report itself" in r.getMessage()]
    assert len(said) == 1, "said once, not every two seconds"


@dataclasses.dataclass
class _Engine:
    taken: list[bytes] = dataclasses.field(default_factory=list)
    full: bool = False

    async def append(self, payloads: list[bytes]) -> bool:
        if self.full:
            return False
        self.taken.extend(payloads)
        return True

    @property
    def handoff_spool(self) -> Any:
        return self.append


async def _drain_until(store: Store, engine: _Engine, done: Any) -> None:
    task = asyncio.create_task(takeover.drain(store, engine))  # type: ignore[arg-type]
    try:
        async with asyncio.timeout(5):
            while not await done():
                await asyncio.sleep(0.02)
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


async def test_the_leader_drains_what_was_handed_over_into_its_spool_then_forgets_it(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(takeover, "DRAIN_EVERY_S", 0.01)
    async with store.lock:
        await store.hand_over("a" * 32, [(1, b"r1"), (2, b"r2")], "pod-1")
        await store.hand_over("b" * 32, [(9, b"r9")], "pod-0")
        await store.commit()
    engine = _Engine(full=True)

    async def waiting() -> bool:
        async with store.reading():
            return await store.handoff_waiting() == 0

    with pytest.raises(TimeoutError):  # a spool that refuses keeps them in the database
        await _drain_until(store, engine, waiting)
    assert engine.taken == []
    engine.full = False
    await _drain_until(store, engine, waiting)
    assert engine.taken == [b"r1", b"r2", b"r9"]


async def test_the_leader_steps_down_when_the_database_is_silent_past_the_watchdog(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(watchdog, "HEARTBEAT_S", 0.1)

    async def unreachable() -> bool:
        raise ConnectionRefusedError("no route")

    monkeypatch.setattr(store, "in_recovery", unreachable)
    leader = watchdog.Leader(store, watchdog_s=0.5)
    started = time.monotonic()
    with pytest.raises(takeover.StepDownError, match=r"NETCORENOC_WATCHDOG_S=0\.5"):
        await asyncio.wait_for(leader.watch(), timeout=10)
    assert 0.5 <= time.monotonic() - started < 5
    assert store.instance_lost, "nothing more is written or waited for"


async def test_the_leader_heartbeats_and_steps_down_at_once_when_it_lost_the_schema(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(watchdog, "HEARTBEAT_S", 0.1)
    leader = watchdog.Leader(store, watchdog_s=0.0)  # 0: no watchdog
    watching = asyncio.create_task(leader.watch())
    await asyncio.sleep(1.5)
    assert not watching.done(), "a healthy leader keeps leading"
    async with store.reading():
        rows = await store.instances()
    assert [(r["name"], r["role"]) for r in rows] == [(takeover.INSTANCE, "leader")]
    assert leader.status()["db_seen_s"] < 1.5
    store.instance_lost = True  # what a refused re-lock does (`lifecycle.rollback`)
    with pytest.raises(takeover.StepDownError, match="took the schema's instance lock"):
        await asyncio.wait_for(watching, timeout=5)


async def test_takeover_hygiene_logs_what_it_ended(
    store: Store, caplog: pytest.LogCaptureFixture
) -> None:
    async with store.lock:
        await store.open_search_run(by="t", seed=1, budget={}, at=time.time())
        await store.commit()
    await takeover.take_over(store)
    assert any("and 1 search(es) left running" in r.getMessage() for r in caplog.records)


# -- the standby's HTTP answers ------------------------------------------------------------------


def test_the_standby_is_alive_on_healthz_and_unavailable_everywhere_else() -> None:
    assert standby_http.answer(b"GET /healthz HTTP/1.1") == (200, {"status": "standby"})
    assert standby_http.answer(b"HEAD /healthz?x=1 HTTP/1.1")[0] == 200
    for line in (b"GET /readyz HTTP/1.1", b"GET / HTTP/1.1", b"POST /api/login HTTP/1.1"):
        assert standby_http.answer(line)[0] == 503
    assert standby_http.answer(b"\x16\x03\x01 nonsense")[0] == 400
    assert standby_http.answer(b"GET /healthz HTTP/1.1", alive=False)[0] == 503, "warm-up is over"


async def _ask(port: int, request: bytes) -> bytes:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(request)
    await writer.drain()
    answer = await reader.read()
    writer.close()
    return answer


async def test_the_standby_answers_its_probes_over_the_wire(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(standby_http, "READ_TIMEOUT_S", 0.3)
    server = await standby_http.serve("127.0.0.1", 0, None)
    port = server.port
    try:
        alive = await _ask(port, b"GET /healthz HTTP/1.1\r\nHost: x\r\n\r\n")
        assert alive.startswith(b"HTTP/1.1 200 OK\r\n") and alive.endswith(b'{"status": "standby"}')
        assert b"server:" not in alive.lower() and b"Cache-Control: no-store" in alive
        ready = await _ask(port, b"GET /readyz HTTP/1.1\r\n\r\n")
        assert ready.startswith(b"HTTP/1.1 503 ") and b"Retry-After: 5" in ready
        head = await _ask(port, b"HEAD /healthz HTTP/1.1\r\n\r\n")
        assert head.endswith(b"\r\n\r\n"), "no body to a HEAD"
        silent = await asyncio.wait_for(_ask(port, b"GET /healthz HTTP/1.1\r\n"), timeout=5)
        assert silent == b"", "a request that never ends is dropped"
        huge = await _ask(port, b"GET /" + b"a" * (standby_http.HEADER_LIMIT * 2) + b" HTTP/1.1")
        assert huge == b""
    finally:
        await server.close()


def _ask_blocking(port: int) -> bytes:
    with socket.create_connection(("127.0.0.1", port), timeout=5) as conn:
        conn.sendall(b"GET /healthz HTTP/1.1\r\n\r\n")
        return conn.recv(4096)


async def test_the_probes_answer_while_a_warm_up_holds_the_event_loop() -> None:
    """ADR #542, measured on the lab's cluster: a new leader's warm-up held the event loop past the
    probes' 3 s timeout, and readiness dropped it from the traps' Service for ~4 s."""
    server = await standby_http.serve("127.0.0.1", 0, None)
    answers: list[bytes] = []
    probe = threading.Thread(target=lambda: answers.append(_ask_blocking(server.port)))
    probe.start()
    time.sleep(1.0)  # on purpose: the main loop is held, as a warm-up holds it
    probe.join(timeout=5)
    await server.close()
    assert answers and answers[0].startswith(b"HTTP/1.1 200"), answers


async def test_the_probes_hand_their_port_over_and_nothing_is_refused_meanwhile() -> None:
    server = await standby_http.serve("127.0.0.1", 0, None)
    port = server.port
    kept = await server.close(keep=True)
    try:
        asking = asyncio.create_task(_ask(port, b"GET /readyz HTTP/1.1\r\n\r\n"))
        await asyncio.sleep(0.2)
        assert not asking.done(), "between the two servers the connection waits in the backlog"

        async def console(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            await reader.readuntil(b"\r\n\r\n")
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            await writer.drain()
            writer.close()

        taken = await asyncio.start_server(console, sock=kept[0])
        assert (await asyncio.wait_for(asking, 5)).startswith(b"HTTP/1.1 200 OK")
        taken.close()
        await taken.wait_closed()
    finally:
        for sock in kept:
            sock.close()


def _close(sockets: list[socket.socket] | None) -> None:
    for sock in sockets or []:
        sock.close()


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


async def test_a_new_leader_is_labelled_once_its_receiver_is_bound_and_its_peers_standby(
    store: Store, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """ADR #542, measured on the lab's cluster: the traps' Service selects the leader's label, and
    the loop that set it ran only after the engine warmed up — ~9 s in which traps went to no pod.
    Labelled at the lock, the ~1.6 s its receiver took to bind lost traps too: so once it is bound,
    and the leader that stopped, still receiving, is labelled a standby. A refused label is logged
    and left to the leader's loop; a pod scaled down is skipped."""
    old = kubefake.pod("netcorenoc-1")
    old["metadata"]["labels"] = {"netcorenoc-role": "leader"}
    api = kubefake.FakeApi(kubefake.pod(takeover.INSTANCE), old)
    pods = (takeover.INSTANCE, "netcorenoc-1", "netcorenoc-2")  # -2: scaled down, a 404
    client = kubefake.kube(api, tmp_path, pods=pods)
    monkeypatch.setattr(Kube, "from_environment", lambda *_: client)
    standby = dataclasses.replace(
        Settings(), http_host="127.0.0.1", http_port=_free_port(), standby=True
    )
    async with takeover.waiting(store, standby):
        pass
    _close(await takeover.release_probes())
    assert api.requests == [], "the lock alone labels nothing: the receiver is not bound yet"
    await takeover.lead()
    assert api.pods[takeover.INSTANCE]["metadata"]["labels"] == {"netcorenoc-role": "leader"}
    assert old["metadata"]["labels"] == {"netcorenoc-role": "standby"}
    await takeover.lead()  # once
    assert len(api.requests) == 3
    api.forbidden.add(takeover.INSTANCE)
    async with takeover.waiting(store, standby):
        pass
    _close(await takeover.release_probes())
    await takeover.lead()  # refused: logged, and the leader's loop tries again


async def test_a_silent_api_is_asked_again_for_the_leaders_label_while_the_start_goes_on(
    store: Store, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """ADR #623, on k3s with the leader's node off: the API server and etcd's leader went with it,
    one try of 3 s ended unanswered, and the next was the leader's loop's, 15 s later — 27 s in
    which traps went to no pod. It is asked again each second, and the start does not wait."""
    api = kubefake.FakeApi(kubefake.pod(takeover.INSTANCE))
    client = kubefake.kube(api, tmp_path, pods=(takeover.INSTANCE,))
    monkeypatch.setattr(Kube, "from_environment", lambda *_: client)
    monkeypatch.setattr(takeover, "LABEL_WAIT_S", 0.05)
    monkeypatch.setattr(takeover, "LABEL_TRY_S", 0.02)
    answers, label = iter(["silent", "unready", "silent"]), client.label

    async def asked(name: str, role: str) -> dict[str, Any]:
        how = next(answers, "label")
        if how == "silent":
            await asyncio.sleep(60)
        if how == "unready":
            raise KubeError("apiserver not ready", 503)
        return await label(name, role)

    monkeypatch.setattr(client, "label", asked)
    here = dataclasses.replace(
        Settings(), http_host="127.0.0.1", http_port=_free_port(), standby=True
    )
    async with takeover.waiting(store, here):
        pass
    _close(await takeover.release_probes())
    began = time.monotonic()
    await takeover.lead()
    assert time.monotonic() - began < 5 and "labels" not in api.pods[takeover.INSTANCE]["metadata"]
    async with asyncio.timeout(10):
        while "labels" not in api.pods[takeover.INSTANCE]["metadata"]:
            await asyncio.sleep(0.01)
    assert api.pods[takeover.INSTANCE]["metadata"]["labels"] == {"netcorenoc-role": "leader"}


def _with_ready(pod: dict[str, Any], ready: str, deleting: bool = False) -> dict[str, Any]:
    pod["status"]["conditions"] = [{"type": "Ready", "status": ready}]
    if deleting:
        pod["metadata"]["deletionTimestamp"] = "2026-12-20T17:00:00Z"
    return pod


@pytest.mark.parametrize(
    ("others", "gone"),
    [
        ([("netcorenoc-1", "True", False)], False),  # the leader is up: its grace stays
        ([("netcorenoc-1", "False", False)], True),  # its node stopped reporting
        ([("netcorenoc-1", "True", True)], True),  # being deleted
        ([], True),  # deleted: a 404
        ([("netcorenoc-1", "Unknown", False)], True),
    ],
)
async def test_a_standby_knows_the_leader_is_gone_when_no_other_pod_is_ready(
    store: Store, tmp_path: Path, others: list[tuple[str, str, bool]], gone: bool
) -> None:
    """ADR #555: what ends the grace after a reconnect (`lifecycle._take_instance`)."""
    pods = [kubefake.pod(takeover.INSTANCE)] + [
        _with_ready(kubefake.pod(name), ready, deleting) for name, ready, deleting in others
    ]
    api = kubefake.FakeApi(*pods)
    client = kubefake.kube(api, tmp_path, pods=(takeover.INSTANCE, "netcorenoc-1"))
    assert await takeover.Standby(store, None, client).leader_gone() is gone
    assert [r.method for r in api.requests] == ["GET"]  # the other pod only, never this one


async def test_a_standby_that_cannot_tell_keeps_the_grace(store: Store, tmp_path: Path) -> None:
    api = kubefake.FakeApi(kubefake.pod(takeover.INSTANCE), kubefake.pod("netcorenoc-1"))
    api.forbidden.add("netcorenoc-1")  # the API refuses: not known is not gone
    client = kubefake.kube(api, tmp_path, pods=(takeover.INSTANCE, "netcorenoc-1"))
    assert await takeover.Standby(store, None, client).leader_gone() is False
    assert await takeover.Standby(store, None, None).leader_gone() is False  # no cluster
    alone = kubefake.kube(api, tmp_path, pods=(takeover.INSTANCE,))
    assert await takeover.Standby(store, None, alone).leader_gone() is False  # one replica


class _Receiver(IngestProcess):
    def __init__(self) -> None:  # no process: only when it is closed matters here
        self.closed_at: float | None = None

    def close(self) -> None:
        self.closed_at = time.monotonic()

    async def wait_closed(self, timeout_s: float = 5.0) -> None:
        assert self.closed_at is not None


async def test_a_leader_that_stops_receives_until_its_successor_holds_the_traps_service(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """ADR #542, measured on the lab's cluster: a leader that closed its receiver as it stopped
    lost ~3 s of traps directly sent — 5 of them clears, which left their alarms open. It now
    receives, and spools, until it is no longer labelled the leader, and a little after."""
    me = kubefake.pod(takeover.INSTANCE)
    me["metadata"]["labels"] = {"netcorenoc-role": "leader"}
    api = kubefake.FakeApi(me)
    monkeypatch.setattr(Kube, "from_environment", lambda *_: kubefake.kube(api, tmp_path))
    monkeypatch.setattr(takeover, "LINGER_AFTER_S", 0.1)
    leader = dataclasses.replace(Settings(), standby=True)

    receiver = _Receiver()
    await takeover.close_receiver(receiver, leader)
    assert receiver.closed_at is None, "kept until the lock is released"
    lingering = asyncio.create_task(takeover.linger())
    await asyncio.sleep(0.8)
    assert receiver.closed_at is None, "still the leader's label: still receiving"
    moved = time.monotonic()
    me["metadata"]["labels"] = {"netcorenoc-role": "standby"}  # the successor relabelled it
    await asyncio.wait_for(lingering, 5)
    assert receiver.closed_at is not None and receiver.closed_at - moved >= 0.1

    monkeypatch.setattr(takeover, "LINGER_MAX_S", 0.3)  # a successor that never comes
    me["metadata"]["labels"] = {"netcorenoc-role": "leader"}
    stuck = _Receiver()
    await takeover.close_receiver(stuck, leader)
    await asyncio.wait_for(takeover.linger(), 5)
    assert stuck.closed_at is not None

    for alone in (Settings(), leader):  # no standby to follow it; then not on Kubernetes
        monkeypatch.setattr(Kube, "from_environment", lambda *_: None)
        at_once = _Receiver()
        await takeover.close_receiver(at_once, alone)
        assert at_once.closed_at is not None


async def test_the_only_replica_stops_at_once(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """ADR #563, measured on k3s with ``replicas: 1``: it waited 20 s for a successor's label, on
    every restart and every upgrade, with nobody to follow it."""
    api = kubefake.FakeApi(kubefake.pod(takeover.INSTANCE))
    only = kubefake.kube(api, tmp_path, pods=(takeover.INSTANCE,))
    monkeypatch.setattr(Kube, "from_environment", lambda *_: only)
    receiver = _Receiver()
    await takeover.close_receiver(receiver, dataclasses.replace(Settings(), standby=True))
    assert receiver.closed_at is not None


async def test_a_backlog_handed_over_is_drained_batch_after_batch(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR #563: one batch every two seconds took 25 s for the 6 261 traps of one restart."""
    monkeypatch.setattr(takeover, "BATCH", 2)
    async with store.lock:
        await store.hand_over("a" * 32, [(n, b"r%d" % n) for n in range(1, 8)], "pod-1")
        await store.commit()
    engine = _Engine()

    async def all_taken() -> bool:
        return len(engine.taken) == 7

    monkeypatch.setattr(takeover, "DRAIN_EVERY_S", 1.0)
    began = time.monotonic()
    await _drain_until(store, engine, all_taken)
    assert time.monotonic() - began < 2.0, "one wait, not one for each of the four batches"
    assert engine.taken == [b"r%d" % n for n in range(1, 8)]


async def test_waiting_serves_the_probes_until_the_console_takes_the_port(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR #542, measured on the lab's cluster: closing the probes with the lock left the new
    leader failing readiness and liveness for the ~8 s its engine took to warm up — out of the
    traps' Service while its receiver already spooled them. Alive for a bounded time only."""
    port = _free_port()
    settings = dataclasses.replace(Settings(), http_host="127.0.0.1", http_port=port)
    async with takeover.waiting(store, settings):
        assert store.standby is None, "without NETCORENOC_STANDBY there is no wait"
    standby = dataclasses.replace(settings, standby=True)
    healthz = b"GET /healthz HTTP/1.1\r\n\r\n"
    async with takeover.waiting(store, standby):
        assert isinstance(store.standby, takeover.Standby)
        assert (await _ask(port, healthz)).startswith(b"HTTP/1.1 200")
    assert store.standby is None
    assert (await _ask(port, healthz)).startswith(b"HTTP/1.1 200"), "alive while it warms up"
    kept = await takeover.release_probes()
    assert kept and kept[0].getsockname()[1] == port, "the console's server takes this port over"
    assert await takeover.release_probes() is None, "once"
    _close(kept)
    with pytest.raises(OSError):
        await _ask(port, healthz)
    monkeypatch.setattr(takeover, "WARMUP_S", 0.0)
    async with takeover.waiting(store, standby):
        assert (await _ask(port, healthz)).startswith(b"HTTP/1.1 200"), "a standby is alive"
    assert (await _ask(port, healthz)).startswith(b"HTTP/1.1 503"), "a start that hangs"
    _close(await takeover.release_probes())
    with pytest.raises(RuntimeError):
        async with takeover.waiting(store, standby):
            raise RuntimeError("the store did not open")
    with pytest.raises(OSError):  # a failed start frees the port at once
        await _ask(port, healthz)


def test_the_settings_are_read_and_refused_by_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NETCORENOC_STANDBY", "1")
    monkeypatch.setenv("NETCORENOC_WATCHDOG_S", "45")
    got = Settings.from_env()
    assert got.standby and got.watchdog_s == 45.0
    monkeypatch.setenv("NETCORENOC_STANDBY", "yes")
    with pytest.raises(SettingsError, match="NETCORENOC_STANDBY"):
        Settings.from_env()
    monkeypatch.setenv("NETCORENOC_STANDBY", "0")
    monkeypatch.setenv("NETCORENOC_WATCHDOG_S", "-1")
    with pytest.raises(SettingsError, match="NETCORENOC_WATCHDOG_S"):
        Settings.from_env()


def test_the_pods_and_the_trusted_proxies_are_read_normalised_and_refused_by_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NETCORENOC_KUBE_PODS", " netcorenoc-0, netcorenoc-1 ,")
    monkeypatch.setenv("NETCORENOC_TRUSTED_PROXIES", "10.244.1.7/16, fd00::1")
    got = Settings.from_env()
    assert got.kube_pods == "netcorenoc-0,netcorenoc-1"
    assert got.proxies == ["10.244.0.0/16", "fd00::1/128"], (
        "host bits dropped: uvicorn refuses them"
    )
    for name, wrong in (
        ("NETCORENOC_KUBE_PODS", "netcorenoc-0,../etc"),
        ("NETCORENOC_KUBE_PODS", "Netcorenoc-0"),
        ("NETCORENOC_TRUSTED_PROXIES", "10.0.0.0/33"),
        ("NETCORENOC_TRUSTED_PROXIES", "*"),
    ):
        monkeypatch.setenv(name, wrong)
        with pytest.raises(SettingsError, match=name):
            Settings.from_env()
        monkeypatch.delenv(name)
    assert Settings.from_env().proxies == [], "unset: no forwarded header is believed"


class _Opening:
    """A store whose ``open`` fails with each of ``errors`` in turn, then succeeds."""

    def __init__(self, *errors: BaseException) -> None:
        self.errors, self.opened, self.closed = list(errors), 0, 0

    async def open(self) -> None:
        if self.errors:
            raise self.errors.pop(0)
        self.opened += 1

    async def close(self) -> None:
        self.closed += 1


async def test_a_standby_waits_for_the_database_and_the_schema_a_first_install_creates(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """On a first install the pods start before the database is up and before the migration Job:
    a standby waits (Ready, answering its probes) instead of exiting, or `helm --wait` and Argo
    CD would never run the Job. Each distinct reason is said once."""
    from netcorenoc.store import MissingSchemaError, PendingMigrationsError, StoreRefusedError

    monkeypatch.setattr(takeover, "OPEN_RETRY_S", 0.0)
    standby = dataclasses.replace(Settings(), standby=True)
    missing = MissingSchemaError("schema 'netcorenoc' has no NetCoreNOC tables")
    store = _Opening(OSError("connection refused"), missing, missing, PendingMigrationsError("x"))
    await takeover.open_store(store, standby)  # type: ignore[arg-type]
    assert (store.opened, store.closed) == (1, 4)
    said = [r.getMessage() for r in caplog.records if "cannot be opened yet" in r.getMessage()]
    assert len(said) == 3 and "connection refused" in said[0], said

    refused = _Opening(StoreRefusedError("PostgreSQL 15 is too old"))  # no wait puts it right
    with pytest.raises(StoreRefusedError, match="too old"):
        await takeover.open_store(refused, standby)  # type: ignore[arg-type]
    for error in (missing, OSError("connection refused")):  # not a standby: exits, as before
        with pytest.raises(type(error)):
            await takeover.open_store(_Opening(error), Settings())  # type: ignore[arg-type]
