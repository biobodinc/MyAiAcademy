# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""The second factor: emailed codes, and the recovery codes that stop them being a trap.

**What this protects against, stated honestly.** The second factor here is the account's
email inbox. That stops the attack that actually happens to people — a password reused on
some other site that got breached, tried here — because a password alone is no longer
enough. It does not protect against someone who already has the inbox, and it cannot: that
person can reset the password instead. So the bar this raises is "password" to "password and
inbox", which is the same bar password reset already sets, and the point is that both now
sit there rather than one of them sitting lower.

An authenticator app would raise the bar further, to something not reachable by mail at all.
That is a worthwhile thing to add later and nothing here is in its way — `two_factor_enabled_at`
says a second factor is on, not which kind.

**Why the code is six digits and not longer.** Six digits is a million possibilities, which
is only safe because the number of guesses is capped: `MAX_ATTEMPTS` wrong codes kill the
challenge and the password has to be presented again. Length is the wrong dial to turn here —
a twelve-digit code people have to copy across from their phone gets pasted wrong, and the
guessing is already stopped by the counter.
"""

from __future__ import annotations

import secrets

CODE_DIGITS = 6
"""Digits in the emailed sign-in code."""

CODE_MINUTES = 10
"""How long a challenge lives. Long enough to go and find the mail, short enough that a code
left sitting in an inbox is not still a key an hour later."""

MAX_ATTEMPTS = 5
"""Wrong codes a challenge tolerates before it dies. With a million codes this leaves a one
in two hundred thousand chance of a lucky guess, and the next attempt needs the password
again."""

RECOVERY_CODE_COUNT = 10
"""How many recovery codes are issued at once. Enough to keep some in two places."""

RECOVERY_CODE_GROUPS = 3
RECOVERY_CODE_GROUP_SIZE = 4

RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
"""Crockford-style: no I, O, 0 or 1, because these get read off a screen and typed by hand,
and a code that fails because someone saw a zero as a letter is a support ticket that teaches
nobody anything. 32 symbols over 12 characters is 60 bits, which needs no attempt counter to
be safe on its own."""


def new_code() -> str:
    """A fresh sign-in code, zero-padded to its full width.

    `randbelow` over the whole range rather than digit-by-digit, so every code from 000000 to
    999999 is equally likely — and the padding matters, because dropping a leading zero would
    quietly make some codes five digits and tell an attacker which ones.
    """
    return f"{secrets.randbelow(10**CODE_DIGITS):0{CODE_DIGITS}d}"


def new_recovery_code() -> str:
    """One recovery code, in hyphenated groups: `ABCD-EFGH-JKLM`."""
    groups = [
        "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(RECOVERY_CODE_GROUP_SIZE))
        for _ in range(RECOVERY_CODE_GROUPS)
    ]
    return "-".join(groups)


def new_recovery_codes() -> list[str]:
    return [new_recovery_code() for _ in range(RECOVERY_CODE_COUNT)]


def normalise_code(value: str) -> str:
    """Strip what a person or their password manager adds to a six-digit code.

    Spaces and hyphens, mostly — a code read aloud as "four one two, nine nine three" gets
    typed with a space in it often enough to be worth handling rather than refusing.
    """
    return "".join(character for character in value if character.isdigit())


def normalise_recovery_code(value: str) -> str:
    """Make a typed recovery code comparable to the stored one.

    Case and hyphens are presentation, not content: `abcd efgh jklm` and `ABCD-EFGH-JKLM` are
    the same code and refusing the first would be a puzzle, not a security measure.
    """
    return "".join(character for character in value.upper() if character in RECOVERY_ALPHABET)
