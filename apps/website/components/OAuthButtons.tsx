// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
"use client";

import { useEffect, useState } from "react";

import { TermsAgreement } from "@/components/Form";
import { type OAuthProvider, api, oauthStartUrl } from "@/lib/account";

/**
 * One button per provider the server can actually use.
 *
 * The list comes from the server rather than being hard-coded, so a provider that is only
 * half configured — a client id with no secret — never appears as a button that leads to an
 * error. If none are set up, this renders nothing and the password form stands alone.
 *
 * `withTerms` exists because these buttons create an account for someone who does not have
 * one — on the sign-in page as much as the sign-up page. Sign-up carries the agreement under
 * its own button, so the notice goes here only where nothing else on the page would say it.
 * It lives *inside* this component so that it disappears along with the buttons when no
 * provider is configured, rather than leaving a sentence about creating an account hanging
 * over a page that offers no way to do it.
 */
export function OAuthButtons({ withTerms = false }: { withTerms?: boolean }) {
  const [providers, setProviders] = useState<OAuthProvider[]>([]);

  useEffect(() => {
    api
      .oauthProviders()
      .then(setProviders)
      .catch(() => setProviders([]));
  }, []);

  if (providers.length === 0) return null;

  return (
    <div className="space-y-4">
      <div className="space-y-3">
        {providers.map((provider) => (
          <a
            key={provider.name}
            href={oauthStartUrl(provider.name)}
            className="rounded-sharp block border border-fg px-6 py-3 text-center font-medium transition-colors hover:bg-fg hover:text-bg"
          >
            Continue with {provider.label}
          </a>
        ))}
      </div>
      {withTerms ? <TermsAgreement action="continuing with a provider" /> : null}
      <div className="flex items-center gap-4" aria-hidden="true">
        <span className="h-px flex-1 bg-border" />
        <span className="datum text-fg-muted uppercase">or</span>
        <span className="h-px flex-1 bg-border" />
      </div>
    </div>
  );
}
