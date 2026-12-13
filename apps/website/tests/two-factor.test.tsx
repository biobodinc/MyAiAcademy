// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
/**
 * The browser half of two-step sign-in.
 *
 * The server tests prove a password alone buys nothing. These prove the page does not then
 * undo that — by storing a challenge as though it were a session, by deciding it is signed
 * in because a field happened to be present, or by leaving the typed code in the box when
 * someone switches to a recovery code.
 */
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SignInForm } from "@/app/sign-in/SignInForm";

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace: vi.fn() }),
}));

type Reply = { status?: number; body: unknown };

const replies: Reply[] = [];
let calls: { url: string; body: unknown }[] = [];

function reply(body: unknown, status = 200) {
  replies.push({ body, status });
}

const CHALLENGE = {
  status: "two_factor_required",
  challenge: "challenge-token-abc",
  expires_in_seconds: 600,
  detail: "Enter the 6-digit code we just emailed to o****r@example.com.",
};

const ACCOUNT = {
  account_id: "1234567890123456",
  email: "owner@example.com",
  email_verified: true,
  oauth_provider: null,
  created_at: "2026-01-01T00:00:00Z",
  two_factor_enabled: true,
};

beforeEach(() => {
  replies.length = 0;
  calls = [];
  push.mockClear();
  window.localStorage.clear();
  vi.stubGlobal("fetch", (url: string, init: RequestInit) => {
    calls.push({ url, body: init.body ? JSON.parse(String(init.body)) : null });
    const next = replies.shift() ?? { status: 500, body: { detail: "no reply queued" } };
    return Promise.resolve({
      status: next.status,
      ok: (next.status ?? 200) < 400,
      json: () => Promise.resolve(next.body),
    } as Response);
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

async function signIn() {
  const user = userEvent.setup();
  render(<SignInForm />);
  await user.type(screen.getByLabelText("Email"), "owner@example.com");
  await user.type(screen.getByLabelText("Password"), "correct horse battery staple");
  await user.click(screen.getByRole("button", { name: "Sign in" }));
  return user;
}

describe("signing in when a second factor is on", () => {
  it("asks for the code instead of going to the account page", async () => {
    reply(CHALLENGE);

    await signIn();

    await screen.findByLabelText("Sign-in code");
    expect(push).not.toHaveBeenCalled();
  });

  it("never stores the challenge as a session", async () => {
    // The one that matters. A challenge in `myai.session` would be sent as a Bearer token
    // on the next page load, and the server rejecting it is the only thing between that and
    // a password-only sign-in.
    reply(CHALLENGE);

    await signIn();

    await screen.findByLabelText("Sign-in code");
    expect(window.localStorage.getItem("myai.session")).toBeNull();
  });

  it("says which inbox to look in", async () => {
    reply(CHALLENGE);

    await signIn();

    expect(await screen.findByText(/o\*{4}r@example\.com/)).toBeInTheDocument();
  });

  it("exchanges the code for a session and goes on", async () => {
    reply(CHALLENGE);
    reply({ token: "real-session-token", account: ACCOUNT });

    const user = await signIn();
    await user.type(await screen.findByLabelText("Sign-in code"), "412993");
    await user.click(screen.getByRole("button", { name: "Finish signing in" }));

    await waitFor(() => expect(push).toHaveBeenCalledWith("/account"));
    expect(window.localStorage.getItem("myai.session")).toBe("real-session-token");
    expect(calls[1]).toEqual({
      url: "/api/accounts/two-factor/verify",
      body: { challenge: "challenge-token-abc", code: "412993" },
    });
  });

  it("shows what the server said about a wrong code and stays put", async () => {
    reply(CHALLENGE);
    reply({ detail: "That code is wrong, or it has expired." }, 401);

    const user = await signIn();
    await user.type(await screen.findByLabelText("Sign-in code"), "000000");
    await user.click(screen.getByRole("button", { name: "Finish signing in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("That code is wrong");
    expect(push).not.toHaveBeenCalled();
    expect(window.localStorage.getItem("myai.session")).toBeNull();
  });
});

describe("the recovery-code way in", () => {
  it("swaps the box and says what using one costs", async () => {
    reply(CHALLENGE);

    const user = await signIn();
    await user.click(await screen.findByRole("button", { name: "Cannot get the email?" }));

    expect(screen.getByLabelText(/^Recovery code/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Sign-in code")).not.toBeInTheDocument();
    expect(screen.getByText(/turns two-step sign-in off/)).toBeInTheDocument();
  });

  it("does not carry the half-typed code across into the recovery box", async () => {
    reply(CHALLENGE);

    const user = await signIn();
    await user.type(await screen.findByLabelText("Sign-in code"), "4129");
    await user.click(screen.getByRole("button", { name: "Cannot get the email?" }));

    expect(screen.getByLabelText(/^Recovery code/)).toHaveValue("");
  });

  it("sends it to the recovery endpoint, not the code one", async () => {
    reply(CHALLENGE);
    reply({ token: "recovered-session", account: { ...ACCOUNT, two_factor_enabled: false } });

    const user = await signIn();
    await user.click(await screen.findByRole("button", { name: "Cannot get the email?" }));
    await user.type(screen.getByLabelText(/^Recovery code/), "ABCD-EFGH-JKLM");
    await user.click(screen.getByRole("button", { name: "Use recovery code" }));

    await waitFor(() => expect(push).toHaveBeenCalledWith("/account"));
    expect(calls[1]).toEqual({
      url: "/api/accounts/two-factor/recovery",
      body: { challenge: "challenge-token-abc", recovery_code: "ABCD-EFGH-JKLM" },
    });
  });

  it("goes back to the emailed code", async () => {
    reply(CHALLENGE);

    const user = await signIn();
    await user.click(await screen.findByRole("button", { name: "Cannot get the email?" }));
    await user.click(screen.getByRole("button", { name: "Enter the emailed code instead" }));

    expect(screen.getByLabelText("Sign-in code")).toBeInTheDocument();
  });
});

describe("signing in without a second factor", () => {
  it("still goes straight through", async () => {
    reply({
      status: "signed_in",
      token: "one-step-token",
      account: { ...ACCOUNT, two_factor_enabled: false },
    });

    await signIn();

    await waitFor(() => expect(push).toHaveBeenCalledWith("/account"));
    expect(window.localStorage.getItem("myai.session")).toBe("one-step-token");
  });

  it("reports a refusal without asking for a code", async () => {
    reply({ detail: "That email and password do not match an account." }, 401);

    await signIn();

    expect(await screen.findByRole("alert")).toHaveTextContent("do not match an account");
    expect(screen.queryByLabelText("Sign-in code")).not.toBeInTheDocument();
  });

  it("refuses a 503 rather than pretending to be signed in", async () => {
    // The fail-closed case: the password was right but the code could not be mailed.
    reply({ detail: "Your password was right, but the sign-in code could not be emailed." }, 503);

    await signIn();

    expect(await screen.findByRole("alert")).toHaveTextContent("could not be emailed");
    expect(window.localStorage.getItem("myai.session")).toBeNull();
    expect(push).not.toHaveBeenCalled();
  });
});
