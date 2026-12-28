"""A database URL's password, kept out of what is logged, shown or put on a command line.

Split out of `settings.py` at the 400-line module guard (ADR #542); `settings` re-exports both
functions by identity, so every caller's import is unchanged.
"""

from __future__ import annotations

from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit, urlunsplit

__all__ = ["redact_url", "split_password", "with_setting"]


def _without_query_password(query: str) -> tuple[str, str | None]:
    """``query`` without a ``password=`` parameter (libpq and the driver both accept one), and its
    value. Untouched, byte for byte, when there is none."""
    pairs = parse_qsl(query, keep_blank_values=True)
    found = [value for key, value in pairs if key == "password"]
    if not found:
        return query, None
    kept = [(key, value) for key, value in pairs if key != "password"]
    return urlencode(kept, quote_via=quote), found[-1]  # libpq reads a "+" as a plus


def split_password(url: str) -> tuple[str, str | None]:
    """``(url_without_password, password)``: for a child process that takes the password in its
    environment (``PGPASSWORD``) rather than on a command line ``ps`` can read. Either place a
    URL may carry it — before the host, or as ``?password=`` — is emptied."""
    parts = urlsplit(url)
    query, from_query = _without_query_password(parts.query)
    password = unquote(parts.password) if parts.password is not None else from_query
    if password is None:
        return url, None
    host = parts.netloc.rsplit("@", 1)[-1]
    user = f"{parts.username}@" if parts.username else ""
    return urlunsplit((parts.scheme, f"{user}{host}", parts.path, query, parts.fragment)), password


def with_setting(url: str, name: str, value: str) -> str:
    """``url`` opening its session with ``name`` set: what a client tool of PostgreSQL's reads as
    ``options``, beside any it already carries."""
    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True)
    said = [v for k, v in query if k == "options"]
    kept = [(k, v) for k, v in query if k != "options"]
    kept.append(("options", " ".join([*said, f"-c {name}={value}"])))
    # `quote`, not `quote_plus`: libpq reads a "+" as a plus.
    return urlunsplit(parts._replace(query=urlencode(kept, quote_via=quote)))


def redact_url(url: str) -> str:
    """A database URL fit for a log line or a settings screen: the password replaced by ***."""
    parts = urlsplit(url)
    query, from_query = _without_query_password(parts.query)
    if parts.password is None and from_query is None:
        return url
    host = parts.netloc.rsplit("@", 1)[-1]
    user = f"{parts.username}@" if parts.username else ""
    user = f"{parts.username}:***@" if parts.password is not None else user
    query = "&".join(filter(None, [query, "password=***" if from_query is not None else ""]))
    return urlunsplit((parts.scheme, f"{user}{host}", parts.path, query, parts.fragment))
