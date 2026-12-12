// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
import type { Metadata } from "next";

import { NoAccountServer } from "@/components/Form";
import { accountsAvailable } from "@/lib/account";

import { ForgotPasswordForm } from "./ForgotPasswordForm";

export const metadata: Metadata = {
  title: "Reset your password",
  // Nothing here is worth finding in a search result, and a reset page that ranks is a
  // reset page that gets probed.
  robots: { index: false, follow: false },
};

export default function ForgotPasswordPage() {
  return (
    <div className="mx-auto max-w-md">
      <header className="ruled animate-rise">
        <p className="eyebrow text-accent">Account</p>
        <h1 className="display mt-4 text-4xl sm:text-5xl">Reset your password</h1>
        <p className="mt-6 text-fg-muted">
          We will send a link that lets you set a new one. Following it signs out every device
          currently signed in to the account — which is the point, if you are resetting because you
          think someone else got in.
        </p>
      </header>
      <div className="mt-10">
        {accountsAvailable() ? <ForgotPasswordForm /> : <NoAccountServer />}
      </div>
    </div>
  );
}
