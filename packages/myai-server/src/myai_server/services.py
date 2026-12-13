# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""Account management: what the routes are allowed to do, and what always gets recorded.

Every state change goes through here rather than through the routes, for two reasons. The
routes stay thin enough to read in one sitting, and — more importantly — the audit record is
written in the same place as the change it describes, so a new endpoint cannot add a way to
touch an account that leaves no trace.

Nothing in this module commits. The request boundary owns the transaction (see `deps.py`), so
a request that fails halfway leaves no half-made account behind.
"""

from __future__ import annotations

import secrets
import string
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session as DbSession

from myai_server import oauth, passwords, tokens, two_factor
from myai_server.models import (
    Account,
    AuditEvent,
    Device,
    EmailVerification,
    OAuthFlow,
    PairingCode,
    PasswordReset,
    RecoveryCode,
    Session,
    TwoFactorChallenge,
)

WEB_SESSION_DAYS = 30
DEVICE_SESSION_DAYS = 365
EMAIL_VERIFICATION_HOURS = 24

# A reset link is a password in waiting, so it lives a fraction as long as a verification
# link: long enough to find the mail and read it on another device, not long enough to still
# be sitting in an inbox someone else gets to next month.
PASSWORD_RESET_MINUTES = 60

# How long one account has to wait before a second reset mail can be sent. Without this the
# endpoint is a mail cannon pointed at any address someone knows, and the cost of being on
# the receiving end is paid by a person who did nothing. Short enough that a genuine "it did
# not arrive, send it again" is not an obstacle.
PASSWORD_RESET_RESEND_SECONDS = 60

# Wrong guesses a live pairing code tolerates before it stops working. Ten leaves room for
# someone mistyping a code off their own screen, and leaves an attacker needing to be lucky
# within ten tries out of a hundred million.
MAX_PAIRING_ATTEMPTS = 10

# Long enough to walk to the other device and type it, short enough that a code left on screen
# does not stay dangerous.
PAIRING_CODE_MINUTES = 10


@dataclass(frozen=True, slots=True)
class SignedIn:
    """A finished sign-in: here is the session."""

    account: Account
    token: str


@dataclass(frozen=True, slots=True)
class TwoFactorRequired:
    """A sign-in that got the password right and now has to prove the inbox.

    `code` is in here so the caller can mail it, and for no other reason. It must not reach a
    response: a server that hands back the code it just emailed has a second factor in name
    only, and the one place that would show up is the only place it matters.
    """

    account: Account
    challenge_token: str
    code: str


SignInOutcome = SignedIn | TwoFactorRequired


def generate_account_id() -> str:
    """Generate a 16-digit random account ID."""
    return _digits(16)


def generate_pairing_code() -> str:
    """Generate an 8-digit pairing code."""
    return _digits(8)


def _digits(count: int) -> str:
    """`count` random digits, from the system CSPRNG rather than from `random`.

    `random` is a Mersenne Twister: watch 624 outputs and every future one is determined. A
    pairing code is worth a device on someone's account, and codes are shown to whoever asks
    for them, so predicting the next one has to be as hard as guessing it.
    """
    return "".join(secrets.choice(string.digits) for _ in range(count))


def _aware(value: datetime) -> datetime:
    """Read a timestamp back as UTC-aware.

    SQLite hands back naive datetimes even for columns declared `timezone=True`, so a value
    that round-trips through the database cannot be compared to `datetime.now(UTC)` without
    this. Postgres does preserve the offset; this is a no-op there.
    """
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class AccountService:
    """Account management service.

    Who is acting is supplied once, at construction, rather than passed to every call — the
    same shape `myai_core`'s `AuditService` uses, and for the same reason: a route that
    forgets to thread the caller through should not silently produce an anonymous audit entry.
    """

    def __init__(
        self,
        session: DbSession,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        self.session = session
        self.ip_address = ip_address
        self.user_agent = user_agent

    # --- accounts -----------------------------------------------------------------------

    def create_account(
        self,
        email: str | None = None,
        password_hash: str | None = None,
        oauth_provider: str | None = None,
        oauth_id: str | None = None,
    ) -> Account:
        """Create a new account."""
        account_id = generate_account_id()
        account = Account(
            account_id=account_id,
            email=email,
            password_hash=password_hash,
            oauth_provider=oauth_provider,
            oauth_id=oauth_id,
        )
        self.session.add(account)
        self.session.flush()

        # Log account creation
        self._log_event(account_id, "sign_up")

        return account

    def sign_up(self, email: str, password: str) -> tuple[Account, str]:
        """Register with an address and a password.

        Returns the account and the verification token to put in the email. The account
        exists immediately but unverified: holding sign-up open until the link is followed
        would mean storing the password somewhere outside the accounts table, which is worse.
        """
        account = self.create_account(
            email=email.strip().lower(), password_hash=passwords.hash_password(password)
        )
        token = self.create_email_verification(account.account_id, account.email)
        return account, token

    def sign_in(self, email: str, password: str) -> SignInOutcome | None:
        """Check an address and password, and either start a session or ask for the code.

        Returns None for both "no such account" and "wrong password", having spent the same
        work either way — the caller must not be able to tell which it was.

        When the account has a second factor, this returns `TwoFactorRequired` and **no
        session exists yet**. That ordering is the whole feature: the session is created in
        `complete_two_factor`, after the code, so a correct password on its own never
        produces a credential that can be used anywhere.
        """
        account = self.get_account_by_email(email.strip().lower())
        stored = account.password_hash if account else None
        if not passwords.verify_password(password, stored) or account is None:
            if account is not None:
                self._log_event(account.account_id, "sign_in_failed")
            return None

        if passwords.needs_rehash(stored):
            # They have just proved they know it, which is the only moment the plaintext is
            # available to upgrade the stored cost.
            account.password_hash = passwords.hash_password(password)

        if account.two_factor_enabled_at is not None:
            challenge_token, code = self.begin_two_factor(account.account_id)
            self._log_event(account.account_id, "two_factor_requested")
            return TwoFactorRequired(account=account, challenge_token=challenge_token, code=code)

        token = self.create_session(account.account_id, days=WEB_SESSION_DAYS)
        self._log_event(account.account_id, "sign_in")
        return SignedIn(account=account, token=token)

    def get_account(self, account_id: str) -> Account | None:
        """Get account by ID."""
        return self.session.query(Account).filter_by(account_id=account_id).first()

    def get_account_by_email(self, email: str) -> Account | None:
        """Get account by email."""
        return self.session.query(Account).filter_by(email=email).first()

    def get_account_by_oauth(self, oauth_provider: str, oauth_id: str) -> Account | None:
        """Get account by OAuth provider and ID."""
        return (
            self.session.query(Account)
            .filter_by(oauth_provider=oauth_provider, oauth_id=oauth_id)
            .first()
        )

    def change_password(self, account_id: str, current: str, new: str) -> bool:
        """Replace a password, and sign every other session out.

        Changing a password is what someone does when they think a session is not theirs, so
        it has to actually end those sessions. The caller re-issues a session for whoever is
        still at the keyboard.
        """
        account = self.get_account(account_id)
        if account is None or not passwords.verify_password(current, account.password_hash):
            return False
        account.password_hash = passwords.hash_password(new)
        self.revoke_all_sessions(account_id)
        self._log_event(account_id, "password_changed")
        self.session.flush()
        return True

    # --- sessions -----------------------------------------------------------------------

    def create_session(
        self, account_id: str, *, device_id: str | None = None, days: int = WEB_SESSION_DAYS
    ) -> str:
        """Start a session and return its token. The token is not stored, only its hash."""
        token, token_hash = tokens.new_token()
        self.session.add(
            Session(
                token_hash=token_hash,
                account_id=account_id,
                device_id=device_id,
                expires_at=datetime.now(UTC) + timedelta(days=days),
            )
        )
        self.session.flush()
        return token

    def authenticate(self, token: str) -> Session | None:
        """Resolve a bearer token to a live session, or None."""
        row = self.session.query(Session).filter_by(token_hash=tokens.hash_token(token)).first()
        if row is None or row.revoked_at is not None:
            return None
        if datetime.now(UTC) > _aware(row.expires_at):
            return None
        row.last_used_at = datetime.now(UTC)
        if row.device_id:
            self.update_device_last_seen(row.device_id)
        return row

    def revoke_session(self, token: str) -> bool:
        """Sign out. Idempotent: an already-dead token is not an error."""
        row = self.session.query(Session).filter_by(token_hash=tokens.hash_token(token)).first()
        return self.revoke_session_row(row)

    def revoke_session_row(self, row: Session | None) -> bool:
        """Sign out a session already in hand, without hashing its token again."""
        if row is None or row.revoked_at is not None:
            return False
        row.revoked_at = datetime.now(UTC)
        self._log_event(row.account_id, "sign_out", device_id=row.device_id)
        self.session.flush()
        return True

    def revoke_all_sessions(self, account_id: str) -> int:
        now = datetime.now(UTC)
        live = self.session.query(Session).filter_by(account_id=account_id, revoked_at=None).all()
        for row in live:
            row.revoked_at = now
        self.session.flush()
        return len(live)

    # --- two-factor ---------------------------------------------------------------------

    def begin_two_factor(self, account_id: str) -> tuple[str, str]:
        """Open a challenge. Returns (challenge token to hand out, code to email).

        Any challenge already outstanding for this account is spent first. Otherwise asking
        for a second code would leave the first one working, and two live codes is twice the
        guessing surface for no benefit to anyone — the person who just clicked "send it
        again" is going to use the newest mail.
        """
        now = datetime.now(UTC)
        for row in (
            self.session.query(TwoFactorChallenge)
            .filter_by(account_id=account_id, used_at=None)
            .all()
        ):
            row.used_at = now

        token, token_hash = tokens.new_token()
        code = two_factor.new_code()
        self.session.add(
            TwoFactorChallenge(
                token_hash=token_hash,
                account_id=account_id,
                code_hash=tokens.hash_token(code),
                expires_at=now + timedelta(minutes=two_factor.CODE_MINUTES),
            )
        )
        self.session.flush()
        return token, code

    def _live_challenge(self, challenge_token: str) -> TwoFactorChallenge | None:
        row = (
            self.session.query(TwoFactorChallenge)
            .filter_by(token_hash=tokens.hash_token(challenge_token))
            .first()
        )
        if row is None or row.used_at is not None:
            return None
        if datetime.now(UTC) > _aware(row.expires_at):
            return None
        if row.failed_attempts >= two_factor.MAX_ATTEMPTS:
            return None
        return row

    def complete_two_factor(self, challenge_token: str, code: str) -> SignedIn | None:
        """Spend a challenge with the emailed code and sign in.

        A wrong code is counted against the challenge rather than ignored, and the challenge
        dies at `MAX_ATTEMPTS`. That counter is what makes six digits safe; without it this
        is a million-guess space with a ten-minute window, which a script would walk through
        in well under that.

        The comparison is `secrets.compare_digest` over the hashes. Codes are short enough
        that a timing side-channel on a plain `==` is not the likeliest way in, but there is
        no reason to leave it there when the constant-time call is the same length.
        """
        row = self._live_challenge(challenge_token)
        if row is None:
            return None

        if not secrets.compare_digest(
            row.code_hash, tokens.hash_token(two_factor.normalise_code(code))
        ):
            row.failed_attempts += 1
            self._log_event(row.account_id, "two_factor_failed")
            self.session.flush()
            return None

        account = self.get_account(row.account_id)
        if account is None:  # pragma: no cover - the foreign key makes this unreachable
            return None

        row.used_at = datetime.now(UTC)
        token = self.create_session(account.account_id, days=WEB_SESSION_DAYS)
        self._log_event(account.account_id, "sign_in", details="second factor: email code")
        self.session.flush()
        return SignedIn(account=account, token=token)

    def complete_with_recovery_code(self, challenge_token: str, code: str) -> SignedIn | None:
        """Spend a challenge with a recovery code instead of the emailed one.

        Signing in this way **turns the second factor off**, and says so on the page that
        offers it. Someone reaching for a recovery code has lost access to the inbox the
        codes exist to work around; leaving two-factor on would send them straight back to
        the same wall on their next sign-in, one recovery code poorer each time, until they
        run out and lose the account for good. Turning it off puts them somewhere they can
        fix the address and switch it back on deliberately.

        A wrong recovery code counts against the challenge exactly like a wrong emailed
        code, so this is not a way around the attempt limit.
        """
        row = self._live_challenge(challenge_token)
        if row is None:
            return None

        typed = two_factor.normalise_recovery_code(code)
        if not typed:
            row.failed_attempts += 1
            self.session.flush()
            return None

        match = (
            self.session.query(RecoveryCode)
            .filter_by(account_id=row.account_id, code_hash=tokens.hash_token(typed), used_at=None)
            .first()
        )
        if match is None:
            row.failed_attempts += 1
            self._log_event(row.account_id, "recovery_code_failed")
            self.session.flush()
            return None

        account = self.get_account(row.account_id)
        if account is None:  # pragma: no cover - the foreign key makes this unreachable
            return None

        now = datetime.now(UTC)
        match.used_at = now
        row.used_at = now
        account.two_factor_enabled_at = None
        self._log_event(
            account.account_id,
            "two_factor_disabled",
            details="recovery code used; two-factor turned off",
        )
        token = self.create_session(account.account_id, days=WEB_SESSION_DAYS)
        self._log_event(account.account_id, "sign_in", details="second factor: recovery code")
        self.session.flush()
        return SignedIn(account=account, token=token)

    def enable_two_factor(self, account_id: str) -> list[str] | None:
        """Turn on the second factor and issue a fresh set of recovery codes.

        None when the account cannot have it: no address, or an address nobody has proved
        they can read. Turning on a factor that depends on an inbox without first checking
        that the inbox arrives is how someone locks themselves out on the spot, and the
        unverified case is exactly the one where the address might have a typo in it.

        Already on is not an error — it re-issues the codes, which is the only way to get a
        new set and is what the account page's "generate new codes" does.
        """
        account = self.get_account(account_id)
        if account is None or account.email is None or account.email_verified_at is None:
            return None

        already_on = account.two_factor_enabled_at is not None
        account.two_factor_enabled_at = account.two_factor_enabled_at or datetime.now(UTC)
        codes = self._replace_recovery_codes(account_id)
        self._log_event(
            account_id,
            "recovery_codes_regenerated" if already_on else "two_factor_enabled",
        )
        self.session.flush()
        return codes

    def disable_two_factor(self, account_id: str) -> bool:
        """Turn the second factor off and destroy the recovery codes with it.

        The codes go too, deliberately. A code printed out last year is a way into the
        account, and leaving a pile of them live after someone has turned the feature off —
        possibly because they think it is no longer protecting anything — is a credential
        nobody is keeping track of any more.
        """
        account = self.get_account(account_id)
        if account is None or account.two_factor_enabled_at is None:
            return False
        account.two_factor_enabled_at = None
        self.session.query(RecoveryCode).filter_by(account_id=account_id).delete()
        self._log_event(account_id, "two_factor_disabled")
        self.session.flush()
        return True

    def _replace_recovery_codes(self, account_id: str) -> list[str]:
        """Throw away whatever codes exist and mint a new set. Returns the plaintext once."""
        self.session.query(RecoveryCode).filter_by(account_id=account_id).delete()
        codes = two_factor.new_recovery_codes()
        for code in codes:
            self.session.add(
                RecoveryCode(
                    code_hash=tokens.hash_token(two_factor.normalise_recovery_code(code)),
                    account_id=account_id,
                )
            )
        self.session.flush()
        return codes

    def count_recovery_codes(self, account_id: str) -> int:
        """How many codes are still unspent, for the account page to show."""
        return (
            self.session.query(RecoveryCode).filter_by(account_id=account_id, used_at=None).count()
        )

    # --- email verification -------------------------------------------------------------

    def create_email_verification(self, account_id: str, email: str) -> str:
        """Issue a verification link token for an address."""
        token, token_hash = tokens.new_token()
        self.session.add(
            EmailVerification(
                token_hash=token_hash,
                account_id=account_id,
                email=email,
                expires_at=datetime.now(UTC) + timedelta(hours=EMAIL_VERIFICATION_HOURS),
            )
        )
        self.session.flush()
        return token

    def verify_email(self, token: str) -> Account | None:
        """Redeem a verification link. Single use, and it expires."""
        row = (
            self.session.query(EmailVerification)
            .filter_by(token_hash=tokens.hash_token(token))
            .first()
        )
        if row is None or row.used_at is not None:
            return None
        if datetime.now(UTC) > _aware(row.expires_at):
            self._log_event(row.account_id, "email_verification_expired")
            return None

        account = self.get_account(row.account_id)
        if account is None or account.email != row.email:
            # The address moved on after the link was sent; proving the old one proves nothing.
            return None

        row.used_at = datetime.now(UTC)
        account.email_verified_at = datetime.now(UTC)
        self._log_event(account.account_id, "email_verified")
        self.session.flush()
        return account

    # --- password resets ----------------------------------------------------------------

    def create_password_reset(self, account_id: str, email: str) -> str | None:
        """Issue a reset link token, or None if one was issued too recently.

        None is a throttle, not a failure, and the caller must not tell them apart in its
        response: whether a reset is already in flight for an address is itself something an
        attacker would like to learn.
        """
        cutoff = datetime.now(UTC) - timedelta(seconds=PASSWORD_RESET_RESEND_SECONDS)
        recent = (
            self.session.query(PasswordReset)
            .filter_by(account_id=account_id, used_at=None)
            .order_by(PasswordReset.created_at.desc())
            .first()
        )
        if recent is not None and _aware(recent.created_at) > cutoff:
            return None

        token, token_hash = tokens.new_token()
        self.session.add(
            PasswordReset(
                token_hash=token_hash,
                account_id=account_id,
                email=email,
                expires_at=datetime.now(UTC) + timedelta(minutes=PASSWORD_RESET_MINUTES),
            )
        )
        self._log_event(account_id, "password_reset_requested")
        self.session.flush()
        return token

    def reset_password(self, token: str, new_password: str) -> Account | None:
        """Redeem a reset link and set the new password. Single use, and it expires.

        Three things happen besides the password changing, and each is the point rather than
        a bonus. Every other outstanding reset for the account is spent, so a second link
        sitting in the same inbox is not a second chance for whoever else can read it. Every
        session is revoked, because someone resets a password precisely when they think a
        session is not theirs. And the address is marked confirmed if it was not already —
        following a link sent to it is the same proof the verification mail asks for, and
        pretending otherwise would mean telling someone who just read our mail that we are
        not sure they can read our mail.
        """
        row = (
            self.session.query(PasswordReset).filter_by(token_hash=tokens.hash_token(token)).first()
        )
        if row is None or row.used_at is not None:
            return None
        if datetime.now(UTC) > _aware(row.expires_at):
            self._log_event(row.account_id, "password_reset_expired")
            return None

        account = self.get_account(row.account_id)
        if account is None or account.email != row.email:
            # The address moved on after the link was sent; proving the old one proves nothing.
            return None

        now = datetime.now(UTC)
        account.password_hash = passwords.hash_password(new_password)
        # `.all()` rather than iterating the result directly: the loop writes to the rows it
        # is walking, and a materialised list cannot be re-executed under autoflush halfway
        # through.
        outstanding = (
            self.session.query(PasswordReset)
            .filter_by(account_id=account.account_id, used_at=None)
            .all()
        )
        for spent in outstanding:
            spent.used_at = now
        if account.email_verified_at is None:
            account.email_verified_at = now
        self.revoke_all_sessions(account.account_id)
        self._log_event(account.account_id, "password_reset")
        self.session.flush()
        return account

    # --- devices ------------------------------------------------------------------------

    def add_device(self, account_id: str, device_id: str, device_name: str = "") -> Device:
        """Add a device to an account."""
        device = Device(
            device_id=device_id,
            account_id=account_id,
            device_name=device_name or "Unnamed device",
            last_seen=datetime.now(UTC),
        )
        self.session.add(device)
        self.session.flush()

        self._log_event(account_id, "device_added", device_id=device_id)

        return device

    def list_devices(self, account_id: str) -> list[Device]:
        return (
            self.session.query(Device)
            .filter_by(account_id=account_id)
            .order_by(Device.created_at)
            .all()
        )

    def get_device(self, device_id: str) -> Device | None:
        return self.session.query(Device).filter_by(device_id=device_id).first()

    def update_device_last_seen(self, device_id: str) -> None:
        """Update device's last_seen timestamp."""
        device = self.session.query(Device).filter_by(device_id=device_id).first()
        if device:
            device.last_seen = datetime.now(UTC)
            self.session.flush()

    def rename_device(self, account_id: str, device_id: str, name: str) -> Device | None:
        device = (
            self.session.query(Device).filter_by(device_id=device_id, account_id=account_id).first()
        )
        if device is None:
            return None
        device.device_name = name
        self._log_event(account_id, "device_renamed", device_id=device_id)
        self.session.flush()
        return device

    def revoke_device(self, account_id: str, device_id: str) -> Device | None:
        """Cut a device off, and end the sessions it was using.

        Revoking without ending the sessions would leave the device working until its token
        happened to expire, which is not what anyone means by the word.
        """
        device = (
            self.session.query(Device).filter_by(device_id=device_id, account_id=account_id).first()
        )
        if device is None or device.revoked_at is not None:
            return None
        now = datetime.now(UTC)
        device.revoked_at = now
        for row in (
            self.session.query(Session)
            .filter_by(account_id=account_id, device_id=device_id, revoked_at=None)
            .all()
        ):
            row.revoked_at = now
        self._log_event(account_id, "device_revoked", device_id=device_id)
        self.session.flush()
        return device

    # --- pairing ------------------------------------------------------------------------

    def issue_pairing_code(
        self, account_id: str, expires_in_minutes: int = PAIRING_CODE_MINUTES
    ) -> PairingCode:
        """Create a pairing code for adding a new device, and return the whole row."""
        expires_at = datetime.now(UTC) + timedelta(minutes=expires_in_minutes)
        pairing = PairingCode(
            account_id=account_id,
            code=generate_pairing_code(),
            expires_at=expires_at,
        )
        self.session.add(pairing)
        self.session.flush()

        self._log_event(account_id, "pairing_code_generated")

        return pairing

    def create_pairing_code(
        self, account_id: str, expires_in_minutes: int = PAIRING_CODE_MINUTES
    ) -> str:
        """Create a pairing code for adding a new device."""
        return self.issue_pairing_code(account_id, expires_in_minutes).code

    def validate_pairing_code(self, code: str) -> PairingCode | None:
        """Validate and return a pairing code."""
        pairing = self.session.query(PairingCode).filter_by(code=code).first()

        if not pairing:
            self._count_failed_attempt()
            return None

        # Check if already used
        if pairing.used_at:
            self._log_event(pairing.account_id, "pairing_code_reused", details=f"code={code}")
            return None

        # Check if expired
        if datetime.now(UTC) > _aware(pairing.expires_at):
            self._log_event(pairing.account_id, "pairing_code_expired", details=f"code={code}")
            return None

        if pairing.failed_attempts >= MAX_PAIRING_ATTEMPTS:
            self._log_event(pairing.account_id, "pairing_code_burned", details=f"code={code}")
            return None

        return pairing

    def _count_failed_attempt(self) -> None:
        """Charge one wrong guess to every code currently alive.

        This is what keeps eight digits sufficient. A guesser cannot aim at a particular code,
        so each live code need only survive `MAX_PAIRING_ATTEMPTS` wrong guesses in its short
        life before it stops being redeemable — and the owner generates another.
        """
        now = datetime.now(UTC)
        for row in self.session.query(PairingCode).filter_by(used_at=None).all():
            if now <= _aware(row.expires_at):
                row.failed_attempts += 1
        self.session.flush()

    def use_pairing_code(self, code: str) -> bool:
        """Mark a pairing code as used."""
        pairing = self.session.query(PairingCode).filter_by(code=code).first()

        if not pairing:
            return False

        pairing.used_at = datetime.now(UTC)
        self.session.flush()

        self._log_event(pairing.account_id, "pairing_code_used", details=f"code={code}")

        return True

    def redeem_pairing_code(
        self, code: str, device_id: str, device_name: str = ""
    ) -> tuple[Device, str] | None:
        """Exchange a pairing code for a device registration and a session of its own.

        This is the whole of what a code buys: one device, one session. The code is spent
        before the session is issued, so two devices racing on the same code cannot both win.
        """
        pairing = self.validate_pairing_code(code.strip())
        if pairing is None:
            return None
        account_id = pairing.account_id
        self.use_pairing_code(pairing.code)

        device = self.get_device(device_id)
        if device is None:
            device = self.add_device(account_id, device_id, device_name)
        elif device.account_id != account_id:
            # This install is already someone else's device. Moving it silently would take it
            # off the first account without telling anyone.
            return None
        else:
            device.revoked_at = None
            device.last_seen = datetime.now(UTC)
            if device_name:
                device.device_name = device_name

        token = self.create_session(
            account_id, device_id=device.device_id, days=DEVICE_SESSION_DAYS
        )
        self._log_event(account_id, "device_paired", device_id=device.device_id)
        self.session.flush()
        return device, token

    # --- signing in with a provider -----------------------------------------------------

    def start_oauth_flow(self, provider: str, redirect_uri: str) -> tuple[str, str]:
        """Record a flow and return its `state` and PKCE verifier."""
        state, verifier = oauth.new_state(), oauth.new_verifier()
        self.session.add(
            OAuthFlow(
                state=state,
                provider=provider,
                code_verifier=verifier,
                redirect_uri=redirect_uri,
                expires_at=datetime.now(UTC) + timedelta(minutes=oauth.FLOW_LIFETIME_MINUTES),
            )
        )
        self.session.flush()
        return state, verifier

    def take_oauth_flow(self, state: str) -> OAuthFlow | None:
        """Look up and spend a flow. A state we did not issue, or one already used, is None."""
        flow = self.session.query(OAuthFlow).filter_by(state=state).first()
        if flow is None or flow.used_at is not None:
            return None
        if datetime.now(UTC) > _aware(flow.expires_at):
            return None
        flow.used_at = datetime.now(UTC)
        self.session.flush()
        return flow

    def resolve_oauth_account(
        self, provider: str, subject: str, email: str | None, email_verified: bool
    ) -> tuple[Account | None, str | None]:
        """Find, link or create the account this provider identity belongs to.

        Returns `(account, None)` or `(None, reason)`. The order matters:

        1. A match on (provider, subject) is the same person signing in again. The provider's
           own id is the key, never the address — an address can be changed at the provider,
           and at some providers reassigned to somebody else entirely.
        2. Otherwise an address the provider has *verified* may join an existing account that
           has no provider linked. Linking on an unverified address would let anyone who put
           `you@example.com` into a provider profile walk into your account.
        3. Otherwise a new account. An unverified address is dropped rather than stored,
           because the address column is unique: keeping it would let a provider identity
           squat an address its owner could then never register.
        """
        existing = self.get_account_by_oauth(provider, subject)
        if existing is not None:
            return existing, None

        if email and email_verified:
            by_email = self.get_account_by_email(email)
            if by_email is not None:
                if by_email.oauth_provider and by_email.oauth_id != subject:
                    return None, (
                        f"That address already signs in with {by_email.oauth_provider.title()}. "
                        f"Use that, or sign in with your password."
                    )
                by_email.oauth_provider = provider
                by_email.oauth_id = subject
                if by_email.email_verified_at is None:
                    by_email.email_verified_at = datetime.now(UTC)
                self._log_event(by_email.account_id, "oauth_linked", details=f"provider={provider}")
                self.session.flush()
                return by_email, None

        account = self.create_account(
            email=email if email_verified else None,
            oauth_provider=provider,
            oauth_id=subject,
        )
        if email and email_verified:
            account.email_verified_at = datetime.now(UTC)
        self.session.flush()
        return account, None

    def issue_handoff(self, flow: OAuthFlow, account_id: str) -> str:
        """Attach a single-use handoff secret to a finished flow, and return it once.

        This exists so the session token never travels in a URL. The handoff does, but it is
        worth one POST within two minutes and nothing afterwards.
        """
        token, token_hash = tokens.new_token()
        flow.account_id = account_id
        flow.handoff_hash = token_hash
        flow.handoff_expires_at = datetime.now(UTC) + timedelta(
            seconds=oauth.HANDOFF_LIFETIME_SECONDS
        )
        self.session.flush()
        return token

    def redeem_handoff(self, token: str) -> tuple[Account, str] | None:
        """Swap a handoff for a real session. Single use."""
        flow = (
            self.session.query(OAuthFlow).filter_by(handoff_hash=tokens.hash_token(token)).first()
        )
        if flow is None or flow.account_id is None or flow.handoff_expires_at is None:
            return None
        if datetime.now(UTC) > _aware(flow.handoff_expires_at):
            return None

        account = self.get_account(flow.account_id)
        if account is None:
            return None

        # Spent on first use, so a handoff left in browser history is worth nothing.
        flow.handoff_hash = None
        flow.handoff_expires_at = None
        session_token = self.create_session(account.account_id, days=WEB_SESSION_DAYS)
        self._log_event(account.account_id, "sign_in", details=f"provider={flow.provider}")
        self.session.flush()
        return account, session_token

    # --- audit --------------------------------------------------------------------------

    def _log_event(
        self,
        account_id: str,
        event_type: str,
        device_id: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        details: str | None = None,
    ) -> None:
        """Log an audit event."""
        event = AuditEvent(
            account_id=account_id,
            event_type=event_type,
            device_id=device_id,
            ip_address=ip_address or self.ip_address,
            user_agent=user_agent or self.user_agent,
            details=details,
        )
        self.session.add(event)
        self.session.flush()

    def list_audit_events(self, account_id: str, limit: int = 100) -> list[AuditEvent]:
        return (
            self.session.query(AuditEvent)
            .filter_by(account_id=account_id)
            .order_by(AuditEvent.created_at.desc())
            .limit(limit)
            .all()
        )
