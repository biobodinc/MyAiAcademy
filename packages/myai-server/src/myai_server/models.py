# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""Database models for the central account server."""

from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Account(Base):
    """A user account on the central server."""

    __tablename__ = "accounts"

    account_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    """16-digit random account identifier, human-readable."""

    email: Mapped[str] = mapped_column(String(255), nullable=True, unique=True)
    """Email address (nullable if using OAuth only)."""

    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    """Hashed password (nullable if using OAuth)."""

    oauth_provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    """OAuth provider: 'google', 'apple', 'facebook'."""

    oauth_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    """OAuth provider's user ID."""

    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    """When the address was proven. None means the sign-up link has not been followed yet."""

    two_factor_enabled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    """When a second factor was turned on. None means a password alone signs this account in.

    A timestamp rather than a boolean because the audit log should be able to say *when* the
    protection on an account changed, and a bare flag throws that away the moment it flips.
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    devices: Mapped[list["Device"]] = relationship(
        "Device", back_populates="account", cascade="all, delete-orphan"
    )
    pairing_codes: Mapped[list["PairingCode"]] = relationship(
        "PairingCode", back_populates="account", cascade="all, delete-orphan"
    )
    audit_events: Mapped[list["AuditEvent"]] = relationship(
        "AuditEvent", back_populates="account", cascade="all, delete-orphan"
    )
    sessions: Mapped[list["Session"]] = relationship(
        "Session", back_populates="account", cascade="all, delete-orphan"
    )
    email_verifications: Mapped[list["EmailVerification"]] = relationship(
        "EmailVerification", back_populates="account", cascade="all, delete-orphan"
    )

    password_resets: Mapped[list["PasswordReset"]] = relationship(
        "PasswordReset", back_populates="account", cascade="all, delete-orphan"
    )

    two_factor_challenges: Mapped[list["TwoFactorChallenge"]] = relationship(
        "TwoFactorChallenge", back_populates="account", cascade="all, delete-orphan"
    )

    recovery_codes: Mapped[list["RecoveryCode"]] = relationship(
        "RecoveryCode", back_populates="account", cascade="all, delete-orphan"
    )


class Device(Base):
    """A device linked to an account."""

    __tablename__ = "devices"

    device_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    """Installation-specific device ID (from sync_identity.install_id)."""

    account_id: Mapped[str] = mapped_column(
        String(16), ForeignKey("accounts.account_id"), nullable=False
    )
    """Account this device belongs to."""

    device_name: Mapped[str] = mapped_column(String(255), default="Unnamed device")
    """User-friendly name (e.g., 'My MacBook', 'iPhone')."""

    last_seen: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    """When this device was cut off. Revoked devices are kept, not deleted, so that the
    audit log still has something to point at and so a name cannot be quietly reused."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )

    account: Mapped["Account"] = relationship("Account", back_populates="devices")


class PairingCode(Base):
    """Temporary 8-digit code for adding a new device to an account."""

    __tablename__ = "pairing_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    account_id: Mapped[str] = mapped_column(
        String(16), ForeignKey("accounts.account_id"), nullable=False
    )

    code: Mapped[str] = mapped_column(String(8), nullable=False, unique=True)
    """8-digit pairing code, single-use."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    """Code expires after 10 minutes."""

    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    """When the code was used (None if unused)."""

    failed_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    """Wrong guesses seen while this code was alive — not wrong guesses *at* this code.

    Someone guessing does not know which codes exist, so every wrong guess is an attempt at
    all of them. Counting it against each live code caps the total guesses any one code has to
    survive, which eight digits alone would not do at machine speed."""

    account: Mapped["Account"] = relationship("Account", back_populates="pairing_codes")


class AuditEvent(Base):
    """Audit log of account activities."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    account_id: Mapped[str] = mapped_column(
        String(16), ForeignKey("accounts.account_id"), nullable=False
    )

    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    """Event type: 'sign_up', 'sign_in', 'device_added', 'device_revoked', and so on."""

    device_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    """Device involved in the event (if applicable)."""

    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    """IP address of the request (IPv4 or IPv6)."""

    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)
    """User-Agent header from the request."""

    details: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    """Additional event details (JSON-serialized if needed)."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )

    account: Mapped["Account"] = relationship("Account", back_populates="audit_events")


class Session(Base):
    """A signed-in session. The token itself is never stored — only its SHA-256."""

    __tablename__ = "sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)

    account_id: Mapped[str] = mapped_column(
        String(16), ForeignKey("accounts.account_id"), nullable=False, index=True
    )

    device_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    """The device this session belongs to, when it was created by pairing rather than by
    signing in on the website."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    """Set by signing out, or by revoking the device this session belongs to."""

    account: Mapped["Account"] = relationship("Account", back_populates="sessions")


class EmailVerification(Base):
    """A single-use link proving that whoever signed up can read that inbox.

    Kept in its own table rather than as columns on the account so that a re-send does not
    overwrite the outstanding link, and so a later change of address can be verified without
    disturbing the address already in use.
    """

    __tablename__ = "email_verifications"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)

    account_id: Mapped[str] = mapped_column(
        String(16), ForeignKey("accounts.account_id"), nullable=False, index=True
    )

    email: Mapped[str] = mapped_column(String(255), nullable=False)
    """The address being proven, recorded here so a pending link cannot be redirected by
    changing the address on the account after the fact."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    account: Mapped["Account"] = relationship("Account", back_populates="email_verifications")


