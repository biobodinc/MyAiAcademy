# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""Losing a password and getting back in.

The happy path is one test. The rest of this file is about the ways a reset link could be
worth more than it should be: used twice, used late, used after the address moved on, used to
set a first password on an account that never had one, or used as a mail cannon pointed at
somebody else's inbox. Each of those is a way for this endpoint to become the weakest thing
on the server, since what it hands out is a credential.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from myai_server.email import ConsoleEmailSender
from myai_server.models import Account, AuditEvent, PasswordReset
from myai_server.services import AccountService

from .conftest import PASSWORD

NEW_PASSWORD = "an entirely different long password"


def forgot(client, email="owner@example.com"):
    return client.post("/api/accounts/forgot-password", json={"email": email})


def reset(client, token, password=NEW_PASSWORD):
    return client.post(
        "/api/accounts/reset-password", json={"token": token, "new_password": password}
    )


def sign_in(client, password, email="owner@example.com"):
    return client.post("/api/accounts/sign-in", json={"email": email, "password": password})


# --- the path someone actually takes ----------------------------------------------------------


def test_a_forgotten_password_can_be_replaced(client, account, mailbox):
    assert forgot(client).status_code == 202
    assert mailbox.outbox[-1].to == "owner@example.com"
    assert mailbox.last_link.startswith("https://example.com/reset-password?token=")

    response = reset(client, mailbox.last_token)

    assert response.status_code == 200
    assert sign_in(client, NEW_PASSWORD).status_code == 200
    assert sign_in(client, PASSWORD).status_code == 401


