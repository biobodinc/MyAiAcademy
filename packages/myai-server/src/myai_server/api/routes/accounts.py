# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""Signing up, signing in, and the settings that belong to the account itself."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from myai_server import email as email_module
from myai_server import oauth
from myai_server import two_factor as two_factor_module
from myai_server.deps import AccountDep, ServiceDep, SessionAuthDep, StateDep
from myai_server.schemas import (
    AccountRead,
    AuditEventRead,
    AuthResult,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    Message,
    RecoveryCodesResult,
    ResetPasswordRequest,
    SignedInResult,
    SignInRequest,
    SignInResponse,
    SignUpRequest,
    SignUpResult,
    TwoFactorChallengeResult,
    TwoFactorRecoveryRequest,
    TwoFactorStatusRead,
    TwoFactorVerifyRequest,
    VerifyEmailRequest,
    account_read,
)
from myai_server.services import SignedIn

router = APIRouter(prefix="/accounts", tags=["accounts"])

# Sign-in failures say this and nothing more. Which half was wrong is exactly what someone
# working through a list of addresses wants to know.
_REFUSED = "That email and password do not match an account."

# Said whenever a message did not actually leave, whether because no provider is configured
# or because the one that is refused it. Both end the same way for the person reading this —
# the link is in the server log — and distinguishing them in a response would describe the
# server's internals to anyone who asked.
_NOT_SENT = (
    "No email could be sent from this server, so the link was written to the server log instead."
)

# Every way of getting a challenge wrong says this one sentence: a code that never existed,
# one that expired, one spent already, one belonging to a different sign-in, and a challenge
# killed by too many wrong guesses. Telling them apart would say whether a guess was close.
_BAD_CODE = "That code is wrong, or it has expired. Sign in again to get a new one."


@router.post("/sign-up", response_model=SignUpResult, status_code=status.HTTP_201_CREATED)
def sign_up(body: SignUpRequest, service: ServiceDep, state: StateDep) -> SignUpResult:
    """Create an account and send the address a link to prove it.

    An address already in use is answered plainly, with 409. That does tell an attacker the
    address is registered — but the alternative is a sign-up form that appears to succeed and
    then silently does nothing, and someone who cannot register their own address and is not
    told why will assume the product is broken. Sign-in, where the leak would actually be
    worth something, gives nothing away.
    """
    address = body.email.strip().lower()
    if service.get_account_by_email(address) is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "An account already uses that email address. Sign in instead, or use another address.",
        )

    account, verification_token = service.sign_up(address, body.password)
    # `sent` is whether the message left, not whether a provider exists. A provider that
    # exists and then refused the message has sent nothing, and an account told otherwise
    # would be left waiting at an empty inbox for a link it can re-request in one click.
    sent = email_module.send_verification(
        state.email,
        to=address,
        base_url=state.settings.base_url,
        token=verification_token,
    )
    token = service.create_session(account.account_id)
    return SignUpResult(
        token=token,
        account=account_read(account),
        verification_email_sent=sent,
        detail=("Check your email for a link to confirm the address." if sent else _NOT_SENT),
    )


@router.post("/sign-in", response_model=SignInResponse)
def sign_in(body: SignInRequest, service: ServiceDep, state: StateDep) -> SignInResponse:
    """Check the password, then either sign in or ask for the emailed code.

    **The second-factor path fails closed.** If the code cannot be mailed, this answers 503
    and no session is created, rather than falling back to letting the password through on
    its own — a second factor that disappears whenever the mail provider has a bad minute is
    one an attacker only has to wait for. Someone locked out this way still has their
    recovery codes, which is what they are for.
    """
    result = service.sign_in(body.email, body.password)
    if result is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, _REFUSED)

    if isinstance(result, SignedIn):
        return SignedInResult(token=result.token, account=account_read(result.account))

    # The address is not None here: two-factor cannot be turned on without a verified one.
    assert result.account.email is not None
    sent = email_module.send_two_factor_code(state.email, to=result.account.email, code=result.code)
    if not sent:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Your password was right, but the sign-in code could not be emailed, so you "
            "have not been signed in. Try again in a moment, or use one of your recovery "
            "codes.",
        )
    return TwoFactorChallengeResult(
        challenge=result.challenge_token,
        expires_in_seconds=two_factor_module.CODE_MINUTES * 60,
        detail=(
            f"Enter the {two_factor_module.CODE_DIGITS}-digit code we just emailed to "
            f"{_obscure(result.account.email)}."
        ),
    )


