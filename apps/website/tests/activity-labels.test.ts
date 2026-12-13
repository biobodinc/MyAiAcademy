// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
import { describe, expect, it } from "vitest";

import { LABELS } from "@/app/account/Activity";

/**
 * Every event type the account server can write.
 *
 * Kept by hand because the server is Python and this is a browser test, so there is nothing
 * to import. Regenerate it from the repo root with:
 *
 *     grep -rhoP '_log_event\(\s*[^,]+,\s*"\K[a-z_]+' packages/myai-server/src | sort -u
 *
 * — and note that the grep misses the two written as a conditional in `enable_two_factor`,
 * which are the last two entries here.
 */
const SERVER_EVENTS = [
  "device_added",
  "device_paired",
  "device_renamed",
  "device_revoked",
  "email_verification_expired",
  "email_verified",
  "oauth_linked",
  "pairing_code_burned",
  "pairing_code_expired",
  "pairing_code_generated",
  "pairing_code_reused",
  "pairing_code_used",
  "password_changed",
  "password_reset",
  "password_reset_expired",
  "password_reset_requested",
  "recovery_code_failed",
  "sign_in",
  "sign_in_failed",
  "sign_out",
  "sign_up",
  "two_factor_disabled",
  "two_factor_failed",
  "two_factor_requested",
  "two_factor_enabled",
  "recovery_codes_regenerated",
];

describe("the activity log reads as English", () => {
  it("has a label for every event the server writes", () => {
    const missing = SERVER_EVENTS.filter((event) => !(event in LABELS));
    expect(missing).toEqual([]);
  });

  it("never falls back to the raw identifier for a known event", () => {
    // The fallback is `event.event_type`, so a missing label shows up as snake_case on the
    // page rather than as an error. This catches a label that was added but left as one.
    const rawLooking = SERVER_EVENTS.filter((event) => LABELS[event] === event);
    expect(rawLooking).toEqual([]);
  });

  it("labels nothing the server cannot write", () => {
    // A stale label is a smaller problem than a missing one, but it is still a sign that an
    // event was renamed and only half the rename landed.
    const orphans = Object.keys(LABELS).filter((key) => !SERVER_EVENTS.includes(key));
    expect(orphans).toEqual([]);
  });
});