def test_the_reset_signs_you_in(client, account, mailbox):
    """Having just proved you can read the account's mail and set its password, you are in."""
    forgot(client)
    token = reset(client, mailbox.last_token).json()["token"]

    me = client.get("/api/accounts/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "owner@example.com"


def test_a_reset_ends_every_session_that_existed_before_it(client, account, auth, mailbox):
    """The reason to reset is usually that a session is not yours. It has to actually end."""
    assert client.get("/api/accounts/me", headers=auth).status_code == 200

    forgot(client)
    reset(client, mailbox.last_token)

    assert client.get("/api/accounts/me", headers=auth).status_code == 401


def test_a_reset_confirms_the_address_it_was_sent_to(client, mailbox):
    """Following a link sent to an inbox is the same proof the verification mail asks for."""
    signed_up = client.post(
        "/api/accounts/sign-up", json={"email": "unverified@example.com", "password": PASSWORD}
    ).json()
    assert signed_up["account"]["email_verified"] is False

    forgot(client, "unverified@example.com")
    response = reset(client, mailbox.last_token)

    assert response.json()["account"]["email_verified"] is True


def test_a_reset_is_recorded(client, account, auth, mailbox):
    forgot(client)
    token = reset(client, mailbox.last_token).json()["token"]

    events = client.get(
        "/api/accounts/activity", headers={"Authorization": f"Bearer {token}"}
    ).json()
    kinds = [event["event_type"] for event in events]
    assert "password_reset" in kinds
    assert "password_reset_requested" in kinds


# --- what the endpoint refuses to tell you ----------------------------------------------------


def test_an_unknown_address_gets_the_same_answer_and_no_mail(client, account, mailbox):
    """Otherwise this is a way to test a list of addresses against the account database."""
    known = forgot(client, "owner@example.com")
    before = len(mailbox.outbox)
    unknown = forgot(client, "nobody@example.com")

    assert unknown.status_code == known.status_code
    assert unknown.json() == known.json()
    assert len(mailbox.outbox) == before


def test_a_throttled_request_gets_the_same_answer_too(client, account, mailbox):
    """A second ask inside the window sends nothing, and says exactly what the first said."""
    first = forgot(client)
    sent_after_first = len(mailbox.outbox)
    second = forgot(client)

    assert second.json() == first.json()
    assert len(mailbox.outbox) == sent_after_first


def test_the_reset_token_is_never_in_a_response(client, account, mailbox):
    """It is a bearer secret. The inbox is the only place it is allowed to appear."""
    response = forgot(client)
    assert mailbox.last_token not in response.text


# --- spending a link more than once, or too late ----------------------------------------------


def test_a_reset_link_works_once(client, account, mailbox):
    token = mailbox.last_token  # not a reset token yet — the sign-up verification one
    forgot(client)
    reset_token = mailbox.last_token
    assert reset_token != token

    assert reset(client, reset_token).status_code == 200
    assert reset(client, reset_token, "yet another long password here").status_code == 400
    # The second attempt changed nothing.
    assert sign_in(client, NEW_PASSWORD).status_code == 200


def test_using_one_link_spends_the_others(client, account, mailbox, session_factory):
    """Two links in the same inbox must not mean two chances for whoever else can read it."""
    forgot(client)
    first = mailbox.last_token
    _expire_throttle(session_factory, "owner@example.com")
    forgot(client)
    second = mailbox.last_token
    assert first != second

    assert reset(client, second).status_code == 200
    assert reset(client, first, "a third long password entirely").status_code == 400


def test_an_expired_link_is_refused(client, account, mailbox, session_factory):
    forgot(client)
    token = mailbox.last_token
    with session_factory() as db:
        row = db.query(PasswordReset).one()
        row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()

    assert reset(client, token).status_code == 400
    assert sign_in(client, PASSWORD).status_code == 200


def test_a_nonsense_token_is_refused(client, account):
    assert reset(client, "not-a-token-at-all").status_code == 400


def test_a_password_below_the_minimum_is_refused(client, account, mailbox):
    forgot(client)
    assert reset(client, mailbox.last_token, "short").status_code == 422
    # And the link is still good, because nothing was spent.
    assert reset(client, mailbox.last_token).status_code == 200


# --- accounts with no password to reset -------------------------------------------------------


def test_an_oauth_only_account_is_told_to_use_its_provider(client, mailbox, session_factory):
    """A link must not be able to *set* a first password on an account protected by Google.

    Letting it would turn an account behind a provider's own sign-in — two-factor prompt
    included — into one that anybody holding the inbox can open.
    """
    with session_factory() as db:
        db.add(
            Account(
                account_id="1234567890123456",
                email="google@example.com",
                password_hash=None,
                oauth_provider="google",
                oauth_id="g-1",
            )
        )
        db.commit()

    assert forgot(client, "google@example.com").status_code == 202

    body = mailbox.outbox[-1].body
    assert "Google" in body
    assert "reset-password?token=" not in body
    with session_factory() as db:
        assert db.query(PasswordReset).count() == 0


# --- the address moving on under a live link --------------------------------------------------


def test_a_link_issued_for_an_old_address_proves_nothing(in_memory_db):
    """Proving control of an address the account no longer uses is not proof of anything.

    Driven through the service rather than over HTTP because there is no endpoint that
    changes an address yet; the guard exists so that adding one cannot quietly create a
    takeover path.
    """
    service = AccountService(in_memory_db)
    account, _ = service.sign_up("before@example.com", PASSWORD)
    token = service.create_password_reset(account.account_id, "before@example.com")
    assert token is not None

    account.email = "after@example.com"
    in_memory_db.flush()

    assert service.reset_password(token, NEW_PASSWORD) is None


# --- when the server cannot send mail ---------------------------------------------------------


def test_a_server_with_no_mail_provider_says_so(engine):
    """It is a property of the server, not of the address, so saying it leaks nothing — and a
    silent 'a link is on its way' from a server that cannot send one is just a lie."""
    from fastapi.testclient import TestClient

    from myai_server.app import create_app
    from myai_server.config import ServerSettings

    with TestClient(
        create_app(
            ServerSettings(base_url="https://example.com"),
            engine=engine,
            email=ConsoleEmailSender(),
        )
    ) as client:
        client.post(
            "/api/accounts/sign-up", json={"email": "owner@example.com", "password": PASSWORD}
        )
        response = forgot(client)

    assert response.status_code == 202
    assert "written to the server log" in response.json()["detail"]


def _expire_throttle(session_factory, email: str) -> None:
    """Age every outstanding reset for an address past the resend window."""
    with session_factory() as db:
        account = db.query(Account).filter_by(email=email).one()
        rows = db.query(PasswordReset).filter_by(account_id=account.account_id).all()
        for row in rows:
            row.created_at = datetime.now(UTC) - timedelta(hours=1)
        db.commit()


def test_the_throttle_only_delays(client, account, mailbox, session_factory):
    forgot(client)
    sent = len(mailbox.outbox)
    assert forgot(client).status_code == 202
    assert len(mailbox.outbox) == sent  # throttled

    _expire_throttle(session_factory, "owner@example.com")

    assert forgot(client).status_code == 202
    assert len(mailbox.outbox) == sent + 1
    assert reset(client, mailbox.last_token).status_code == 200


def test_a_request_for_an_unknown_address_writes_no_audit_event(client, account, session_factory):
    """There is no account to attribute it to, and inventing one would mean a table that
    grows with every probe."""
    forgot(client, "nobody@example.com")
    with session_factory() as db:
        assert db.query(AuditEvent).filter_by(event_type="password_reset_requested").count() == 0
