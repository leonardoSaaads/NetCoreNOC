"""A Kubernetes API that knows pods, their labels and their ``resize`` subresource (ADR #542).

What `crosscutting/process/kube.py` calls and nothing more: ``GET`` a pod, ``PATCH`` its labels with
a JSON merge patch, ``PATCH`` its ``resize`` subresource with a strategic-merge patch, and ``GET``
an operator's object by its path (``objects``: CloudNativePG's ``Cluster`` and ``ObjectStore``). For
the console's picture (ADR #556) it also lists the namespace's pods by ``labelSelector``, lists
the cluster's ``nodes``, and ``POST``s an operator's object (``created``: a ``Backup``); for the
site search's Job (ADR #558) it keeps what it created, by name, and ``DELETE``s it (``deleted``). It
answers the way the API server does (a ``Status`` object with a ``message`` on refusal), so the code
under test meets the real shapes, and it keeps every request so a test can say what was sent — the
bearer token included.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import SplitResult, parse_qs, urlsplit

from netcorenoc.crosscutting.process.kube import CONTAINER, ApiRequest, Kube

NAMESPACE = "noc"


def pod(name: str, cpu: str = "1", memory: str = "1Gi", qos: str = "Guaranteed") -> dict[str, Any]:
    size = {"cpu": cpu, "memory": memory}
    requests = dict(size) if qos == "Guaranteed" else {"cpu": "250m", "memory": "256Mi"}
    resources = {"limits": size, "requests": requests}
    applied = json.loads(json.dumps(resources))  # what the kubelet runs, apart from the spec
    return {
        "metadata": {"name": name, "namespace": NAMESPACE},
        "spec": {
            "nodeName": "worker-1",
            "containers": [{"name": CONTAINER, "resources": resources}],
        },
        "status": {
            "qosClass": qos,
            "conditions": [],
            "containerStatuses": [{"name": CONTAINER, "resources": applied}],
        },
    }


@dataclass(frozen=True)
class Seen:
    """A request as the fake received it: its headers by lower-case name, as HTTP compares them."""

    method: str
    url: SplitResult
    headers: dict[str, str]
    content: bytes


def _answer(code: int, body: dict[str, Any]) -> tuple[int, bytes]:
    return code, json.dumps(body).encode()


class FakeApi:
    """The pods, the requests seen, and the pods the service account may not touch."""

    def __init__(self, *pods: dict[str, Any]) -> None:
        self.pods = {p["metadata"]["name"]: p for p in pods}
        self.objects: dict[str, dict[str, Any]] = {}  # by path, e.g. /apis/<g>/<v>/namespaces/…
        self.requests: list[Seen] = []
        self.forbidden: set[str] = set()
        self.nodes: list[dict[str, Any]] = []
        self.created: list[tuple[str, dict[str, Any]]] = []
        self.deleted: list[tuple[str, dict[str, Any]]] = []

    def _status(self, code: int, message: str) -> tuple[int, bytes]:
        return _answer(code, {"kind": "Status", "status": "Failure", "message": message})

    async def send(self, sent: ApiRequest) -> tuple[int, bytes]:
        headers = {name.lower(): value for name, value in sent.headers.items()}
        request = Seen(sent.method, urlsplit(sent.url), headers, sent.body)
        self.requests.append(request)
        path = request.url.path
        if path == "/api/v1/nodes" and request.method == "GET":
            if "nodes" in self.forbidden:
                return self._status(403, 'nodes is forbidden: User cannot list resource "nodes"')
            return _answer(200, {"kind": "NodeList", "items": self.nodes})
        if path == f"/api/v1/namespaces/{NAMESPACE}/pods" and request.method == "GET":
            wanted = dict(
                term.split("=", 1)
                for term in parse_qs(request.url.query)["labelSelector"][0].split(",")
            )
            items = [
                p
                for p in self.pods.values()
                if all((p["metadata"].get("labels") or {}).get(k) == v for k, v in wanted.items())
            ]
            return _answer(200, {"kind": "PodList", "items": items})
        if path.startswith("/apis/") and request.method == "POST":
            if path.rsplit("/", 1)[-1] in self.forbidden:
                return self._status(403, f"{path} is forbidden: User cannot create it")
            made = json.loads(request.content)
            meta = made["metadata"]
            if "generateName" in meta or "name" not in meta:
                meta["name"] = meta.pop("generateName", "") + f"x{len(self.created)}"
            if f"{path}/{meta['name']}" in self.objects:
                return self._status(409, f'"{meta["name"]}" already exists')
            self.created.append((path, made))
            self.objects[f"{path}/{meta['name']}"] = made
            return _answer(201, made)
        if path.startswith("/apis/") and request.method == "DELETE":
            if path not in self.objects:
                return self._status(404, f'"{path.rsplit("/", 1)[-1]}" not found')
            self.deleted.append((path, json.loads(request.content or b"{}")))
            del self.objects[path]
            return _answer(200, {"kind": "Status", "status": "Success"})
        if path.startswith("/apis/") and request.method == "GET":
            name = path.rsplit("/", 1)[-1]
            if name in self.forbidden:
                return self._status(403, f'"{name}" is forbidden: User cannot get it')
            if path not in self.objects:
                return self._status(404, f'"{name}" not found')
            return _answer(200, self.objects[path])
        prefix = f"/api/v1/namespaces/{NAMESPACE}/pods/"
        if not path.startswith(prefix):
            return self._status(404, "the server could not find the requested resource")
        name, _, sub = request.url.path[len(prefix) :].partition("/")
        if name in self.forbidden:
            return self._status(403, f'pods "{name}" is forbidden: User cannot {request.method}')
        if name not in self.pods:
            return self._status(404, f'pods "{name}" not found')
        current = self.pods[name]
        if request.method == "GET" and not sub:
            return _answer(200, current)
        if request.method == "PATCH" and not sub:
            if request.headers["content-type"] != "application/merge-patch+json":
                return self._status(415, "the body of the request was in an unknown format")
            labels = json.loads(request.content)["metadata"]["labels"]
            current["metadata"].setdefault("labels", {}).update(labels)
            return _answer(200, current)
        if request.method == "PATCH" and sub == "resize":
            if request.headers["content-type"] != "application/strategic-merge-patch+json":
                return self._status(415, "the body of the request was in an unknown format")
            patch = json.loads(request.content)["spec"]["containers"][0]
            container = current["spec"]["containers"][0]
            container["resources"] = {**container["resources"], **patch["resources"]}
            return _answer(200, current)
        return self._status(405, "method not allowed")


def kube(api: FakeApi, sa_dir: Path, token: str = "token-1", pods: tuple[str, ...] = ()) -> Kube:
    """A client of ``api``, with a service-account directory holding ``token``."""
    sa_dir.mkdir(parents=True, exist_ok=True)
    (sa_dir / "token").write_text(token, encoding="utf-8")
    (sa_dir / "namespace").write_text(NAMESPACE, encoding="utf-8")
    return Kube("https://kube.test", NAMESPACE, sa_dir, send=api.send, pods=pods)
