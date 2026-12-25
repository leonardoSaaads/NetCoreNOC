"""The broker's token on the proxy's host: read at each use, replaced without a restart (ADR #562).

It lives alone in a file only the proxy's user can read. The file is read when a batch is about to
be sent, so a missing, wrong or replaced token never stops the proxy: the traps wait on its disk,
the cause is said in words, and the next token is used within a second of being saved.
"""

from __future__ import annotations

import os
import re
import subprocess  # nosec B404 - icacls on Windows alone
import sys
from pathlib import Path

__all__ = ["TokenError", "clean_token", "read_token", "save_token", "stamp"]

_TOKEN = re.compile(r"ncp_[A-Za-z0-9_-]{16,}")


class TokenError(ConnectionError):
    """No token the proxy can send yet. A `ConnectionError`: the batch waits and goes again."""


def clean_token(text: str) -> str:
    """What was pasted, as a token — or a `TokenError` naming what it is instead."""
    text = text.strip().strip("'\"").strip()
    if _TOKEN.fullmatch(text):
        return text
    if text.startswith("ncp_"):
        raise TokenError("this is an example, or part of a token, not the broker's token")
    raise TokenError(
        "it holds no token yet" if not text else "this is not a proxy token (it starts with ncp_)"
    )


def read_token(path: Path) -> str:
    """The broker's token from its file, refused when other users could read it (POSIX)."""
    where = "paste it with: netcorenoc-proxy token (NetCoreNOC → the broker → New token)"
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise TokenError(f"no token in {path} — {where}") from exc
    except PermissionError as exc:
        raise TokenError(
            f"{path}: this user cannot read it — give the file to the proxy's user "
            "(in the container image: sudo chown 10162 on the host's file)"
        ) from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise TokenError(f"{path}: {exc}") from exc
    if sys.platform != "win32" and path.stat().st_mode & 0o077:
        raise TokenError(f"{path}: other users can read it — run: chmod 600 {path}")
    try:
        return clean_token(text)
    except TokenError as exc:
        raise TokenError(f"{path}: {exc} — {where}") from None


def save_token(path: Path, text: str, like: Path) -> None:
    """Replace the token durably and at once, readable by the proxy's user alone: the owner the
    file had, or `like`'s — the buffer's, which is the proxy's."""
    token = clean_token(text)
    path.parent.mkdir(mode=0o750, parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".new")
    temp.unlink(missing_ok=True)
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        if sys.platform == "win32":  # no modes there: SYSTEM and Administrators, by their SIDs
            subprocess.run(  # nosec B603 B607 - fixed arguments, a path this program made
                [
                    *("icacls", str(temp), "/inheritance:r", "/grant:r"),
                    *("*S-1-5-18:(R)", "*S-1-5-32-544:(F)"),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
            )
        os.write(fd, token.encode("ascii") + b"\n")
        if sys.platform != "win32" and os.geteuid() == 0:
            owner = path if path.exists() else like
            if owner.exists():
                os.fchown(fd, owner.stat().st_uid, owner.stat().st_gid)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(temp, path)


def stamp(path: Path) -> tuple[int, int, int] | None:
    """What changes when a small file is replaced or rewritten; None: there is none to read."""
    try:
        info = path.stat()
    except OSError:
        return None
    return info.st_mtime_ns, info.st_ino, info.st_mode
