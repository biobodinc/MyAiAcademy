// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
/**
 * Agreeing to the terms when an account is created.
 *
 * What is actually being tested is that the notice cannot quietly go missing: it has to sit
 * next to the button that creates the account, name both documents, and link to pages that
 * exist. A sentence nobody renders is the same as no sentence at all.
 */
import { render, screen } from "@testing-library/react";
import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it, vi } from "vitest";

import { SignUpForm } from "@/app/sign-up/SignUpForm";
import { TermsAgreement } from "@/components/Form";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

describe("the terms notice", () => {
  it("names both documents and links to them", () => {
    render(<TermsAgreement action="creating an account" />);

    expect(screen.getByRole("link", { name: "Terms of Service" })).toHaveAttribute(
      "href",
      "/legal/terms",
    );
    expect(screen.getByRole("link", { name: "Privacy Policy" })).toHaveAttribute(
      "href",
      "/legal/privacy",
    );
  });

  it("reads as a sentence about the act being taken", () => {
    render(<TermsAgreement action="continuing with a provider" />);

    expect(screen.getByText(/By continuing with a provider you agree to the/)).toBeInTheDocument();
  });

  it("points at pages that exist in this repo", () => {
    // A link to a 404 is worse than no link: it is a claim that the terms were available.
    const page = (path: string) => fileURLToPath(new URL(path, import.meta.url));
    expect(existsSync(page("../app/legal/terms/page.tsx"))).toBe(true);
    expect(existsSync(page("../app/legal/privacy/page.tsx"))).toBe(true);
  });
});

describe("the sign-up form", () => {
  it("shows the agreement next to the button that creates the account", () => {
    render(<SignUpForm />);

    const button = screen.getByRole("button", { name: "Create account" });
    const notice = screen.getByText(/you agree to the/);

    expect(notice).toBeInTheDocument();
    // Adjacent in the DOM, not merely somewhere on the page: a notice at the far end of a
    // long page is the pattern courts keep throwing out.
    expect(button.parentElement).toBe(notice.parentElement);
    expect(button.compareDocumentPosition(notice) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("says creating an account, not something vaguer", () => {
    render(<SignUpForm />);

    expect(screen.getByText(/By creating an account you agree to the/)).toBeInTheDocument();
  });
});
