// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
import type { Metadata } from "next";

import { NoAccountServer } from "@/components/Form";
import { OAuthButtons } from "@/components/OAuthButtons";
import { accountsAvailable } from "@/lib/account";

import { SignInForm } from "./SignInForm";

export const metadata: Metadata = { title: "Sign in" };

export default function SignInPage() {
  return (
    <div className="mx-auto max-w-md">
      <header className="ruled animate-rise">
        <p className="eyebrow text-accent">Account</p>
        <h1 className="display mt-4 text-4xl sm:text-5xl">Sign in</h1>
        <p className="mt-6 text-fg-muted">
          An account is how you get installers and add more than one device. It never receives your
          conversations, memories or documents.
        </p>
      </header>
      <div className="mt-10 space-y-8">
        {accountsAvailable() ? (
          <>
            <OAuthButtons withTerms />
            <SignInForm />
          </>
        ) : (
          <NoAccountServer />
        )}
      </div>
    </div>
  );
}
