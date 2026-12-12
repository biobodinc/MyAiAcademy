// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
import { describe, expect, it } from "vitest";

import { driveShares } from "./shares";

const GB = 1024 ** 3;

describe("driveShares", () => {
  it("separates MyAI's share from the rest of the drive", () => {
    const s = driveShares(10 * GB, 80 * GB, 100 * GB);
    expect(s.others).toBe(70 * GB);
    expect(s.free).toBe(20 * GB);
    expect(s.percent.myai).toBeCloseTo(10);
    expect(s.percent.others).toBeCloseTo(70);
    expect(s.tight).toBe(false);
  });

  it("shows a fresh install on a nearly full drive as nearly none of it", () => {
    // The reported case: "MyAI uses 0 B" above a bar four fifths full.
    const s = driveShares(0, 80 * GB, 100 * GB);
    expect(s.percent.myai).toBe(0);
    expect(s.percent.others).toBeCloseTo(80);
  });

  it("never produces a negative segment when the two figures disagree", () => {
    // The volume probe and the directory walk are a moment apart, so MyAI can read as
    // larger than the drive's used total.
    const s = driveShares(90 * GB, 80 * GB, 100 * GB);
    expect(s.others).toBe(0);
    expect(s.percent.others).toBe(0);
  });

  it("warns once the drive is over nine tenths full", () => {
    expect(driveShares(GB, 90 * GB, 100 * GB).tight).toBe(false);
    expect(driveShares(GB, 91 * GB, 100 * GB).tight).toBe(true);
  });

  it("produces no NaN widths for a drive of unknown size", () => {
    const s = driveShares(5 * GB, 0, 0);
    expect(s.percent).toEqual({ myai: 0, others: 0, free: 0 });
    expect(s.tight).toBe(false);
  });

  it("clamps a share that would overflow the bar", () => {
    const s = driveShares(200 * GB, 200 * GB, 100 * GB);
    expect(s.percent.myai).toBe(100);
    expect(s.free).toBe(0);
  });
});
