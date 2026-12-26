"""Single sign-on, as the console draws it (ADRs #570-#574).

What a browser alone can show — the provider's own pages, the cookies of a cross-site return — was
driven against a real Keycloak; here is what the screens do with each answer of the server's.
"""

from __future__ import annotations

from typing import Any

from netcorenoc.crosscutting import rbac
from netcorenoc.crosscutting.sso import config
from netcorenoc.crosscutting.sso.rules import GroupRule

import domdriver
from domdriver import dom_test

THERE = "https://id.example/auth?state=1"
SIGNED_OUT = {"GET /api/me": {"status": 401, "json": {"detail": "sign in"}}}


def _card(passwords: str = "everyone") -> dict[str, Any]:
    offered = {"recovery": True, "sso": {"name": "Keycloak", "passwords": passwords}}
    return {
        "/api/login/options": offered,
        **SIGNED_OUT,
        "POST /api/login/sso": {"url": THERE},
    }


def _sign_in(**params: Any) -> dict[str, Any]:
    return domdriver.run_scenario("ssoSignIn", {"routes": _card(), **params})


# -- the sign-in card ------------------------------------------------------------------------------


@dom_test
def test_the_provider_is_the_first_way_in_and_a_password_the_second() -> None:
    shown = _sign_in(press="Sign in with a password")
    assert "Sign in with Keycloak" in shown["card"] and "Sign in with a password" in shown["card"]
    assert shown["fields"], "the password form is one press away"
    assert "Forgot" in shown["after"]


@dom_test
def test_leaving_for_the_provider_remembers_the_screen_a_link_opened() -> None:
    left = _sign_in(press="Sign in with Keycloak", hash="#/noc/cases/41")
    assert left["left"] == [THERE]
    assert left["posts"] == [{"path": "/api/login/sso", "body": {"again": False}}]
    assert "ncn_return=%23%2Fnoc%2Fcases%2F41" in left["remembered"]
    # Someone signed out in this browser: whoever is next is asked who they are.
    after = _sign_in(press="Sign in with Keycloak", cookies={"ncn_signed_out": "1"})
    assert after["posts"][0]["body"] == {"again": True}


@dom_test
def test_a_refusal_is_a_sentence_and_leaves_the_address_bar() -> None:
    said = _sign_in(hash="#/sso/no-access")
    assert said["refusal"].startswith("You are signed in there, but none of your groups")
    assert said["hash"] == ""
    # A code this console does not know is never printed: it came from an address.
    unknown = _sign_in(hash="#/sso/pay-me-now")
    assert "pay-me-now" not in unknown["card"] and "something is wrong" in unknown["refusal"]


@dom_test
def test_a_provider_that_is_down_is_said_on_the_card() -> None:
    down = {"POST /api/login/sso": {"status": 502, "json": {"detail": "id.example is silent"}}}
    shown = _sign_in(press="Sign in with Keycloak", routes=_card() | down)
    assert shown["left"] == [] and shown["refusal"]
    assert "Sign in with Keycloak" in shown["after"], "and the button is there to press again"


@dom_test
def test_a_password_is_called_an_emergency_where_it_is_one() -> None:
    shown = _sign_in(press="Emergency access", routes=_card("emergency"))
    assert "Sign in with a password" not in shown["card"]
    assert "Every admin is told" in shown["after"]


# -- Settings → Single sign-on ---------------------------------------------------------------------

SAID = {
    "username": "ana",
    "name": "Ana Souza",
    "email": None,
    "groups": ["noc-admins"],
    "second_factor": "amr:otp",
    "confirms": True,
    "role": "admin",
}


def _settings_routes(through: str | None = None) -> dict[str, Any]:
    kept = config.SsoConfig(
        name="Keycloak",
        issuer="https://id.example",
        client_id="old",
        client_secret="hush",
        public_url="https://noc.example",
        rules=(GroupRule("noc-admins", "admin"),),
    )
    shown = {
        **config.public_view(kept),
        "emergency": {"username": "admin", "ready": True, "used_at": None},
        "people": 0,
        "without_access": 0,
        "pushed_groups": [],
        "seen_groups": [],
    }
    me = {
        "user": "adm",
        "user_id": 2,
        "role": "admin",
        "capabilities": sorted(rbac.PERMISSIONS),
        "scope": {"scoped": False, "ne_count": None},
        "password_policy": {"min": 12, "max": 128, "rule": "length"},
        "two_factor": {"enrolled": True, "recovery_left": 10},
        "sso": through,
    }
    return {
        "GET /api/me": me,
        "GET /api/sso": shown,
        "GET /api/config": {},
        "POST /api/sso/test": {"url": THERE, "flow": "flow-test"},
        "POST /api/me/sso/confirm": {"url": THERE, "flow": "flow-confirm"},
        "POST /api/sso": {"people_moved": {"changed": [], "lost": []}},
    }


def _drive(through: str | None, outcomes: list[dict[str, Any]], at: int = -1) -> dict[str, Any]:
    # Wrapped: the harness reads a bare `status` as the HTTP one.
    answers = [{"status": 200, "json": outcome} for outcome in outcomes]
    params = {"clientId": "new", "outcomes": answers, "confirmAt": at}
    return domdriver.run_scenario("ssoSettings", {"routes": _settings_routes(through), **params})


@dom_test
def test_a_connection_is_switched_on_only_after_a_sign_in_with_it() -> None:
    done = _drive(None, [{"status": "waiting"}, {"status": "ok", "said": SAID}])
    assert done["lines"][0] == "https://noc.example/api/login/sso/callback"
    assert done["lockedUntilTested"], "what was typed was never tried"
    assert "Finish in the window that opened" in done["waiting"]
    assert "Signed in as ana (Ana Souza)" in done["report"] and "admin" in done["report"]
    # The window is led to the provider with no way back to this page, and closed by the end.
    assert done["opened"] == [{"url": THERE, "opener": None, "closed": True}]
    tried = done["posts"][0]
    assert tried["path"] == "/api/sso/test" and tried["body"]["client_id"] == "new"
    assert tried["body"]["client_secret"] is None, "a kept secret is not asked for, nor sent"


@dom_test
def test_an_account_of_the_provider_confirms_there_and_sends_that_sign_in() -> None:
    outcomes: list[dict[str, Any]] = [{"status": "ok", "said": SAID}, {"status": "ok"}]
    done = _drive("Keycloak", outcomes, at=1)
    assert "sign in with Keycloak again" in done["asked"] and "Password" not in done["asked"]
    saved = next(p for p in done["posts"] if p["path"] == "/api/sso")
    assert saved["body"]["stepup"] == {"sso": "flow-confirm"}
    assert saved["body"]["tested"] == "flow-test" and saved["body"]["enabled"] is True
    assert [w["closed"] for w in done["opened"]] == [True, True]


@dom_test
def test_a_refused_test_says_why_and_proves_nothing() -> None:
    why = {"status": "refused", "code": "provider", "detail": "the provider refused the code"}
    done = _drive(None, [why])
    assert done["refused"] == "the provider refused the code" and done["report"] is None
