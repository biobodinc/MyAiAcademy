// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
import type { Metadata } from "next";

import { NoAccountServer } from "@/components/Form";
import { accountsAvailable } from "@/lib/account";

import { AccountView } from "./AccountView";

export const metadata: Metadata = { title: "Your account" };

export default function AccountPage() {
  return (
    <div className="mx-auto max-w-2xl">
      <header className="ruled animate-rise">
        <p className="eyebrow text-accent">Account</p>
        <h1 className="display mt-4 text-4xl sm:text-5xl">Your account</h1>
      </header>
      <div className="mt-10">{accountsAvailable() ? <AccountView /> : <NoAccountServer />}</div>
    </div>
  );
}
