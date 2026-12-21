"""The Kubernetes API, as far as the appliance uses it: label its own pods and resize them in place.

ADR #542. Two things, both on the StatefulSet's own pods and nothing else:

* **The role label** (``netcorenoc-role``: ``leader`` or ``standby``). Both pods are *Ready* while
  healthy — a standby that never was would stall every rolling update and make the
  PodDisruptionBudget refuse every drain — so the Services select the leader by this label, which
  the leader sets on itself and on the other pod, and a standby sets on itself. Patroni and
  CloudNativePG route to their primary the same way.
* **The size** — Settings → System → Availability saves a CPU and memory size; the leader keeps
  every appliance pod at it through the ``pods/resize`` subresource (in-place resize, GA in
  Kubernetes 1.35), without restarting the container and without patching the StatefulSet.

The chart's ``Role`` grants ``get`` and ``patch`` on ``pods`` and ``patch`` on ``pods/resize``, all
limited by ``resourceNames`` to this release's own pods: the service account can patch no other
pod, and can delete or exec into nothing at all. For Settings → System → Availability (ADR #556) it
may also ``list`` the namespace's pods by label (the release's and its database's: where they run),
read the nodes through a read-only ``ClusterRole`` (``rbac.nodes``), and ``create`` a
CloudNativePG ``Backup`` (*Back up now*). ADR #558 adds ``create``, ``get`` and ``delete`` on
Jobs: the site search's, which the chart's admission policy keeps to that one shape.

This is deliberately not a client library, nor a new dependency: three calls, made every ten
seconds at most (and a standby's ``GET`` of the other pods every two seconds, only during the grace
after its own reconnect: `engine/operate/takeover.py`, ADR #555), are the standard library's
``urllib`` in a thread, against the cluster's CA, never
through an egress proxy and never following a redirect — as the appliance's other outbound calls are
(`engine/noc/webhook.py`, `engine/noc/llm_http.py`). The service-account token is read again on
every call, because the kubelet rotates projected tokens (about hourly) and a token cached at start
would stop working.
"""

from __future__ import annotations

import asyncio
import http.client
import json
import math
import os
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

__all__ = ["CONTAINER", "ROLE_LABEL", "ApiRequest", "Kube", "KubeError", "Size", "summary"]

SA_DIR = Path("/var/run/secrets/kubernetes.io/serviceaccount")
#: The appliance's container in its pod (`deploy/helm/netcorenoc/templates/statefulset.yaml`).
CONTAINER = "netcorenoc"
#: The label the Services select the leader by (`templates/services.yaml`).
ROLE_LABEL = "netcorenoc-role"
TIMEOUT_S = 10.0
#: A pod is a few tens of KiB; nothing the API answers here is larger than this.
MAX_BODY = 4 * 2**20

_MEMORY_UNITS = {
    "": 1,
    "k": 10**3,
    "M": 10**6,
    "G": 10**9,
    "T": 10**12,
    "Ki": 2**10,
    "Mi": 2**20,
    "Gi": 2**30,
    "Ti": 2**40,
}
_QUANTITY = re.compile(r"^([0-9]+(?:\.[0-9]+)?)([a-zA-Z]*)$")
_RESIZING = {"PodResizePending": "pending", "PodResizeInProgress": "in_progress"}
#: An operator's API (group/version), and a name (RFC 1123 subdomain): nothing else is ever put
#: in a request's path.
_API = re.compile(r"^[a-z0-9]([-a-z0-9.]*[a-z0-9])?/v[0-9]+((alpha|beta)[0-9]+)?$")
_NAME = re.compile(r"^[a-z0-9]([-a-z0-9]*[a-z0-9])?(\.[a-z0-9]([-a-z0-9]*[a-z0-9])?)*$")
#: A label's key (an optional DNS prefix, then a name) and its value, as the API defines them.
_LABEL_KEY = re.compile(
    r"^([a-z0-9]([-a-z0-9.]*[a-z0-9])?/)?[A-Za-z0-9]([-A-Za-z0-9_.]*[A-Za-z0-9])?$"
)
_LABEL_VALUE = re.compile(r"^([A-Za-z0-9]([-A-Za-z0-9_.]{0,61}[A-Za-z0-9])?)?$")
#: The most objects one list asks for: a release has a handful of pods, a cluster a few nodes.
LIST_LIMIT = 100


