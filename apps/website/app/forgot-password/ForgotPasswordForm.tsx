// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
"use client";

import Link from "next/link";
import { useState } from "react";

import { Field, Notice, SubmitButton } from "@/components/Form";
import { ApiError, api } from "@/lib/account";

/**
 * Asking for a reset link.
 *
 * The server answers identically whether or not the address has an account, so this page
 * shows what it said and adds nothing. In particular it does not say "check your inbox" —
 * that would be a claim the response deliberately refuses to make, and on an address with no
 * account it would be false. The wording comes back from the server for exactly that reason:
 * one place decides how much is admitted, rather than two that can drift.
 */
export function ForgotPasswordForm() {
  const [sent, setSent] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError(null);
    setBusy(true);
    try {
      const result = await api.forgotPassword(String(form.get("email") ?? ""));
      setSent(result.detail);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }

  if (sent !== null) {
    return (
      <div className="space-y-5">
        <Notice kind="info">{sent}</Notice>
        <p className="text-sm text-fg-muted">
          It can take a minute, and it may land in spam. Asking again straight away sends nothing —
          there is a short wait between links so this page cannot be used to flood someone
          else&apos;s inbox.
        </p>
        <div className="flex flex-wrap gap-x-5 gap-y-2 text-sm">
          <button
            type="button"
            onClick={() => setSent(null)}
            className="text-accent underline underline-offset-4"
          >
            Use a different address
          </button>
          <Link href="/sign-in" className="text-fg-muted underline underline-offset-4">
            Back to sign in
          </Link>
        </div>
      </div>
    );
  }

  return (
    <form onSubmit={onSubmit} className="space-y-5">
      <Field
        label="Email"
        name="email"
        type="email"
        autoComplete="email"
        required
        hint="The address on the account."
      />
      {error ? <Notice kind="error">{error}</Notice> : null}
      <SubmitButton busy={busy}>Send a reset link</SubmitButton>
      <p className="text-sm text-fg-muted">
        Remembered it?{" "}
        <Link href="/sign-in" className="text-accent underline underline-offset-4">
          Sign in
        </Link>
      </p>
    </form>
  );
}
