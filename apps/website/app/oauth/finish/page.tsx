// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
import type { Metadata } from "next";
import { Suspense } from "react";

import { Finish } from "./Finish";

export const metadata: Metadata = { title: "Signing you in" };

export default function OAuthFinishPage() {
  return (
    <div className="mx-auto max-w-md">
      <header className="ruled animate-rise">
        <p className="eyebrow text-accent">Account</p>
        <h1 className="display mt-4 text-4xl sm:text-5xl">Signing you in</h1>
      </header>
      <div className="mt-10">
        <Suspense fallback={<p className="text-fg-muted">Finishing your sign-in…</p>}>
          <Finish />
        </Suspense>
      </div>
    </div>
  );
}
