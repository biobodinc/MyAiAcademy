// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
/**
 * The regression this guards: the sidebar pill was the literal text "MyAI running locally"
 * with `tone="success"`, hard-coded. It said that while the service was starting, and it
 * went on saying it after the service had died — which is the one moment a status pill has
 * any job to do.
 */
import { describe, expect, it } from "vitest";

import { servicePillFor } from "./servicePill";

describe("servicePillFor", () => {
  it("reports a running service", () => {
    expect(servicePillFor({ kind: "running", base_url: "http://127.0.0.1:41337", pid: 1 })).toEqual(
      { tone: "success", label: "MyAI running locally" },
    );
  });

  it("reports a stopped service rather than claiming it is running", () => {
    const pill = servicePillFor({ kind: "failed", error: "the service exited (code Some(0))" });
    expect(pill.tone).toBe("danger");
    expect(pill.label).not.toMatch(/running/i);
  });

  it("does not claim success while the service is still starting", () => {
    expect(servicePillFor({ kind: "starting" }).tone).toBe("warning");
    expect(servicePillFor(undefined).tone).toBe("warning");
  });
});
