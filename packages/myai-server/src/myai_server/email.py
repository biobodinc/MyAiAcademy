# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""Sending the mail this server sends, and being honest when it cannot.

Two senders. `ResendEmailSender` talks to a provider and is used when the environment
supplies a key and a from-address. `ConsoleEmailSender` writes the whole message to the log,
including the link, and reports `configured = False`; it is what runs locally and on any
deployment where mail has not been set up.

The interesting decision is what the unconfigured case does, and the answer is *not* to
quietly no-op: a sign-up that reports success while the verification link goes nowhere is the
kind of bug that surfaces weeks later as "nobody can confirm their address". So routes are
told whether mail actually left, and say so.

**Every send function here returns a bool, and it means "this left the building".** It is not
`sender.configured`, which only says a provider exists. A provider that exists and then
returned 422 has not sent anything, and a sign-up that claimed otherwise would send someone
to wait at an empty inbox. Delivery is not reported either — no SMTP sender can promise that —
so a True means the provider accepted it, which is the most any of this can honestly claim.

A failure to send never raises past `_deliver`. Losing an account because a mail provider had
a bad minute would be a worse outcome than an unsent link that can be re-requested, and the
routes are written to report the unsent link rather than hide it.
"""

from __future__ import annotations

import logging
import os
from typing import Protocol
from urllib.parse import quote

import httpx

log = logging.getLogger(__name__)


def two_factor_expiry_minutes() -> int:
    """Imported lazily so this module keeps no import-time dependency on `two_factor`."""
    from myai_server import two_factor

    return two_factor.CODE_MINUTES


VERIFY_SUBJECT = "Confirm your email for MyAI Academy"
RESET_SUBJECT = "Reset your MyAI Academy password"
TWO_FACTOR_SUBJECT = "Your MyAI Academy sign-in code"

RESEND_ENDPOINT = "https://api.resend.com/emails"

# Long enough for a provider having a slow moment, short enough that a sign-up request does
# not hang on it. The caller treats a timeout as "not sent", which is the truth.
SEND_TIMEOUT_SECONDS = 10.0


class EmailSender(Protocol):
    @property
    def configured(self) -> bool:
        """Whether mail actually leaves this machine."""
        ...

    def send(self, to: str, subject: str, body: str) -> None: ...


class ConsoleEmailSender:
    """Writes mail to the log. For development, and honest about being that."""

    configured = False

    def send(self, to: str, subject: str, body: str) -> None:
        log.warning(
            "No email provider is configured, so this message was not sent. "
            "To: %s\nSubject: %s\n%s",
            to,
            subject,
            body,
        )


class ResendEmailSender:
    """Sends through Resend's HTTP API.

    Plain text only, deliberately. Every message this server sends is one sentence and one
    link; an HTML part would add a second copy of the link to keep in step with the first,
    and a link that differs from the text beside it is what a phishing filter is built to
    distrust.

    `sender` has to be an address on a domain verified with Resend, or the API refuses the
    message. The refusal is logged with the provider's own wording, because "your domain is
    not verified" is not something this code could work out on its own.
    """

    def __init__(self, api_key: str, sender: str) -> None:
        self._api_key = api_key
        self._sender = sender

    @property
    def configured(self) -> bool:
        return True

    def send(self, to: str, subject: str, body: str) -> None:
        response = httpx.post(
            RESEND_ENDPOINT,
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={"from": self._sender, "to": [to], "subject": subject, "text": body},
            timeout=SEND_TIMEOUT_SECONDS,
        )
        if response.status_code >= 400:
            # The body carries the actual reason and the recipient's address does not appear
            # in it, so logging it leaks nothing a provider error would not already say.
            raise RuntimeError(
                f"Resend refused the message with {response.status_code}: {response.text}"
            )


def sender_from_env() -> EmailSender:
    """The sender the environment describes, falling back to the log.

    Both values are required together. A key with no from-address cannot send anything, and
    an environment half-way to being configured should behave like one that is not configured
    at all rather than failing at the moment someone signs up.
    """
    api_key = os.getenv("RESEND_API_KEY", "").strip()
    sender = os.getenv("MYAI_SERVER_EMAIL_FROM", "").strip()
    if api_key and sender:
        return ResendEmailSender(api_key, sender)
    if api_key or sender:
        log.warning(
            "Email is half configured: RESEND_API_KEY and MYAI_SERVER_EMAIL_FROM are both "
            "needed and only one is set. Falling back to writing mail to this log."
        )
    return ConsoleEmailSender()


def _deliver(sender: EmailSender, to: str, subject: str, body: str) -> bool:
    """Hand a message to the sender. Returns whether it actually left."""
    if not sender.configured:
        sender.send(to, subject, body)  # the console sender logs it, link and all
        return False
    try:
        sender.send(to, subject, body)
    except Exception:
        # Deliberately broad. Whatever went wrong — a refusal, a timeout, DNS — the caller
        # needs one answer, and the traceback belongs in the log rather than in a response.
        log.exception("Could not send %r. The message was not delivered.", subject)
        return False
    return True


def verification_link(base_url: str, token: str) -> str:
    return f"{base_url.rstrip('/')}/verify-email?token={quote(token)}"


def reset_link(base_url: str, token: str) -> str:
    return f"{base_url.rstrip('/')}/reset-password?token={quote(token)}"


def send_verification(sender: EmailSender, *, to: str, base_url: str, token: str) -> bool:
    link = verification_link(base_url, token)
    return _deliver(
        sender,
        to,
        VERIFY_SUBJECT,
        (
            "Confirm your email address to finish setting up your MyAI Academy account:\n\n"
            f"{link}\n\n"
            "The link works once and expires in 24 hours.\n\n"
            "If you did not create this account, you can ignore this message — the address "
            "will not be used until someone follows the link."
        ),
    )


def send_password_reset(sender: EmailSender, *, to: str, base_url: str, token: str) -> bool:
    link = reset_link(base_url, token)
    return _deliver(
        sender,
        to,
        RESET_SUBJECT,
        (
            "Someone asked to reset the password on the MyAI Academy account for this "
            "address. If it was you, set a new one here:\n\n"
            f"{link}\n\n"
            "The link works once and expires in an hour. Using it signs out every device "
            "that is currently signed in to the account, which is the point — if you are "
            "resetting because you think someone else got in, they will be signed out too.\n\n"
            "If it was not you, you do not need to do anything. Your password has not "
            "changed and will not change unless someone follows that link."
        ),
    )


def send_two_factor_code(sender: EmailSender, *, to: str, code: str) -> bool:
    """Send the six digits that finish a sign-in.

    No link, deliberately. Every other message this server sends carries one, which is
    exactly what makes this one worth keeping clean: someone who has learned that a mail
    from us is something you click is the easiest person in the world to phish with a mail
    that looks like this one. There is nothing to click here, and the text says so.

    The subject line carries the word "sign-in" rather than the code itself. A code in a
    subject shows up on a lock screen, which is convenient right up to the moment the phone
    is face-up on a desk that is not yours.
    """
    return _deliver(
        sender,
        to,
        TWO_FACTOR_SUBJECT,
        (
            f"Your sign-in code is {code}\n\n"
            f"Type it into the page that asked for it. It works once and expires in "
            f"{two_factor_expiry_minutes()} minutes.\n\n"
            "We will never ask you for this code by email, by message or on the phone, and "
            "there is nothing to click in this message. If you did not just try to sign in, "
            "somebody has your password: nobody can get in without this code, but you should "
            "change that password now."
        ),
    )


def send_password_reset_unavailable(sender: EmailSender, *, to: str, provider: str) -> bool:
    """Tell someone their account has no password to reset.

    An account created through Google, Apple or Facebook has no password, so there is nothing
    for a reset link to replace. The alternative — letting the link *set* a first password —
    would quietly convert an account protected by a provider's own sign-in, two-factor prompt
    included, into one that anybody holding the inbox can open. So this says what happened
    instead, which also keeps the forgot-password endpoint from answering differently
    depending on how the account was made.
    """
    return _deliver(
        sender,
        to,
        RESET_SUBJECT,
        (
            "Someone asked to reset the password on the MyAI Academy account for this "
            f"address. That account signs in with {provider}, so it has no password to "
            f"reset — go to the sign-in page and choose 'Continue with {provider}'.\n\n"
            "If you have lost access to that account with "
            f"{provider}, they can help you recover it; we cannot.\n\n"
            "If it was not you who asked, you do not need to do anything."
        ),
    )
