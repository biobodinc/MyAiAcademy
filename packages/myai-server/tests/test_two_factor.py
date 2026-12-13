# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""The second factor, and the ways it could fail to be one.

The happy path is two tests. Everything else here is about the claim the feature makes —
that a correct password alone does not get you in — and the ways that claim could quietly
stop being true: a challenge that doubles as a session, a code that can be guessed because
nothing counts the guesses, a code that outlives its window, one that works twice, a mail
failure that falls back to letting the password through, a recovery code that survives being
spent. Each of those turns two-step sign-in into one step with extra steps.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

from myai_server import two_factor
from myai_server.models import Account, AuditEvent, RecoveryCode, TwoFactorChallenge

from .conftest import PASSWORD

EMAIL = "owner@example.com"


# --- helpers ----------------------------------------------------------------------------------


def verify_address(client, mailbox) -> None:
    """Spend the link from the sign-up mail. Two-factor is refused until this happens."""
    token = mailbox.last_token
    assert client.post("/api/accounts/verify-email", json={"token": token}).status_code == 200


def enable(client, auth):
    return client.post("/api/accounts/two-factor/enable", headers=auth)


def sign_in(client, password=PASSWORD, email=EMAIL):
    return client.post("/api/accounts/sign-in", json={"email": email, "password": password})


def verify(client, challenge, code):
    return client.post(
        "/api/accounts/two-factor/verify", json={"challenge": challenge, "code": code}
    )


def recover(client, challenge, code):
    return client.post(
        "/api/accounts/two-factor/recovery", json={"challenge": challenge, "recovery_code": code}
    )


def emailed_code(mailbox) -> str:
    match = re.search(r"\b(\d{6})\b", mailbox.outbox[-1].body)
    assert match, f"no six-digit code in: {mailbox.outbox[-1].body!r}"
    return match.group(1)


def protected(client, auth, mailbox) -> list[str]:
    """Turn two-factor on for the signed-up account. Returns the recovery codes."""
    verify_address(client, mailbox)
    response = enable(client, auth)
    assert response.status_code == 200, response.text
    return response.json()["codes"]


# --- the path someone actually takes ----------------------------------------------------------


