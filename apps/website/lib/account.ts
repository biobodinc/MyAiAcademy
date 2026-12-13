// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
/**
 * Talking to the account server from the browser.
 *
 * The account server is a separate service (`packages/myai-server`) and is not deployed
 * anywhere yet. `ACCOUNT_API` is empty unless someone sets `NEXT_PUBLIC_ACCOUNT_API` at
 * build time, and every page checks `accountsAvailable()` before offering a form. That is
 * deliberate: a sign-in box that posts into the void is worse than a page saying plainly
 * that there is nothing to sign in to, and it keeps this site honest in both configurations
 * without maintaining two versions of the truth.
 *
 * **Where the session token lives.** `localStorage`, sent as a Bearer header. The
 * alternative — an httpOnly cookie — would need credentialed CORS between this origin and
 * the API, which brings CSRF defences the server does not have yet; the server deliberately
 * sets `allow_credentials=False`. The cost is that a script injected into this page could
 * read the token, so nothing on these pages renders untrusted HTML.
 */

const TOKEN_KEY = "myai.session";

/**
 * The server's `MIN_PASSWORD_LENGTH`, repeated here because the browser cannot read it.
 *
 * One copy, imported by every form that collects a password. The server is still the
 * authority — it answers 422 on its own account — but a field that lets someone type eight
 * characters and then reports a validation error from an API is a worse way to learn the rule
 * than a hint under the box.
 */
export const MIN_PASSWORD_LENGTH = 10;

/**
 * The account server's origin, with no path.
 *
 * Every call below adds its own `/api/...`, so a value that already ends in `/api` would
 * build `/api/api/accounts/sign-in`. That is an easy thing to configure: the server's
 * routes do live under `/api`, so its base reads like one. The failure it caused was a
 * bare "Not Found" under the sign-in button with nothing to say which half was wrong, and
 * the variable is read at build time, so each guess costs a rebuild. Trimming it here
 * means both spellings work.
 */
export function normaliseAccountApi(raw: string | undefined): string {
  return (raw ?? "")
    .trim()
    .replace(/\/+$/, "")
    .replace(/\/api$/i, "");
}

export const ACCOUNT_API = normaliseAccountApi(process.env.NEXT_PUBLIC_ACCOUNT_API);

export function accountsAvailable(): boolean {
  return ACCOUNT_API.length > 0;
}

export interface Account {
  account_id: string;
  email: string | null;
  email_verified: boolean;
  oauth_provider: string | null;
  created_at: string;
  two_factor_enabled: boolean;
}

export interface Device {
  device_id: string;
  device_name: string;
  last_seen: string | null;
  created_at: string;
  revoked: boolean;
}

export interface AuditEvent {
  event_type: string;
  device_id: string | null;
  ip_address: string | null;
  created_at: string;
  details: string | null;
}

export interface OAuthProvider {
  name: string;
  label: string;
}

export interface AuthResult {
  token: string;
  account: Account;
}

/** Sign-in finished in one step. */
export interface SignedInResult extends AuthResult {
  status: "signed_in";
}

/**
 * Sign-in needs the code that was just emailed.
 *
 * There is no token in here. `challenge` names the half-finished sign-in and is useless on
 * its own — the server will not accept it as a bearer token anywhere — so holding it while
 * the person goes to read their mail costs nothing.
 */
export interface TwoFactorChallengeResult {
  status: "two_factor_required";
  challenge: string;
  expires_in_seconds: number;
  detail: string;
}

export type SignInResult = SignedInResult | TwoFactorChallengeResult;

export interface TwoFactorStatus {
  enabled: boolean;
  recovery_codes_remaining: number;
}

export interface RecoveryCodesResult {
  codes: string[];
  detail: string;
}

export interface SignUpResult extends AuthResult {
  verification_email_sent: boolean;
  detail: string;
}

/** An error carrying what the server actually said, so a form can show it verbatim. */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function storedToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    // Private windows and blocked site data both throw rather than returning null.
    return null;
  }
}

export function storeToken(token: string): void {
  try {
    window.localStorage.setItem(TOKEN_KEY, token);
  } catch {
    // Not fatal: the session still works until the tab closes.
  }
}

export function clearToken(): void {
  try {
    window.localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* nothing to clear */
  }
}

async function request<T>(
  path: string,
  init: RequestInit & { token?: string | null } = {},
): Promise<T> {
  const { token, headers, ...rest } = init;
  let response: Response;
  try {
    response = await fetch(`${ACCOUNT_API}${path}`, {
      ...rest,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...headers,
      },
    });
  } catch {
    // A network failure is not the same as a refusal, and saying "check your details"
    // when the server is unreachable sends people hunting for a problem they do not have.
    throw new ApiError(0, "Could not reach the account server. Check your connection.");
  }

  if (response.status === 204) return undefined as T;

  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body?.detail;
    throw new ApiError(
      response.status,
      typeof detail === "string" ? detail : "Something went wrong. Try again.",
    );
  }
  return body as T;
}

