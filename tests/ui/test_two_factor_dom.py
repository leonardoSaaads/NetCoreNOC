"""Signing in, in two steps, as the console draws it (ADR #482)."""

from __future__ import annotations

from netcorenoc.crosscutting.identity import totp, twostep

import authutil
import domdriver
from domdriver import dom_test

CHALLENGE = "c" * 43
ME = {
    "user": "adm",
    "user_id": 2,
    "role": "admin",
    "capabilities": ["stats.read", "self.read"],
    "scope": {"scoped": False, "ne_count": None},
    "password_policy": {"min": 12, "max": 128, "rule": "length"},
    "two_factor": {"enrolled": True, "enrolled_at": 0, "last_used_at": 0, "recovery_left": 10},
}


OPTIONS = {"/api/login/options": {"recovery": False}}
SIGNED_OUT = {"GET /api/me": {"status": 401, "json": {"detail": "sign in"}}}


@dom_test
def test_the_first_sign_in_asks_one_thing_at_a_time_in_one_card() -> None:
    codes = totp.new_recovery_codes()
    step = twostep.Begun(
        "enroll", CHALLENGE, "adm", secret=authutil.TOTP_SECRET, recovery_codes=codes
    ).response()
    routes = {
        **OPTIONS,
        **SIGNED_OUT,
        "POST /api/login": {"must_change_password": False, **step},
        "POST /api/login/code": {
            "status": 401,
            "json": {"detail": "That code is not right. 4 more tries."},
        },
    }
    accepted = {
        "user": "adm",
        "role": "admin",
        "must_change_password": False,
        "second_factor": "enrolled",
    }
    result = domdriver.run_scenario(
        "twoStep",
        {
            "routes": routes,
            "username": "adm",
            "password": authutil.PW,
            "wrong": "000000",
            "accepted": accepted,
            "code": authutil.OTP,
            "me": ME,
        },
    )
    assert result["enrol"] and result["cards"] == 1, "one card, whatever it asks for"
    assert result["passwordGone"], "the password was accepted; it is not asked for or shown again"
    assert result["stages"] == ["Scan", "Recovery", "Code"]
    assert result["qrPaths"] == 1, "the QR code is one inline path, never an image"
    assert "Scan with your phone" in result["scan"]
    assert "Keep your recovery codes" not in result["scan"], "one thing at a time"
    assert authutil.TOTP_SECRET not in result["scan"], "the key is folded until asked for"
    assert result["listed"] == 0, "the recovery codes are not on the screen until asked for"
    assert not any(c in result["keep"] for c in codes) and "codes, hidden." in result["keep"]
    assert result["lockedUntilKept"] and result["held"], "no code before the codes are kept"
    assert not any(c in result["masked"] for c in codes), "asked once: their shape, in dots"
    assert "•••••-•••••" in result["masked"]
    assert "Anyone who can see your screen" in result["masked"]
    assert all(c in result["shown"] for c in codes), "asked twice: the codes"
    assert not result["lockedOnceShown"], "on the screen, they can be written down"
    assert result["refused"] == "That code is not right. 4 more tries.", (
        "a wrong code is the server's sentence, not 'your session has ended'"
    )
    code = {"path": "/api/login/code"}
    assert result["posts"] == [
        {"path": "/api/login", "body": {"username": "adm", "password": authutil.PW}},
        {**code, "body": {"challenge": CHALLENGE, "code": "000000"}},
        {**code, "body": {"challenge": CHALLENGE, "code": authutil.OTP}},
    ]
    assert result["signedIn"], "the right code opened the console"


@dom_test
def test_the_forced_change_does_not_ask_again_for_what_was_just_accepted() -> None:
    policy = {"min": 12, "max": 128, "rule": "length"}
    result = domdriver.run_scenario(
        "forcedChange",
        {
            "routes": {
                **OPTIONS,
                **SIGNED_OUT,
                "POST /api/login": {
                    "must_change_password": True,
                    "password_policy": policy,
                    "recovery_email": "required",
                },
            },
            "username": "admin",
            "password": authutil.PW,
            "next": "correct horse battery",
            "email": "adm@example.com",
        },
    )
    assert not result["asksAgain"], "the username and the one-time password were just accepted"
    assert result["who"] == "adminNot you?", "and the card says whose password this is"
    assert result["fields"] == [True, True, True]
    first = {"username": "admin", "password": authutil.PW}
    change = {"new_password": "correct horse battery", "email": "adm@example.com"}
    assert result["posts"] == [first, {**first, **change}]