def test_signing_in_takes_the_emailed_code(client, account, auth, mailbox):
    protected(client, auth, mailbox)

    first = sign_in(client)
    assert first.status_code == 200
    assert first.json()["status"] == "two_factor_required"
    challenge = first.json()["challenge"]

    second = verify(client, challenge, emailed_code(mailbox))

    assert second.status_code == 200
    token = second.json()["token"]
    me = client.get("/api/accounts/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["two_factor_enabled"] is True


def test_an_account_without_it_still_signs_in_in_one_step(client, account):
    """The feature is opt-in, and the old shape of the response is still the old shape."""
    response = sign_in(client)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "signed_in"
    assert body["account"]["two_factor_enabled"] is False
    me = client.get("/api/accounts/me", headers={"Authorization": f"Bearer {body['token']}"})
    assert me.status_code == 200


# --- the claim: a password alone is not enough ------------------------------------------------


def test_the_password_alone_hands_back_nothing_usable(client, account, auth, mailbox):
    """The whole feature in one assertion.

    The challenge is the only thing a correct password produces, so the test that matters is
    that it is not a session token. If this ever passes as a bearer token, two-step sign-in
    is decorative.
    """
    protected(client, auth, mailbox)

    body = sign_in(client).json()

    assert "token" not in body
    challenge = body["challenge"]
    me = client.get("/api/accounts/me", headers={"Authorization": f"Bearer {challenge}"})
    assert me.status_code == 401


def test_the_code_is_never_in_the_response(client, account, auth, mailbox):
    """A server that returns the code it just emailed has a second factor in name only."""
    protected(client, auth, mailbox)

    raw = sign_in(client).text

    assert emailed_code(mailbox) not in raw


def test_a_wrong_password_still_says_nothing_about_two_factor(client, account, auth, mailbox):
    protected(client, auth, mailbox)

    response = sign_in(client, password="not the password")

    assert response.status_code == 401
    assert "code" not in response.json()["detail"].lower()


# --- guessing ---------------------------------------------------------------------------------


def test_a_wrong_code_is_refused(client, account, auth, mailbox):
    protected(client, auth, mailbox)
    challenge = sign_in(client).json()["challenge"]

    response = verify(client, challenge, "000000")

    assert response.status_code == 401


def test_the_guesses_run_out(client, account, auth, mailbox):
    """Six digits is only safe because the attempts are capped. This is that cap."""
    protected(client, auth, mailbox)
    challenge = sign_in(client).json()["challenge"]
    code = emailed_code(mailbox)

    wrong = "111111" if code != "111111" else "222222"
    for _ in range(two_factor.MAX_ATTEMPTS):
        assert verify(client, challenge, wrong).status_code == 401

    # Even the right code cannot revive it.
    assert verify(client, challenge, code).status_code == 401


def test_a_wrong_recovery_code_spends_an_attempt(client, account, auth, mailbox):
    """Otherwise the recovery endpoint is an unmetered way at the same challenge."""
    codes = protected(client, auth, mailbox)
    challenge = sign_in(client).json()["challenge"]

    for _ in range(two_factor.MAX_ATTEMPTS):
        assert recover(client, challenge, "ZZZZ-ZZZZ-ZZZZ").status_code == 401

    assert recover(client, challenge, codes[0]).status_code == 401


# --- the window -------------------------------------------------------------------------------


def test_an_expired_challenge_is_refused(client, account, auth, mailbox, session_factory):
    protected(client, auth, mailbox)
    challenge = sign_in(client).json()["challenge"]
    code = emailed_code(mailbox)
    with session_factory() as db:
        row = db.query(TwoFactorChallenge).filter_by(used_at=None).one()
        row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()

    assert verify(client, challenge, code).status_code == 401


def test_a_challenge_works_once(client, account, auth, mailbox):
    protected(client, auth, mailbox)
    challenge = sign_in(client).json()["challenge"]
    code = emailed_code(mailbox)
    assert verify(client, challenge, code).status_code == 200

    assert verify(client, challenge, code).status_code == 401


def test_asking_again_kills_the_first_code(client, account, auth, mailbox):
    """Two live codes would be twice the guessing surface, and nobody uses the older mail."""
    protected(client, auth, mailbox)
    first = sign_in(client).json()["challenge"]
    first_code = emailed_code(mailbox)

    second = sign_in(client).json()["challenge"]
    second_code = emailed_code(mailbox)

    assert verify(client, first, first_code).status_code == 401
    assert verify(client, second, second_code).status_code == 200


def test_a_nonsense_challenge_is_refused(client, account):
    assert verify(client, "not-a-challenge", "123456").status_code == 401


# --- what the code is written on --------------------------------------------------------------


def test_the_code_mail_has_nothing_to_click(client, account, auth, mailbox):
    """Stated as a promise in the mail itself, so it had better hold.

    Every other message this server sends is a link, which is what makes this one worth
    keeping clean — a person trained to click our mail is easy to phish with a copy of it.
    """
    protected(client, auth, mailbox)
    sign_in(client)

    assert "http" not in mailbox.outbox[-1].body
    assert "sign-in code" in mailbox.outbox[-1].subject


def test_the_subject_does_not_carry_the_code(client, account, auth, mailbox):
    """A code in a subject line is a code on a lock screen."""
    protected(client, auth, mailbox)
    sign_in(client)

    assert emailed_code(mailbox) not in mailbox.outbox[-1].subject


def test_the_page_is_told_which_inbox_without_printing_it(client, account, auth, mailbox):
    protected(client, auth, mailbox)

    detail = sign_in(client).json()["detail"]

    assert EMAIL not in detail
    assert "@example.com" in detail
    assert detail.startswith("Enter the 6-digit code")


def test_a_typed_code_may_carry_spaces(client, account, auth, mailbox):
    """People read these aloud and type them in groups. Refusing that teaches nobody."""
    protected(client, auth, mailbox)
    challenge = sign_in(client).json()["challenge"]
    code = emailed_code(mailbox)

    assert verify(client, challenge, f"{code[:3]} {code[3:]}").status_code == 200


# --- failing closed ---------------------------------------------------------------------------


def test_mail_failure_refuses_the_sign_in(client, account, auth, mailbox, monkeypatch):
    """The important half of 'fail closed'.

    A second factor that falls back to the password whenever the mail provider has a bad
    minute is one an attacker only has to be patient about.
    """
    protected(client, auth, mailbox)

    def refuse(*_args, **_kwargs):
        raise RuntimeError("the provider said no")

    monkeypatch.setattr(mailbox, "send", refuse)
    response = sign_in(client)

    assert response.status_code == 503
    assert "not been signed in" in response.json()["detail"]


def test_a_failed_send_creates_no_session(client, account, auth, mailbox, monkeypatch, engine):
    from sqlalchemy.orm import Session as OrmSession

    from myai_server.models import Session as SessionRow

    protected(client, auth, mailbox)
    monkeypatch.setattr(mailbox, "send", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no")))
    before = OrmSession(engine).query(SessionRow).count()

    sign_in(client)

    assert OrmSession(engine).query(SessionRow).count() == before


# --- turning it on ----------------------------------------------------------------------------


def test_it_cannot_be_turned_on_for_an_unproven_address(client, account, auth):
    """The factor is the inbox, so an address with a typo in it is a locked door."""
    response = enable(client, auth)

    assert response.status_code == 409
    assert "Confirm your email" in response.json()["detail"]


def test_turning_it_on_hands_over_recovery_codes(client, account, auth, mailbox):
    codes = protected(client, auth, mailbox)

    assert len(codes) == two_factor.RECOVERY_CODE_COUNT
    assert len(set(codes)) == len(codes)
    assert all(re.fullmatch(r"[A-Z2-9]{4}(-[A-Z2-9]{4}){2}", code) for code in codes)


def test_the_status_endpoint_counts_what_is_left(client, account, auth, mailbox):
    protected(client, auth, mailbox)

    body = client.get("/api/accounts/two-factor", headers=auth).json()

    assert body == {
        "enabled": True,
        "recovery_codes_remaining": two_factor.RECOVERY_CODE_COUNT,
    }


def test_only_hashes_are_stored(client, account, auth, mailbox, session_factory):
    codes = protected(client, auth, mailbox)

    with session_factory() as db:
        stored = {row.code_hash for row in db.query(RecoveryCode).all()}

    assert not stored & set(codes)


# --- recovery codes ---------------------------------------------------------------------------


def test_a_recovery_code_signs_you_in(client, account, auth, mailbox):
    codes = protected(client, auth, mailbox)
    challenge = sign_in(client).json()["challenge"]

    response = recover(client, challenge, codes[0])

    assert response.status_code == 200
    token = response.json()["token"]
    me = client.get("/api/accounts/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200


def test_using_a_recovery_code_turns_the_factor_off(client, account, auth, mailbox):
    """Otherwise the next sign-in walks into the same wall, one code poorer."""
    codes = protected(client, auth, mailbox)
    challenge = sign_in(client).json()["challenge"]

    body = recover(client, challenge, codes[0]).json()

    assert body["account"]["two_factor_enabled"] is False
    assert sign_in(client).json()["status"] == "signed_in"


def test_a_recovery_code_works_once(client, account, auth, mailbox):
    codes = protected(client, auth, mailbox)
    challenge = sign_in(client).json()["challenge"]
    assert recover(client, challenge, codes[0]).status_code == 200

    # Turn it back on and try the same code again.
    token = sign_in(client).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    enable(client, headers)
    challenge = sign_in(client).json()["challenge"]

    assert recover(client, challenge, codes[0]).status_code == 401


def test_recovery_codes_may_be_typed_in_lower_case(client, account, auth, mailbox):
    codes = protected(client, auth, mailbox)
    challenge = sign_in(client).json()["challenge"]

    assert recover(client, challenge, codes[0].lower().replace("-", " ")).status_code == 200


def test_re_issuing_codes_kills_the_old_ones(client, account, auth, mailbox):
    old = protected(client, auth, mailbox)

    new = enable(client, auth).json()["codes"]

    assert not set(old) & set(new)
    challenge = sign_in(client).json()["challenge"]
    assert recover(client, challenge, old[0]).status_code == 401


# --- turning it off ---------------------------------------------------------------------------


def test_turning_it_off_destroys_the_recovery_codes(client, account, auth, mailbox, engine):
    """A printed code is a way in, and one nobody is tracking after the feature is off."""
    from sqlalchemy.orm import Session as OrmSession

    protected(client, auth, mailbox)

    response = client.post("/api/accounts/two-factor/disable", headers=auth)

    assert response.status_code == 200
    assert response.json()["two_factor_enabled"] is False
    assert OrmSession(engine).query(RecoveryCode).count() == 0


def test_turning_it_off_restores_one_step_sign_in(client, account, auth, mailbox):
    protected(client, auth, mailbox)
    client.post("/api/accounts/two-factor/disable", headers=auth)

    assert sign_in(client).json()["status"] == "signed_in"


def test_the_endpoints_need_a_session(client, account):
    assert client.get("/api/accounts/two-factor").status_code == 401
    assert client.post("/api/accounts/two-factor/enable").status_code == 401
    assert client.post("/api/accounts/two-factor/disable").status_code == 401


# --- the record -------------------------------------------------------------------------------


def test_the_account_log_shows_the_change(client, account, auth, mailbox, engine):
    from sqlalchemy.orm import Session as OrmSession

    protected(client, auth, mailbox)
    challenge = sign_in(client).json()["challenge"]
    verify(client, challenge, emailed_code(mailbox))

    with OrmSession(engine) as db:
        kinds = [event.event_type for event in db.query(AuditEvent).all()]

    assert "two_factor_enabled" in kinds
    assert "two_factor_requested" in kinds
    assert "sign_in" in kinds


def test_a_failed_code_is_recorded(client, account, auth, mailbox, engine):
    from sqlalchemy.orm import Session as OrmSession

    protected(client, auth, mailbox)
    challenge = sign_in(client).json()["challenge"]
    verify(client, challenge, "000000")

    with OrmSession(engine) as db:
        kinds = [event.event_type for event in db.query(AuditEvent).all()]

    assert "two_factor_failed" in kinds


# --- the generator ----------------------------------------------------------------------------


def test_codes_keep_their_leading_zeros():
    """A code that drops to five digits tells an attacker which ones those are."""
    assert all(len(two_factor.new_code()) == two_factor.CODE_DIGITS for _ in range(200))


def test_recovery_codes_avoid_the_letters_people_misread():
    joined = "".join(two_factor.new_recovery_codes())

    assert not set(joined) & set("IO01")


def test_normalising_a_code_keeps_only_digits():
    assert two_factor.normalise_code(" 412-993 ") == "412993"
    assert two_factor.normalise_code("abc") == ""


def test_an_account_with_no_address_cannot_turn_it_on(in_memory_db):
    from myai_server.services import AccountService

    service = AccountService(in_memory_db)
    account = service.create_account(email=None, oauth_provider="google", oauth_id="x")
    in_memory_db.flush()

    assert service.enable_two_factor(account.account_id) is None


def test_disabling_what_is_already_off_is_not_an_error(in_memory_db):
    from myai_server.services import AccountService

    service = AccountService(in_memory_db)
    account = service.create_account(email="a@example.com", password_hash="x")
    in_memory_db.flush()

    assert service.disable_two_factor(account.account_id) is False


def test_the_column_is_a_time_not_a_flag(client, account, auth, mailbox, engine):
    """So the log can say when the protection on an account changed."""
    from sqlalchemy.orm import Session as OrmSession

    protected(client, auth, mailbox)

    with OrmSession(engine) as db:
        row = db.query(Account).one()

    assert isinstance(row.two_factor_enabled_at, datetime)