/** Where the browser goes to begin signing in with a provider. A top-level navigation,
 * not a fetch: the provider's consent screen has to be a real page. */
export function oauthStartUrl(provider: string): string {
  return `${ACCOUNT_API}/api/oauth/${encodeURIComponent(provider)}/start`;
}

export const api = {
  oauthProviders: () => request<OAuthProvider[]>("/api/oauth/providers"),

  redeemHandoff: (handoff: string) =>
    request<AuthResult>("/api/oauth/handoff", {
      method: "POST",
      body: JSON.stringify({ handoff }),
    }),

  signUp: (email: string, password: string) =>
    request<SignUpResult>("/api/accounts/sign-up", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  /**
   * Hand over an address and password.
   *
   * Comes back as one of two shapes — tell them apart by `status`, never by whether
   * `token` happens to be present. A check written the second way reads a missing token as
   * "not signed in" and a present one as "signed in", which is right until the day the
   * server grows a third outcome.
   */
  signIn: (email: string, password: string) =>
    request<SignInResult>("/api/accounts/sign-in", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  /** Finish a two-step sign-in with the emailed code. */
  verifyTwoFactor: (challenge: string, code: string) =>
    request<AuthResult>("/api/accounts/two-factor/verify", {
      method: "POST",
      body: JSON.stringify({ challenge, code }),
    }),

  /** Finish it with a recovery code instead, which also turns two-step sign-in off. */
  useRecoveryCode: (challenge: string, recovery_code: string) =>
    request<AuthResult>("/api/accounts/two-factor/recovery", {
      method: "POST",
      body: JSON.stringify({ challenge, recovery_code }),
    }),

  twoFactor: (token: string) => request<TwoFactorStatus>("/api/accounts/two-factor", { token }),

  /** Turn it on, or re-issue the recovery codes if it is already on. Plaintext codes come
   * back exactly once; the server keeps only hashes. */
  enableTwoFactor: (token: string) =>
    request<RecoveryCodesResult>("/api/accounts/two-factor/enable", { method: "POST", token }),

  disableTwoFactor: (token: string) =>
    request<Account>("/api/accounts/two-factor/disable", { method: "POST", token }),

  /**
   * Ask for a reset link. Succeeds whether or not the address has an account — the server
   * deliberately answers the same either way, so the `detail` it returns is the only thing
   * worth showing and the page must not add a guess of its own on top of it.
   */
  forgotPassword: (email: string) =>
    request<{ detail: string }>("/api/accounts/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),

  /** Spend a reset link. Comes back signed in, every earlier session revoked. */
  resetPassword: (token: string, new_password: string) =>
    request<AuthResult>("/api/accounts/reset-password", {
      method: "POST",
      body: JSON.stringify({ token, new_password }),
    }),

  signOut: (token: string) =>
    request<{ detail: string }>("/api/accounts/sign-out", { method: "POST", token }),

  me: (token: string) => request<Account>("/api/accounts/me", { token }),

  verifyEmail: (verificationToken: string) =>
    request<Account>("/api/accounts/verify-email", {
      method: "POST",
      body: JSON.stringify({ token: verificationToken }),
    }),

  resendVerification: (token: string) =>
    request<{ detail: string }>("/api/accounts/resend-verification", { method: "POST", token }),

  changePassword: (token: string, current_password: string, new_password: string) =>
    request<AuthResult>("/api/accounts/change-password", {
      method: "POST",
      token,
      body: JSON.stringify({ current_password, new_password }),
    }),

  activity: (token: string) => request<AuditEvent[]>("/api/accounts/activity", { token }),

  devices: (token: string) => request<Device[]>("/api/devices", { token }),

  createPairingCode: (token: string) =>
    request<{ code: string; expires_at: string; expires_in_seconds: number; note: string }>(
      "/api/devices/pairing-codes",
      { method: "POST", token },
    ),

  renameDevice: (token: string, deviceId: string, device_name: string) =>
    request<Device>(`/api/devices/${encodeURIComponent(deviceId)}`, {
      method: "PATCH",
      token,
      body: JSON.stringify({ device_name }),
    }),

  revokeDevice: (token: string, deviceId: string) =>
    request<Device>(`/api/devices/${encodeURIComponent(deviceId)}/revoke`, {
      method: "POST",
      token,
    }),
};
