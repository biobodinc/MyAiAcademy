// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
/**
 * Splitting a drive into the part MyAI occupies and the part it does not.
 *
 * Its own module because the arithmetic is where the bug was. The Storage page printed
 * "MyAI uses 0 B" above a bar four fifths full, because the bar was the whole drive and
 * the two numbers were never put in the same picture. Getting them into one needs the
 * subtraction below, and the subtraction has two edge cases worth a test rather than a
 * comment: MyAI's size and the drive's used figure are measured separately and a moment
 * apart, and a drive of unknown size must not produce NaN widths.
 */
export interface DriveShares {
  /** Bytes MyAI occupies. */
  myai: number;
  /** Bytes used on the drive by everything else. */
  others: number;
  /** Bytes free. */
  free: number;
  /** Each of the three as a percentage of the drive, for bar widths. */
  percent: { myai: number; others: number; free: number };
  /** Whether the drive is full enough that a model download is likely to fail. */
  tight: boolean;
}

export function driveShares(myai: number, used: number, total: number): DriveShares {
  // MyAI's files are on this drive, so they are part of what is used. Clamped at zero: the
  // directory walk and the volume probe do not happen at the same instant, and a stale
  // volume figure must not turn into a negative-width segment.
  const others = Math.max(0, used - myai);
  const free = Math.max(0, total - used);
  const share = (bytes: number) => (total > 0 ? Math.min(100, (bytes / total) * 100) : 0);
  return {
    myai,
    others,
    free,
    percent: { myai: share(myai), others: share(others), free: share(free) },
    tight: total > 0 && used / total > 0.9,
  };
}
