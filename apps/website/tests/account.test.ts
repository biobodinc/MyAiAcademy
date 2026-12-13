// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
import { describe, expect, it } from "vitest";

import { normaliseAccountApi } from "@/lib/account";

describe("normaliseAccountApi", () => {
  it("takes the origin as documented", () => {
    expect(normaliseAccountApi("https://accounts.example.com")).toBe(
      "https://accounts.example.com",
    );
  });

  it("accepts a base that already ends in /api, which used to build /api/api/...", () => {
    expect(normaliseAccountApi("https://accounts.example.com/api")).toBe(
      "https://accounts.example.com",
    );
    expect(normaliseAccountApi("https://accounts.example.com/api/")).toBe(
      "https://accounts.example.com",
    );
  });

  it("tolerates stray whitespace and trailing slashes from a pasted value", () => {
    expect(normaliseAccountApi("  https://accounts.example.com//  ")).toBe(
      "https://accounts.example.com",
    );
  });

  it("is empty when unset, which is what turns the account pages off", () => {
    expect(normaliseAccountApi(undefined)).toBe("");
    expect(normaliseAccountApi("   ")).toBe("");
  });

  it("leaves a path that merely contains api alone", () => {
    expect(normaliseAccountApi("https://example.com/apiary")).toBe("https://example.com/apiary");
  });
});
