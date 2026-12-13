// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
"use client";

import { useEffect, useState } from "react";

import { type AuditEvent, api } from "@/lib/account";

/**
 * Event names are stored as identifiers; these are the same facts in plain words.
 *
 * Every event the server can write needs an entry. The fallback prints the raw identifier,
 * which does not crash anything and is exactly why a gap here goes unnoticed — an account
 * page that says `two_factor_requested` to somebody checking whether their account has been
 * touched is not telling them anything. `tests/activity-labels.test.ts` holds the server's
 * list and fails when one is missing.
 */
export const LABELS: Record<string, string> = {
  sign_up: "Account created",
  sign_in: "Signed in",
  sign_in_failed: "Wrong password",
  sign_out: "Signed out",
  password_changed: "Password changed",
  email_verified: "Email confirmed",
  email_verification_expired: "Confirmation link had expired",
  device_added: "Device added",
  device_paired: "Device paired",
  device_renamed: "Device renamed",
  device_revoked: "Device revoked",
  pairing_code_generated: "Pairing code created",
  pairing_code_used: "Pairing code used",
  pairing_code_reused: "Pairing code used again and refused",
  pairing_code_expired: "Pairing code had expired",
  pairing_code_burned: "Pairing code stopped after too many wrong guesses",
  password_reset_requested: "Password reset link sent",
  password_reset: "Password reset",
  password_reset_expired: "Reset link had expired",
  oauth_linked: "Signed in with a provider",
  two_factor_enabled: "Two-step sign-in turned on",
  two_factor_disabled: "Two-step sign-in turned off",
  two_factor_requested: "Sign-in code sent",
  two_factor_failed: "Wrong sign-in code",
  recovery_code_failed: "Wrong recovery code",
  recovery_codes_regenerated: "New recovery codes issued",
};

export function Activity({ token }: { token: string }) {
  const [events, setEvents] = useState<AuditEvent[] | null>(null);

  useEffect(() => {
    api
      .activity(token)
      .then(setEvents)
      .catch(() => setEvents([]));
  }, [token]);

  if (events === null) return <p className="mt-6 text-fg-muted">Loading…</p>;
  if (events.length === 0) return <p className="mt-6 text-fg-muted">Nothing recorded yet.</p>;

  return (
    <ul className="mt-6 border-t border-border">
      {events.map((event, i) => (
        <li
          key={`${event.created_at}-${i}`}
          className="flex flex-col gap-1 border-b border-border py-3 sm:flex-row sm:items-baseline sm:justify-between sm:gap-6"
        >
          <span>{LABELS[event.event_type] ?? event.event_type}</span>
          <span className="datum shrink-0 text-fg-muted">
            {new Date(event.created_at).toLocaleString()}
            {event.ip_address ? ` · ${event.ip_address}` : ""}
          </span>
        </li>
      ))}
    </ul>
  );
}
