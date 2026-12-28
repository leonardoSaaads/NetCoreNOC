"""One reading of one device, with whichever of the broker's accesses it answers to (ADR #612).

A **job** says what to read of which device: ``{"id", "ip", "get", "walk", "use"}``, where ``use``
names the accesses that are for that address, the most particular first. The appliance carries jobs
out where it reaches the devices, and hands them to the broker's proxy where it does not; both run
this module, so a device is read the same way from either side.

A network with two communities is ordinary: when a device does not answer to the first access the
next is tried, and the one it answered to is tried first from then on.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Any

from netcorenoc.ingest.wire import snmpread
from netcorenoc.ingest.wire.snmpread import Access, SnmpError, Values

__all__ = ["CONCURRENCY", "Login", "Reading", "carry_out", "carry_out_all", "packed", "unpacked"]

log = logging.getLogger("netcorenoc")

#: Devices read at once. Each waits on the network almost all of its time.
CONCURRENCY = 16
#: The accesses tried on a device that answers to none.
TRIES = 4

Read = Callable[..., Values]


@dataclass(frozen=True)
class Login:
    """An access and the port it is for."""

    port: int
    access: Access


@dataclass(frozen=True)
class Reading:
    """What came of a job: its objects, and the access that brought them; or why nothing did."""

    values: Values
    by: str = ""
    error: str = ""


def carry_out(
    job: Mapping[str, Any], logins: Mapping[str, Login], read: Read, known: dict[str, str]
) -> Reading:
    """Read one device. ``known``: the access each address answered to last."""
    ip = str(job["ip"])
    usable = [ref for ref in job["use"] if ref in logins]
    usable.sort(key=lambda ref: ref != known.get(ip))  # stable: the rest stay in their order
    error = "no access for it"
    for ref in usable[:TRIES]:
        login = logins[ref]
        try:
            values = read(
                ip, login.port, login.access, get=job.get("get", ()), walk=job.get("walk", ())
            )
        except SnmpError as exc:
            error = str(exc)
            continue
        except Exception as exc:  # what a device answers is no reason to stop the rest
            log.warning("reading %s: %s", ip, type(exc).__name__)
            error = f"not understood ({type(exc).__name__})"
            continue
        known[ip] = ref
        return Reading(values, ref)
    known.pop(ip, None)
    return Reading({}, error=error)


def carry_out_all(
    jobs: Iterable[Mapping[str, Any]],
    logins: Mapping[str, Login],
    read: Read,
    known: dict[str, str],
    done: Callable[[str, Reading], None],
) -> None:
    """Every job, several at a time; ``done`` hears of each as it ends, in this thread."""
    with ThreadPoolExecutor(CONCURRENCY, thread_name_prefix="reading") as pool:
        waiting = {pool.submit(carry_out, job, logins, read, known): str(job["id"]) for job in jobs}
        for future in as_completed(waiting):
            done(waiting[future], future.result())


# -- between a proxy and the appliance ------------------------------------------------------------


def packed(reading: Reading) -> dict[str, Any]:
    """As JSON carries it: octets in hexadecimal, inside a list to tell them from an identifier."""
    if reading.error:
        return {"error": reading.error}
    values = {k: [v.hex()] if isinstance(v, bytes) else v for k, v in reading.values.items()}
    return {"by": reading.by, "values": values}


def unpacked(document: Any) -> Reading:
    """What :func:`packed` made, checked: it comes from another host. ``ValueError`` when it is not
    that."""
    if not isinstance(document, dict):
        raise ValueError("a reading is an object")
    if "error" in document:
        return Reading({}, error=str(document["error"])[:200])
    said = document.get("values")
    if not isinstance(said, dict) or len(said) > snmpread.MAX_OBJECTS:
        raise ValueError("a reading has at most that many objects")
    values: Values = {}
    for oid, value in said.items():
        if isinstance(value, list) and len(value) == 1:
            values[oid] = bytes.fromhex(str(value[0]))
        elif isinstance(value, (int, str)) and not isinstance(value, bool):
            values[oid] = value
        else:
            raise ValueError("a value is a number, an identifier or octets")
    return Reading(values, by=str(document.get("by", ""))[:40])