class PasswordReset(Base):
    """A single-use link that lets someone who has lost their password set a new one.

    A separate table from `email_verifications` despite the identical shape, because the two
    tokens are not interchangeable and must never be: a verification link proves an inbox, a
    reset link *replaces a credential*. One table with a `purpose` column would make the
    difference a value rather than a type, and the failure mode of getting that wrong is that
    a confirmation link emailed to a brand-new account can be redeemed to take over an
    existing one.

    `email` records the address the link was sent to, so that a reset issued for an address
    that has since been changed proves nothing and is refused.
    """

    __tablename__ = "password_resets"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)

    account_id: Mapped[str] = mapped_column(
        String(16), ForeignKey("accounts.account_id"), nullable=False, index=True
    )

    email: Mapped[str] = mapped_column(String(255), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True
    )
    """Indexed because the throttle reads the most recent one for an account on every
    request to the forgot-password endpoint."""

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    account: Mapped["Account"] = relationship("Account", back_populates="password_resets")


class TwoFactorChallenge(Base):
    """A sign-in that has got past the password and is waiting on the emailed code.

    This row *is* the half-finished sign-in. The password has already been checked when it is
    written, so the challenge token it carries is a real credential — hold it and the right
    six digits and you are in. Hence the same handling as every other bearer secret here:
    stored as a hash, single use, short lived.

    The code is hashed too, which is worth a word because six digits is a small space and a
    hash of it is trivially reversible by trying all million. That is not what the hashing is
    for. It is for the case where this table is read but not written — a backup, a replica, a
    log of a query — where the attacker still has to find the matching account and spend the
    attempts before the row expires. `failed_attempts` is the control that actually stops
    guessing; the hash just removes the free gift of a plaintext code sitting in a dump.
    """

    __tablename__ = "two_factor_challenges"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)

    account_id: Mapped[str] = mapped_column(
        String(16), ForeignKey("accounts.account_id"), nullable=False, index=True
    )

    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    failed_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    """Wrong codes entered against this challenge. A handful of tries, then it is dead and
    the password has to be presented again — which is what keeps a million-code space from
    being searchable."""

    account: Mapped["Account"] = relationship("Account", back_populates="two_factor_challenges")


class RecoveryCode(Base):
    """One single-use way back in for someone who cannot receive the emailed code.

    Codes are shown once, at the moment two-factor is turned on, and stored only as hashes —
    so this table cannot be read back into a working set, and a lost code is lost rather than
    recoverable. Unlike the six-digit challenge code, these are long enough that the hash is
    doing real work on its own.

    They exist because the second factor here is an inbox, and an inbox can fail in ways the
    account holder did not choose: a provider outage, a forwarding loop, a spam filter that
    starts eating these one Tuesday. Without a way around that, turning on two-factor would
    mean accepting a small chance of losing the account outright, and a security feature
    people are afraid to enable protects nobody.
    """

    __tablename__ = "recovery_codes"

    code_hash: Mapped[str] = mapped_column(String(64), primary_key=True)

    account_id: Mapped[str] = mapped_column(
        String(16), ForeignKey("accounts.account_id"), nullable=False, index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )

    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    """Spent codes are kept rather than deleted, so the account page can say how many are
    left and the audit log has something to point at."""

    account: Mapped["Account"] = relationship("Account", back_populates="recovery_codes")


class OAuthFlow(Base):
    """One sign-in-with-a-provider attempt, from the first click to the handoff.

    The row is the `state` parameter: issued here, looked up on the callback, and spent. A
    callback carrying a state with no row is not a flow this server started.

    After a successful callback it also carries the handoff — a second single-use secret,
    stored hashed, that the website exchanges for a session. That exists so no session token
    ever travels in a URL, where it would land in browser history and any referrer.
    """

    __tablename__ = "oauth_flows"

    state: Mapped[str] = mapped_column(String(64), primary_key=True)

    provider: Mapped[str] = mapped_column(String(50), nullable=False)

    code_verifier: Mapped[str] = mapped_column(String(128), nullable=False)
    """The PKCE verifier. Never leaves this server; its challenge went to the provider."""

    redirect_uri: Mapped[str] = mapped_column(String(512), nullable=False)
    """Recorded so the token exchange presents exactly what the authorize call did, which
    the provider checks."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    handoff_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    handoff_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    account_id: Mapped[str | None] = mapped_column(
        String(16), ForeignKey("accounts.account_id"), nullable=True
    )
    """Filled in once the callback has resolved which account this sign-in belongs to."""