def _obscure(address: str) -> str:
    """`brandon@biobod.net` as `b*****n@biobod.net`.

    The page has to say where the code went — someone with two addresses needs to know which
    inbox to open — without reprinting the whole address on a screen that may not be theirs,
    which is the situation a second factor exists for in the first place.
    """
    local, _, domain = address.partition("@")
    if not domain:
        return address
    if len(local) <= 2:
        return f"{local[:1]}*@{domain}"
    return f"{local[0]}{'*' * (len(local) - 2)}{local[-1]}@{domain}"


@router.post("/two-factor/verify", response_model=AuthResult)
def verify_two_factor(body: TwoFactorVerifyRequest, service: ServiceDep) -> AuthResult:
    """Finish a sign-in with the emailed code. This is where the session is created."""
    result = service.complete_two_factor(body.challenge, body.code)
    if result is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, _BAD_CODE)
    return AuthResult(token=result.token, account=account_read(result.account))


@router.post("/two-factor/recovery", response_model=AuthResult)
def use_recovery_code(body: TwoFactorRecoveryRequest, service: ServiceDep) -> AuthResult:
    """Finish a sign-in with a recovery code, which also turns the second factor off.

    Why it turns off rather than staying on is in `complete_with_recovery_code`: someone
    using a recovery code has lost the inbox, and leaving the factor on walks them into the
    same wall next time with one code fewer.
    """
    result = service.complete_with_recovery_code(body.challenge, body.recovery_code)
    if result is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "That recovery code is wrong, or it has already been used. Sign in again to "
            "start over.",
        )
    return AuthResult(token=result.token, account=account_read(result.account))


@router.get("/two-factor", response_model=TwoFactorStatusRead)
def read_two_factor(account: AccountDep, service: ServiceDep) -> TwoFactorStatusRead:
    return TwoFactorStatusRead(
        enabled=account.two_factor_enabled_at is not None,
        recovery_codes_remaining=service.count_recovery_codes(account.account_id),
    )


@router.post("/two-factor/enable", response_model=RecoveryCodesResult)
def enable_two_factor(account: AccountDep, service: ServiceDep) -> RecoveryCodesResult:
    """Turn on the second factor, or re-issue the recovery codes if it is already on.

    Refused until the address is confirmed. The factor *is* the inbox, so switching it on
    for an address nobody has proved they can read is how someone locks themselves out of
    their own account with a typo.
    """
    codes = service.enable_two_factor(account.account_id)
    if codes is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Confirm your email address first. The sign-in code is sent there, so the "
            "address has to be one you can read.",
        )
    return RecoveryCodesResult(
        codes=codes,
        detail=(
            "Save these somewhere that is not your email. Each one signs you in once if you "
            "cannot get the emailed code, and using one turns two-step sign-in off so you "
            "can fix your address. This is the only time they can be shown."
        ),
    )


@router.post("/two-factor/disable", response_model=AccountRead)
def disable_two_factor(account: AccountDep, service: ServiceDep) -> AccountRead:
    service.disable_two_factor(account.account_id)
    return account_read(account)


@router.post("/sign-out", response_model=Message)
def sign_out(auth: SessionAuthDep, service: ServiceDep) -> Message:
    service.revoke_session_row(auth)
    return Message(detail="Signed out.")


@router.get("/me", response_model=AccountRead)
def read_me(account: AccountDep) -> AccountRead:
    return account_read(account)


@router.post("/verify-email", response_model=AccountRead)
def verify_email(body: VerifyEmailRequest, service: ServiceDep) -> AccountRead:
    """Redeem the link from the sign-up email. No session needed: following a link from an
    email client is the normal way this happens, and that request carries no token."""
    account = service.verify_email(body.token)
    if account is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "That confirmation link has already been used, or it has expired. Ask for a new "
            "one from your account settings.",
        )
    return account_read(account)


