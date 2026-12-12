// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
import type { Metadata } from "next";
import { Suspense } from "react";

import { NoAccountServer } from "@/components/Form";
import { accountsAvailable } from "@/lib/account";

import { ResetPassword } from "./ResetPassword";

export const metadata: Metadata = {
  title: "Set a new password",
  robots: { index: false, follow: false },
};

export default function ResetPasswordPage() {
  return (
    <div className="mx-auto max-w-md">
      <header className="ruled animate-rise">
        <p className="eyebrow text-accent">Account</p>
        <h1 className="display mt-4 text-4xl sm:text-5xl">Set a new password</h1>
        <p className="mt-6 text-fg-muted">
          Every device signed in to this account will be signed out, including this browser if it
          was. You will be signed back in here once the new password is set.
        </p>
      </header>
      <div className="mt-10">
        {accountsAvailable() ? (
          // `useSearchParams` reads the token, and a statically rendered page has no query
          // string until it reaches the browser — hence the boundary.
          <Suspense fallback={<p className="text-fg-muted">Reading your link…</p>}>
            <ResetPassword />
          </Suspense>
        ) : (
          <NoAccountServer />
        )}
      </div>
    </div>
  );
}