@dataclass(frozen=True, slots=True)
class ApiRequest:
    """One call to the API server: what `Kube` sends, and what a test's fake receives."""

    method: str
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""


#: Sends one request and answers its status and body; the default is `urllib`, in a thread.
Sender = Callable[[ApiRequest], Awaitable[tuple[int, bytes]]]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None  # the 3xx itself is the answer, and an error


class KubeError(RuntimeError):
    """The API refused or could not be reached; the message is the API's own, or the transport's."""

    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True, slots=True)
class Size:
    """A container size: CPU in millicores, memory in MiB."""

    cpu_m: int
    memory_mib: int

    def quantities(self) -> dict[str, str]:
        return {"cpu": f"{self.cpu_m}m", "memory": f"{self.memory_mib}Mi"}

    def doc(self) -> dict[str, int]:
        return {"cpu_m": self.cpu_m, "memory_mib": self.memory_mib}

    @classmethod
    def of(cls, quantities: dict[str, Any] | None) -> Size | None:
        """From a ``requests`` or ``limits`` map; ``None`` unless it names both resources."""
        quantities = quantities or {}
        cpu, memory = cpu_m(quantities.get("cpu")), memory_mib(quantities.get("memory"))
        return None if cpu is None or memory is None else cls(cpu, memory)


def _split(quantity: Any) -> tuple[Decimal, str] | None:
    match = _QUANTITY.match(str(quantity or "").strip())
    if match is None:
        return None
    try:
        return Decimal(match.group(1)), match.group(2)
    except InvalidOperation:
        return None


def cpu_m(quantity: Any) -> int | None:
    """``"500m"`` → 500, ``"2"`` → 2000, ``"1.5"`` → 1500; ``None`` for what is not a CPU."""
    parts = _split(quantity)
    if parts is None or parts[1] not in ("", "m"):
        return None
    value, unit = parts
    return math.ceil(value if unit == "m" else value * 1000)


def memory_mib(quantity: Any) -> int | None:
    """``"1Gi"`` → 1024, ``"512Mi"`` → 512, ``"1G"`` → 954 (rounded up); ``None`` otherwise."""
    parts = _split(quantity)
    if parts is None or parts[1] not in _MEMORY_UNITS:
        return None
    value, unit = parts
    return math.ceil(value * _MEMORY_UNITS[unit] / 2**20)


def _container(items: list[dict[str, Any]] | None, name: str) -> dict[str, Any]:
    return next((c for c in items or [] if c.get("name") == name), {})


def summary(pod: dict[str, Any], container: str = CONTAINER) -> dict[str, Any]:
    """What the console shows of one pod: the size asked for, the size the kubelet has applied,
    and a resize the kubelet has not finished (``PodResizePending``: ``Deferred`` while the node
    lacks room, ``Infeasible`` when it never will; ``PodResizeInProgress``, with ``Error``)."""
    spec = _container(pod.get("spec", {}).get("containers"), container)
    status = pod.get("status", {})
    applied = _container(status.get("containerStatuses"), container).get("resources", {})
    resize = None
    for condition in status.get("conditions") or []:
        kind = condition.get("type")
        if (
            kind in ("PodResizePending", "PodResizeInProgress")
            and condition.get("status") == "True"
        ):
            resize = {
                "state": "pending" if kind == "PodResizePending" else "in_progress",
                "reason": str(condition.get("reason") or ""),
                "message": str(condition.get("message") or "")[:500],
            }
    size = Size.of(spec.get("resources", {}).get("limits"))
    now = Size.of(applied.get("limits"))
    return {
        "name": pod.get("metadata", {}).get("name", ""),
        "role": (pod.get("metadata", {}).get("labels") or {}).get(ROLE_LABEL),
        "node": pod.get("spec", {}).get("nodeName"),
        "qos": status.get("qosClass"),
        "spec": None if size is None else size.doc(),
        "applied": None if now is None else now.doc(),
        "resize": resize,
    }