@router.post("/resend-verification", response_model=Message)
def resend_verification(account: AccountDep, service: ServiceDep, state: StateDep) -> Message:
    if account.email is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This account has no email address to confirm."
        )
    if account.email_verified_at is not None:
        return Message(detail="That address is already confirmed.")

    token = service.create_email_verification(account.account_id, account.email)
    sent = email_module.send_verification(
        state.email, to=account.email, base_url=state.settings.base_url, token=token
    )
    return Message(detail="Sent. Check your email for the link." if sent else _NOT_SENT)


@router.post("/change-password", response_model=AuthResult)
def change_password(
    body: ChangePasswordRequest, account: AccountDep, service: ServiceDep
) -> AuthResult:
    """Replace the password. Every existing session ends, including this one.

    A new token comes back so whoever is at the keyboard stays signed in. Anyone else holding
    a session for this account does not — which is the point of changing a password.
    """
    if not service.change_password(account.account_id, body.current_password, body.new_password):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "That is not the current password.")
    token = service.create_session(account.account_id)
    return AuthResult(token=token, account=account_read(account))


@router.post("/forgot-password", response_model=Message, status_code=status.HTTP_202_ACCEPTED)
def forgot_password(body: ForgotPasswordRequest, service: ServiceDep, state: StateDep) -> Message:
    """Send a reset link to an address, if it has an account with a password.

    **The response does not depend on whether the address has an account.** Four different
    things can happen behind this one answer — a link is sent, a link is withheld because one
    went out a minute ago, a "this account signs in with Google" note is sent instead, or
    nothing happens at all because nobody is registered — and all four say the same sentence
    back. Anything else turns this endpoint into a way to test a list of addresses.

    Being straight about what that is worth: sign-up answers an address already in use with
    409, so this server does have an enumeration oracle, deliberately and for a reason given
    in that route. The argument for closing this one anyway is that the two are not
    equivalent in cost or in noise — probing through sign-up writes nothing and reads
    plainly in the logs as attempted registrations — and that a reset endpoint which
    confirms addresses is also the first thing an attacker reaches for after a credential
    dump. There is no sense in building the leak twice.

    202 rather than 200: the server has accepted the request and the work it implies happens
    outside the response.
    """
    address = body.email.strip().lower()
    account = service.get_account_by_email(address)

    if account is not None and account.email is not None:
        if account.password_hash is None:
            # An OAuth-only account has no password for a link to replace. Why a link is not
            # allowed to *set* the first one is in `send_password_reset_unavailable`.
            email_module.send_password_reset_unavailable(
                state.email, to=account.email, provider=oauth.provider_label(account.oauth_provider)
            )
        else:
            token = service.create_password_reset(account.account_id, account.email)
            if token is not None:
                email_module.send_password_reset(
                    state.email,
                    to=account.email,
                    base_url=state.settings.base_url,
                    token=token,
                )

    # Whether mail can leave this server at all is a property of the server, not of the
    # address, so saying it gives nothing away. Whether this particular message left cannot
    # be reported here for exactly the reason above; a failure is in the log.
    return Message(
        detail=(
            "If an account uses that address, a link to set a new password is on its way. "
            "The link expires in an hour."
            if state.email.configured
            else _NOT_SENT
        )
    )


@router.post("/reset-password", response_model=AuthResult)
def reset_password(body: ResetPasswordRequest, service: ServiceDep) -> AuthResult:
    """Spend a reset link and set a new password. No session needed: not having one is the
    situation this exists for, and the link is the credential.

    A session comes back, because someone who has just proved they can read the account's
    mail and has set the password is signed in by any reasonable reading. Every session that
    existed before this one is already gone — see `AccountService.reset_password`.
    """
    account = service.reset_password(body.token, body.new_password)
    if account is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "That reset link has already been used, or it has expired. Ask for a new one "
            "from the sign-in page.",
        )
    token = service.create_session(account.account_id)
    return AuthResult(token=token, account=account_read(account))


@router.get("/activity", response_model=list[AuditEventRead])
def read_activity(
    account: AccountDep, service: ServiceDep, limit: int = 100
) -> list[AuditEventRead]:
    """Everything this account has done, newest first."""
    limit = max(1, min(limit, 500))
    return [
        AuditEventRead(
            event_type=event.event_type,
            device_id=event.device_id,
            ip_address=event.ip_address,
            created_at=event.created_at,
            details=event.details,
        )
        for event in service.list_audit_events(account.account_id, limit=limit)
    ]
