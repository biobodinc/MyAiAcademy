// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { Field, Notice, SubmitButton } from "@/components/Form";
import { ApiError, MIN_PASSWORD_LENGTH, api, storeToken } from "@/lib/account";

/**
 * Setting a new password from a link.
 *
 * The token in the query string is the credential here — there is no session, because not
 * having one is the situation this page exists for. Two consequences shape the code. The
 * token is never put in component state or logged, only read and passed through, so it is
 * not lying around in a React tree for a devtools screenshot to catch. And the confirm field
 * is checked here rather than server-side: a mistyped password that the server cheerfully
 * accepts locks someone out of the account they were in the middle of recovering, and the
 * server cannot tell the difference between a typo and an intention.
 */
export function ResetPassword() {
  const router = useRouter();
  const token = useSearchParams().get("token");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const password = String(form.get("password") ?? "");
    const confirm = String(form.get("confirm") ?? "");

    if (password !== confirm) {
      setError("Those two do not match.");
      return;
    }
    if (!token) return;

    setError(null);
    setBusy(true);
    try {
      const result = await api.resetPassword(token, password);
      storeToken(result.token);
      // `replace` rather than `push`: the back button must not return to a page whose URL
      // still carries a reset token, even a spent one.
      router.replace("/account");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong. Try again.");
      setBusy(false);
    }
  }

  if (!token) {
    return (
      <div className="space-y-5">
        <Notice kind="error">That link is missing its reset code.</Notice>
        <p className="text-sm text-fg-muted">
          Links can get cut in half by an email client.{" "}
          <Link href="/forgot-password" className="text-accent underline underline-offset-4">
            Ask for a fresh one
          </Link>
          .
        </p>
      </div>
    );
  }

  return (
    <form onSubmit={onSubmit} className="space-y-5">
      <Field
        label="New password"
        name="password"
        type="password"
        autoComplete="new-password"
        minLength={MIN_PASSWORD_LENGTH}
        required
        hint={`At least ${MIN_PASSWORD_LENGTH} characters. Length is the only rule — a phrase you can remember beats a short tangle you cannot.`}
      />
      <Field
        label="New password again"
        name="confirm"
        type="password"
        autoComplete="new-password"
        minLength={MIN_PASSWORD_LENGTH}
        required
      />
      {error ? <Notice kind="error">{error}</Notice> : null}
      <SubmitButton busy={busy}>Set the new password</SubmitButton>
      <p className="text-sm text-fg-muted">
        The link works once. If this fails, ask for{" "}
        <Link href="/forgot-password" className="text-accent underline underline-offset-4">
          a new one
        </Link>
        .
      </p>
    </form>
  );
}
