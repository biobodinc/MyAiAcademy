// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Field, Notice, SubmitButton } from "@/components/Form";
import { ApiError, api, storeToken, type TwoFactorChallengeResult } from "@/lib/account";

function message(caught: unknown): string {
  return caught instanceof ApiError ? caught.message : "Something went wrong. Try again.";
}

/**
 * Signing in, in one step or two.
 *
 * The two steps are one component because they are one act: the challenge lives in state
 * between them and never touches storage. A separate `/sign-in/code` route would have to
 * put it in the URL or in `localStorage` to survive the navigation, and a half-finished
 * sign-in left lying in either place is a thing to steal — the password has already been
 * accepted by the time it exists.
 */
export function SignInForm() {
  const router = useRouter();
  const [challenge, setChallenge] = useState<TwoFactorChallengeResult | null>(null);

  return challenge ? (
    <CodeStep challenge={challenge} onDone={() => router.push("/account")} />
  ) : (
    <PasswordStep onSignedIn={() => router.push("/account")} onChallenged={setChallenge} />
  );
}

function PasswordStep({
  onSignedIn,
  onChallenged,
}: {
  onSignedIn: () => void;
  onChallenged: (challenge: TwoFactorChallengeResult) => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError(null);
    setBusy(true);
    try {
      const result = await api.signIn(
        String(form.get("email") ?? ""),
        String(form.get("password") ?? ""),
      );
      // Switch on `status`, not on whether a token came back. The server is explicit about
      // which of the two things happened and guessing from a field's presence would read a
      // future third outcome as a successful sign-in.
      if (result.status === "two_factor_required") {
        onChallenged(result);
        return;
      }
      storeToken(result.token);
      onSignedIn();
    } catch (caught) {
      setError(message(caught));
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="space-y-5">
      <Field label="Email" name="email" type="email" autoComplete="email" required />
      <Field
        label="Password"
        name="password"
        type="password"
        autoComplete="current-password"
        required
      />
      {error ? <Notice kind="error">{error}</Notice> : null}
      <SubmitButton busy={busy}>Sign in</SubmitButton>
      <div className="flex flex-wrap justify-between gap-x-6 gap-y-2 text-sm text-fg-muted">
        <p>
          No account yet?{" "}
          <Link href="/sign-up" className="text-accent underline underline-offset-4">
            Create one
          </Link>
        </p>
        <Link href="/forgot-password" className="underline underline-offset-4 hover:text-fg">
          Forgot your password?
        </Link>
      </div>
    </form>
  );
}

function CodeStep({
  challenge,
  onDone,
}: {
  challenge: TwoFactorChallengeResult;
  onDone: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [recovery, setRecovery] = useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError(null);
    setBusy(true);
    try {
      const typed = String(form.get(recovery ? "recovery_code" : "code") ?? "");
      const result = recovery
        ? await api.useRecoveryCode(challenge.challenge, typed)
        : await api.verifyTwoFactor(challenge.challenge, typed);
      storeToken(result.token);
      onDone();
    } catch (caught) {
      setError(message(caught));
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="space-y-5">
      <div className="border-l-2 border-accent py-1 pl-5">
        <p className="datum text-accent uppercase">Two-step sign-in</p>
        <p className="mt-2 max-w-md text-sm text-fg-muted">{challenge.detail}</p>
      </div>

      {recovery ? (
        <Field
          // `key` so React builds a new input rather than reusing the code box. Without it
          // the typed digits stay behind in the field after the switch.
          key="recovery"
          label="Recovery code"
          name="recovery_code"
          autoComplete="one-time-code"
          autoFocus
          spellCheck={false}
          placeholder="ABCD-EFGH-JKLM"
          hint="Using one signs you in and turns two-step sign-in off, so you can fix your email address."
          required
        />
      ) : (
        <Field
          key="code"
          label="Sign-in code"
          name="code"
          // `inputMode` rather than `type="number"`: a number input drops leading zeros and
          // grows a spinner, and a sixth of all codes start with one.
          inputMode="numeric"
          autoComplete="one-time-code"
          autoFocus
          spellCheck={false}
          placeholder="000000"
          required
        />
      )}

      {error ? <Notice kind="error">{error}</Notice> : null}
      <SubmitButton busy={busy}>
        {recovery ? "Use recovery code" : "Finish signing in"}
      </SubmitButton>

      <div className="space-y-2 text-sm text-fg-muted">
        <button
          type="button"
          onClick={() => {
            setRecovery(!recovery);
            setError(null);
          }}
          className="underline underline-offset-4 hover:text-fg"
        >
          {recovery ? "Enter the emailed code instead" : "Cannot get the email?"}
        </button>
        <p>
          We will never ask you for this code anywhere but this page. Nobody from MyAI Academy will
          ask you for it by email, message or phone.
        </p>
      </div>
    </form>
  );
}
