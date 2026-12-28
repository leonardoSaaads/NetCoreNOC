"""A customer's NetBox, simulated: what its API answers to a read, field by field (ADR #608).

The shapes are NetBox 4.7's own (`dcim/api/serializers_`, `circuits/api/serializers_`): a list is
``{count, next, previous, results}``, the next page is a whole address, an interface knows the far
end of its cable as ``connected_endpoints`` and a circuit's termination as ``link_peers``.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

HOST, TOKEN = "netbox.acme.example", "nbt_abcdef012345.0123456789"
Reply = tuple[int, Any, dict[str, str]]


class NetBox:
    def __init__(self) -> None:
        #: name → (address, tenant); what the console calls a device and what NetBox does.
        self.devices: dict[str, tuple[str, str]] = {}
        #: ((device, port), (device, port))
        self.cables: list[tuple[tuple[str, str], tuple[str, str]]] = []
        #: cid → its two ends, each (device, port), and its status.
        self.circuits: dict[str, tuple[list[tuple[str, str]], str]] = {}
        self.page = 2
        #: What the next pages' addresses say they are: a NetBox behind a proxy may say another.
        self.says = f"https://{HOST}"
        self.asked: list[str] = []

    def _nested(self, name: str) -> dict[str, Any]:
        number = 100 + list(self.devices).index(name)
        return {"id": number, "url": f"{self.says}/api/dcim/devices/{number}/", "display": name}

    def _device(self, name: str) -> dict[str, Any]:
        address, tenant = self.devices[name]
        ip = {"id": 1, "address": f"{address}/24", "display": f"{address}/24"} if address else None
        return {**self._nested(name), "name": name, "primary_ip4": ip, "primary_ip6": None,
                "tenant": {"slug": tenant}}  # fmt: skip

    def _interface(self, here: tuple[str, str], there: tuple[str, str]) -> dict[str, Any]:
        far = {"id": 9, "device": self._nested(there[0]), "name": there[1], "_occupied": True}
        return {
            "device": self._nested(here[0]),
            "name": here[1],
            "connected_endpoints": [far],
            "connected_endpoints_type": "dcim.interface",
            "tenant": self.devices[here[0]][1],
        }

    def _lists(self, what: str) -> list[dict[str, Any]]:
        if what == "dcim/devices":
            return [self._device(name) for name in self.devices]
        if what == "dcim/interfaces":
            return [self._interface(*pair) for a, z in self.cables for pair in ((a, z), (z, a))]
        numbers = {cid: 500 + i for i, cid in enumerate(self.circuits)}
        if what == "circuits/circuits":
            return [
                {
                    "id": numbers[cid],
                    "cid": cid,
                    "provider": {"display": "Own fibre"},
                    "type": {"display": "MPLS"},
                    "status": {"value": status.lower(), "label": status},
                    "tenant": None,
                    "install_date": "2026-01-02",
                    "termination_date": None,
                    "termination_a": {"termination": {"display": "São Paulo"}},
                    "termination_z": None,
                }
                for cid, (_ends, status) in self.circuits.items()
            ]
        return [
            {
                "circuit": {"id": numbers[cid], "cid": cid},
                "term_side": "AZ"[i],
                "link_peers": [{"id": 7, "device": self._nested(end[0]), "name": end[1]}],
                "link_peers_type": "dcim.interface",
            }
            for cid, (ends, _status) in self.circuits.items()
            for i, end in enumerate(ends)
        ]

    def answer(self, method: str, host: str, rest: str, headers: dict[str, str]) -> Reply | None:
        if host != HOST:
            return None
        assert method == "GET"
        if headers.get("Authorization") != f"Bearer {TOKEN}":
            return 403, {"detail": "Invalid v2 token"}, {}
        parts = urlsplit(rest)
        self.asked.append(rest)
        what = parts.path.removeprefix("api/").rstrip("/")
        if what == "status":
            return 200, {"netbox-version": "4.7.8"}, {}
        query = {k: v[0] for k, v in parse_qs(parts.query).items()}
        rows = self._lists(what)
        if "tenant" in query and what == "dcim/devices":
            rows = [r for r in rows if r["tenant"]["slug"] == query["tenant"]]
        start = int(query.get("offset", 0))
        after = None
        if start + self.page < len(rows):
            more = urlencode({**query, "offset": start + self.page})
            after = f"{self.says}/api/{what}/?{more}"
        page = rows[start : start + self.page]
        return 200, {"count": len(rows), "next": after, "previous": None, "results": page}, {}
