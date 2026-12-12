// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
import type { Metadata } from "next";

import { NoAccountServer } from "@/components/Form";
import { OAuthButtons } from "@/components/OAuthButtons";
import { accountsAvailable } from "@/lib/account";

import { SignUpForm } from "./SignUpForm";

export const metadata: Metadata = { title: "Create an account" };

export default function SignUpPage() {
  return (
    <div className="mx-auto max-w-md">
      <header className="ruled animate-rise">
        <p className="eyebrow text-accent">Account</p>
        <h1 className="display mt-4 text-4xl sm:text-5xl">Create an account</h1>
        <p className="mt-6 text-fg-muted">
          We store an email address, a hashed password, and which devices you have added. Nothing
          else — your AI stays on your own computer.
        </p>
      </header>
      <div className="mt-10 space-y-8">
        {accountsAvailable() ? (
          <>
            <OAuthButtons />
            <SignUpForm />
          </>
        ) : (
          <NoAccountServer />
        )}
      </div>
    </div>
  );
}
