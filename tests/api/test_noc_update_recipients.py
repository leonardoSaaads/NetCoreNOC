"""The customer update goes to the customer, never to the carrier (ADR #521).

In the CaboHOC lab the case's last message was the agent's ticket to Zayo; the update's draft took
"whoever the last message went to", and the agent's answer to the customer reached Zayo.
"""

from __future__ import annotations

from netcorenoc.engine.noc import custmail

PARTIES = {
    "customer": {"noc-oncall@cabohoc.example"},
    "provider": {"repairs@zayo.example", "midwest-noc@zayo.example"},
}


def test_the_customers_own_recipients_come_first() -> None:
    settings = {"recipients": "ops@cabohoc.example", "cc": "olivia@cabohoc.example"}
    got = custmail.update_recipients(
        ["repairs@zayo.example"], [], "Re: ticket", settings, PARTIES, "the case's tag and title"
    )
    assert got == (["ops@cabohoc.example"], ["olivia@cabohoc.example"], "the case's tag and title")


def test_a_carrier_is_never_the_customer_updates_recipient() -> None:
    got = custmail.update_recipients(
        ["repairs@zayo.example"], ["midwest-noc@zayo.example"], "Re: ticket", None, PARTIES, "fresh"
    )
    assert got == (["noc-oncall@cabohoc.example"], [], "fresh"), "its own people instead"


def test_the_last_thread_with_the_customer_is_kept() -> None:
    got = custmail.update_recipients(
        ["ops@cabohoc.example"], ["repairs@zayo.example"], "Re: outage", None, PARTIES, "fresh"
    )
    assert got == (["ops@cabohoc.example"], [], "Re: outage"), "the carrier dropped from Cc"


def test_a_carriers_email_is_named_as_the_carriers() -> None:
    assert custmail.sender_label(("Zayo", "provider")) == "Zayo, the carrier"
    assert custmail.sender_label(("Nokia", "vendor")) == "Nokia, the vendor"
    assert custmail.sender_label(("CaboHOC", "customer")) == "the customer"
    assert custmail.sender_label(None) == "the customer"
