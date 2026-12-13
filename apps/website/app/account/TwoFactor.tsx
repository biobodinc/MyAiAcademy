// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
"use client";

import { useEffect, useState } from "react";

import { Notice } from "@/components/Form";
import { ApiError, api, type TwoFactorStatus } from "@/lib/account";

function message(caught: unknown): string {
  return caught instanceof ApiError ? caught.message : "Something went wrong. Try again.";
}

function Button({
  children,
  onClick,
  busy,
  tone = "normal",
}: {
  children: React.ReactNode;
  onClick: () => void;
  busy?: boolean;
  tone?: "normal" | "quiet";
}) {
  const base = "rounded-sharp px-5 py-2.5 font-medium transition-colors disabled:opacity-50";
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={busy}
      className={
        tone === "quiet"
          ? `${base} border border-border hover:border-fg`
          : `${base} border border-fg hover:bg-fg hover:text-bg`
      }
    >
      {busy ? "Working…" : children}
    </button>
  );
}

/**
 * The recovery codes, shown the once.
 *
 * Deliberately hard to walk past. Only hashes are stored, so this panel is the single
 * moment these exist in readable form — a page that showed them in a toast next to a
 * "Done" button would be a page that loses them, and someone who has lost their codes does
 * not find that out until the day the email stops arriving.
 */
function RecoveryCodes({
  codes,
  detail,
  onClose,
}: {
  codes: string[];
  detail: string;
  onClose: () => void;
}) {
  const [copied, setCopied] = useState(false);
  const asText = codes.join("\n");

  return (
    <div className="mt-6 border-l-2 border-accent py-1 pl-5">
      <p className="datum text-accent uppercase">Your recovery codes</p>
      <p className="mt-2 max-w-xl text-sm text-fg-muted">{detail}</p>
      <ul className="datum mt-4 grid max-w-md grid-cols-2 gap-x-8 gap-y-1">
        {codes.map((code) => (
          <li key={code}>{code}</li>
        ))}
      </ul>
      <div className="mt-5 flex flex-wrap gap-3">
        <Button
          tone="quiet"
          onClick={() => {
            navigator.clipboard
              ?.writeText(asText)
              .then(() => setCopied(true))
              .catch(() => setCopied(false));
          }}
        >
          {copied ? "Copied" : "Copy"}
        </Button>
        <Button tone="quiet" onClick={onClose}>
          I have saved them
        </Button>
      </div>
    </div>
  );
}

export function TwoFactor({ token, emailVerified }: { token: string; emailVerified: boolean }) {
  const [status, setStatus] = useState<TwoFactorStatus | null>(null);
  const [codes, setCodes] = useState<{ codes: string[]; detail: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .twoFactor(token)
      .then(setStatus)
      .catch((caught) => setError(message(caught)));
  }, [token]);

  async function run(work: () => Promise<void>) {
    setError(null);
    setBusy(true);
    try {
      await work();
    } catch (caught) {
      setError(message(caught));
    }
    setBusy(false);
  }

  const enable = () =>
    run(async () => {
      const result = await api.enableTwoFactor(token);
      setCodes(result);
      setStatus(await api.twoFactor(token));
    });

  const disable = () =>
    run(async () => {
      await api.disableTwoFactor(token);
      setCodes(null);
      setStatus(await api.twoFactor(token));
    });

  if (!status) {
    return (
      <div className="mt-6">
        {error ? <Notice kind="error">{error}</Notice> : <p className="text-fg-muted">Loading…</p>}
      </div>
    );
  }

  return (
    <div className="mt-6 max-w-xl">
      <dl className="border-t border-border">
        <div className="flex justify-between gap-6 border-b border-border py-3">
          <dt className="text-fg-muted">Status</dt>
          <dd className="datum text-right uppercase">{status.enabled ? "On" : "Off"}</dd>
        </div>
        {status.enabled ? (
          <div className="flex justify-between gap-6 border-b border-border py-3">
            <dt className="text-fg-muted">Recovery codes left</dt>
            <dd className="datum text-right">{status.recovery_codes_remaining}</dd>
          </div>
        ) : null}
      </dl>

      {!status.enabled && !emailVerified ? (
        <p className="mt-4 text-sm text-fg-muted">
          Confirm your email address first. The code is sent there, so it has to be an address you
          can read.
        </p>
      ) : null}

      {error ? (
        <div className="mt-4">
          <Notice kind="error">{error}</Notice>
        </div>
      ) : null}

      {codes ? (
        <RecoveryCodes codes={codes.codes} detail={codes.detail} onClose={() => setCodes(null)} />
      ) : null}

      <div className="mt-6 flex flex-wrap gap-3">
        {status.enabled ? (
          <>
            <Button onClick={enable} busy={busy} tone="quiet">
              Generate new recovery codes
            </Button>
            <Button onClick={disable} busy={busy}>
              Turn off
            </Button>
          </>
        ) : (
          <Button onClick={enable} busy={busy}>
            Turn on two-step sign-in
          </Button>
        )}
      </div>
    </div>
  );
}
