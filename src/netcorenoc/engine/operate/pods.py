"""The leader's hold on its pods, on Kubernetes (ADR #542): who is labelled leader, and their size.

**The role label.** The Services select the pod labelled ``netcorenoc-role=leader``
(`crosscutting/process/kube.py` says why readiness cannot do it). The leader labels itself
``leader`` and every other pod of the StatefulSet ``standby`` as soon as it leads, then every
``RECONCILE_S``; a standby labels itself (`takeover.Standby`). A leader writes a label only while
its database heartbeat is fresh: one cut off from the database may already have been replaced, and
must not take the label from the process that replaced it. The watchdog stops it soon after.

**The size.** Settings → System → Availability saves a CPU and memory size in ``meta``
(``config.resources``); the leader resizes every pod to it through the ``pods/resize``
subresource. The container is not restarted (the chart's ``resizePolicy`` is ``NotRequired``) and
the StatefulSet is not patched: a pod it creates again starts at the chart's size and is resized
within ``RECONCILE_S``. So the saved size survives a rollout, a node drain and a failover, and
Helm, which owns the StatefulSet, never sees a change it did not make. Clearing the saved size
hands the size back to the chart; running pods keep theirs until they are replaced.

Outside a cluster nothing here runs: there is no API to call, and the limits on the System screen
are the container runtime's, read from cgroup v2.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from netcorenoc.crosscutting.process.kube import Kube, KubeError, Size, summary
from netcorenoc.engine.operate import takeover
from netcorenoc.store.core.errors import OPEN_ERRORS

if TYPE_CHECKING:
    from netcorenoc.store import Store

__all__ = ["CPU_M", "MEMORY_MIB", "META_KEY", "RECONCILE_S", "Pods", "saved"]

log = logging.getLogger("netcorenoc")

META_KEY = "config.resources"
#: The sizes the console accepts. Below the floor the classifier falls behind a trap storm (the
#: Compose file's own limit is 1 GiB); above the ceiling no single appliance has a use for it.
CPU_M = (250, 16_000)
MEMORY_MIB = (256, 65_536)
#: How often the leader checks every pod's label and size.
RECONCILE_S = 10.0
#: Without `NETCORENOC_KUBE_PODS`, a standby seen within this long is resized too.
SEEN_S = 3 * takeover.REPORT_EVERY_S


def parse(text: str | None) -> Size | None:
    """The saved size, or ``None`` for none or for a document this version cannot read."""
    try:
        doc = json.loads(text or "null")
        size = Size(int(doc["cpu_m"]), int(doc["memory_mib"]))
    except ValueError, TypeError, KeyError:
        return None
    ok = CPU_M[0] <= size.cpu_m <= CPU_M[1] and MEMORY_MIB[0] <= size.memory_mib <= MEMORY_MIB[1]
    return size if ok else None


async def saved(store: Store) -> dict[str, Any] | None:
    """The saved document (size, who, when); the caller holds a read or write transaction."""
    text = await store.get_meta(META_KEY)
    if parse(text) is None:
        return None
    doc: dict[str, Any] = json.loads(text or "{}")
    return doc


class Pods:
    """The leader's reconcile loop, and what the console reads of it."""

    def __init__(
        self, store: Store, kube: Kube | None, fresh: Callable[[], bool] = lambda: True
    ) -> None:
        self.store, self.kube, self.fresh = store, kube, fresh
        self.pods: list[dict[str, Any]] = []
        self.error: str | None = None
        self.checked_at: float | None = None
        self._warned: str | None = None

    def _leads(self) -> bool:
        return self.store.led_since is not None and not self.store.instance_lost and self.fresh()

    async def _names(self) -> list[str]:
        assert self.kube is not None
        others = set(self.kube.pods)
        if not others:  # no list from the chart: the standbys this leader has seen
            async with self.store.reading():
                rows = await self.store.instances()
            others = {r["name"] for r in rows if r["role"] == "standby" and r["seen_s"] < SEEN_S}
        return [takeover.INSTANCE, *sorted(others - {takeover.INSTANCE})]

    async def _one(self, name: str, want: Size | None) -> dict[str, Any] | None:
        assert self.kube is not None
        role = "leader" if name == takeover.INSTANCE else "standby"
        try:
            pod = await self.kube.pod(name)
            if summary(pod)["role"] != role and self._leads():
                pod = await self.kube.label(name, role)
                log.warning("pod %s labelled %s (ADR #542)", name, role)
            now = summary(pod)
            if want is not None and now["spec"] != want.doc() and self._leads():
                now = summary(await self.kube.resize(pod, want))
                log.warning(
                    "pod %s resized to %s m CPU and %s MiB", name, want.cpu_m, want.memory_mib
                )
            return {**now, "error": None}
        except KubeError as exc:
            if exc.status == 404 and name != takeover.INSTANCE:
                return None  # scaled down: the chart names every pod it could have
            hint = " (does the chart's Role name this pod?)" if exc.status == 403 else ""
            return {"name": name, "error": f"{exc}{hint}"[:300]}

    async def apply(self) -> None:
        """One pass: read the saved size, then check each pod's label and size."""
        if self.kube is None or not self._leads():
            return
        try:
            async with self.store.reading():
                want = parse(await self.store.get_meta(META_KEY))
            names = await self._names()
        except OPEN_ERRORS as exc:
            self.error = f"the saved size could not be read: {type(exc).__name__}"
            return
        found = [await self._one(name, want) for name in names]
        self.pods = [p for p in found if p is not None]
        self.checked_at = time.time()
        failed = sorted({p["error"] for p in self.pods if p.get("error")})
        self.error = failed[0] if failed else None
        if self.error and self.error != self._warned:
            log.warning("pods: %s", self.error)
        self._warned = self.error

    async def loop(self) -> None:
        """Supervised beside the NOC's loops; returns at once outside a cluster."""
        while self.kube is not None:
            await self.apply()
            await asyncio.sleep(RECONCILE_S)

    def status(self, doc: dict[str, Any] | None) -> dict[str, Any]:
        return {
            "available": self.kube is not None,
            "saved": doc,
            "bounds": {"cpu_m": list(CPU_M), "memory_mib": list(MEMORY_MIB)},
            "pods": self.pods,
            "error": self.error,
            "checked_at": self.checked_at,
        }