def resize_patch(pod: dict[str, Any], want: Size, container: str = CONTAINER) -> dict[str, Any]:
    """The strategic-merge patch that gives ``container`` the limits ``want``.

    The QoS class of a pod cannot change in place. A ``Guaranteed`` pod (the chart's default, so
    the kubelet evicts it last) keeps requests equal to limits; any other keeps its requests,
    lowered to the new limit where they would exceed it.
    """
    limits = want.quantities()
    if pod.get("status", {}).get("qosClass") == "Guaranteed":
        asked = dict(limits)
    else:
        spec = _container(pod.get("spec", {}).get("containers"), container)
        asked = dict(spec.get("resources", {}).get("requests") or {})
        if (cpu_m(asked.get("cpu")) or 0) > want.cpu_m:
            asked["cpu"] = limits["cpu"]
        if (memory_mib(asked.get("memory")) or 0) > want.memory_mib:
            asked["memory"] = limits["memory"]
    resources = {"limits": limits, **({"requests": asked} if asked else {})}
    return {"spec": {"containers": [{"name": container, "resources": resources}]}}


class Kube:
    """The in-cluster API, authenticated as the pod's service account."""

    def __init__(
        self,
        base_url: str,
        namespace: str,
        sa_dir: Path = SA_DIR,
        send: Sender | None = None,
        pods: tuple[str, ...] = (),
    ) -> None:
        self.base_url, self.namespace, self.sa_dir = base_url, namespace, sa_dir
        self.pods = pods  # the StatefulSet's pods (`NETCORENOC_KUBE_PODS`), this one among them
        self._sender = send or self._urllib

    @classmethod
    def from_environment(cls, pods: str = "", sa_dir: Path = SA_DIR) -> Kube | None:
        """The cluster this pod runs in; ``None`` outside one (Compose, systemd, a laptop)."""
        host = os.environ.get("KUBERNETES_SERVICE_HOST", "").strip()
        port = os.environ.get("KUBERNETES_SERVICE_PORT", "443").strip() or "443"
        try:
            namespace = (sa_dir / "namespace").read_text(encoding="utf-8").strip()
        except OSError:
            return None
        if not host or not namespace or not (sa_dir / "token").is_file():
            return None
        host = f"[{host}]" if ":" in host else host  # an IPv6 service address
        names = tuple(name for name in pods.split(",") if name)
        return cls(f"https://{host}:{port}", namespace, sa_dir, pods=names)

    async def _urllib(self, request: ApiRequest) -> tuple[int, bytes]:
        return await asyncio.to_thread(self._blocking, request)

    def _blocking(self, request: ApiRequest) -> tuple[int, bytes]:
        context = ssl.create_default_context(cafile=str(self.sa_dir / "ca.crt"))
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),  # the API server is never reached through a proxy
            urllib.request.HTTPSHandler(context=context),
            _NoRedirect(),
        )
        call = urllib.request.Request(  # always https://, built in from_environment
            request.url, data=request.body or None, headers=request.headers, method=request.method
        )
        try:
            with opener.open(call, timeout=TIMEOUT_S) as answer:  # nosec B310
                return int(answer.status), answer.read(MAX_BODY)
        except urllib.error.HTTPError as exc:
            with exc:
                return int(exc.code), exc.read(MAX_BODY)

    def _path(self, pod: str) -> str:
        if len(pod) > 253 or not _NAME.match(pod) or not _NAME.match(self.namespace):
            raise KubeError(f"not a pod name: {pod[:64]!r}")
        return f"/api/v1/namespaces/{self.namespace}/pods/{pod}"

    async def _send(
        self, method: str, path: str, patch: Any = None, kind: str = ""
    ) -> dict[str, Any]:
        token = (self.sa_dir / "token").read_text(encoding="utf-8").strip()
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        if kind:
            headers["Content-Type"] = kind
        body = json.dumps(patch).encode() if patch is not None else b""
        try:
            status, raw = await self._sender(
                ApiRequest(method, self.base_url + path, headers, body)
            )
        except (OSError, http.client.HTTPException) as exc:  # ssl.SSLError is an OSError
            raise KubeError(f"the Kubernetes API is unreachable: {type(exc).__name__}") from exc
        try:
            answer = json.loads(raw) if raw else {}
        except ValueError:
            answer = {}
        if status >= 300:
            message = answer.get("message") if isinstance(answer, dict) else None
            raise KubeError(str(message or f"HTTP {status}"), status)
        if not isinstance(answer, dict):
            raise KubeError("the Kubernetes API answered something that is not an object")
        return answer

    async def custom(self, api: str, plural: str, name: str) -> dict[str, Any]:
        """``GET`` one namespaced object of an operator's API (``postgresql.cnpg.io/v1``,
        ``clusters``, its name): the chart's Role names each one this may read."""
        if not (_API.match(api) and _NAME.match(plural) and _NAME.match(name)) or len(name) > 253:
            raise KubeError(f"not an object: {api}/{plural}/{name[:64]!r}")
        if not _NAME.match(self.namespace):
            raise KubeError(f"not a namespace: {self.namespace[:64]!r}")
        return await self._send("GET", f"/apis/{api}/namespaces/{self.namespace}/{plural}/{name}")

    async def pod(self, name: str) -> dict[str, Any]:
        return await self._send("GET", self._path(name))

    async def labelled_pods(self, labels: dict[str, str]) -> list[dict[str, Any]]:
        """``list`` this namespace's pods that carry every label in ``labels`` (ADR #556): the
        release's own and its database's, for the console's picture of where they run."""
        if (
            not labels
            or not _NAME.match(self.namespace)
            or not all(
                _LABEL_KEY.match(k) and len(k) <= 316 and _LABEL_VALUE.match(v)
                for k, v in labels.items()
            )
        ):
            raise KubeError(f"not a label selector: {sorted(labels)[:4]!r}")
        query = urllib.parse.urlencode(
            {
                "labelSelector": ",".join(f"{k}={v}" for k, v in sorted(labels.items())),
                "limit": str(LIST_LIMIT),
            }
        )
        answer = await self._send("GET", f"/api/v1/namespaces/{self.namespace}/pods?{query}")
        return [item for item in answer.get("items") or [] if isinstance(item, dict)]

    async def nodes(self) -> list[dict[str, Any]]:
        """``list`` the cluster's nodes (ADR #556; the chart's ``ClusterRole``, read-only)."""
        answer = await self._send("GET", f"/api/v1/nodes?limit={LIST_LIMIT}")
        return [item for item in answer.get("items") or [] if isinstance(item, dict)]

    async def create(self, api: str, plural: str, document: dict[str, Any]) -> dict[str, Any]:
        """``POST`` one namespaced object of an operator's API: a CloudNativePG ``Backup`` taken
        now (ADR #556). The chart's Role grants ``create`` on that one resource."""
        if not (_API.match(api) and _NAME.match(plural) and _NAME.match(self.namespace)):
            raise KubeError(f"not a resource: {api}/{plural}")
        path = f"/apis/{api}/namespaces/{self.namespace}/{plural}"
        return await self._send("POST", path, document, "application/json")

    async def delete(self, api: str, plural: str, name: str) -> dict[str, Any]:
        """``DELETE`` one namespaced object, its dependents after it (``Background``): a search's
        Job and its pod (ADR #558). The chart's Role grants ``delete`` on Jobs alone."""
        if not (_API.match(api) and _NAME.match(plural) and _NAME.match(name)) or len(name) > 253:
            raise KubeError(f"not an object: {api}/{plural}/{name[:64]!r}")
        if not _NAME.match(self.namespace):
            raise KubeError(f"not a namespace: {self.namespace[:64]!r}")
        path = f"/apis/{api}/namespaces/{self.namespace}/{plural}/{name}"
        body = {"kind": "DeleteOptions", "apiVersion": "v1", "propagationPolicy": "Background"}
        return await self._send("DELETE", path, body, "application/json")

    async def label(self, name: str, role: str) -> dict[str, Any]:
        """Set ``name``'s role label (a JSON merge patch: no other label or field is touched)."""
        patch = {"metadata": {"labels": {ROLE_LABEL: role}}}
        return await self._send("PATCH", self._path(name), patch, "application/merge-patch+json")

    async def resize(self, pod: dict[str, Any], want: Size) -> dict[str, Any]:
        """Patch ``pod``'s ``resize`` subresource; the API answers with the pod as it now stands."""
        name = pod.get("metadata", {}).get("name", "")
        return await self._send(
            "PATCH",
            f"{self._path(name)}/resize",
            resize_patch(pod, want),
            "application/strategic-merge-patch+json",
        )
