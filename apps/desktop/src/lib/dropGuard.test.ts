// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
import { describe, expect, it, vi } from "vitest";

import { guardAgainstDroppedFiles } from "./dropGuard";

describe("guardAgainstDroppedFiles", () => {
  it("cancels both events, because cancelling only drop still lets the webview navigate", () => {
    const listeners = new Map<string, (event: Event) => void>();
    guardAgainstDroppedFiles({
      addEventListener: ((kind: string, handler: (event: Event) => void) => {
        listeners.set(kind, handler);
      }) as Window["addEventListener"],
    });

    expect([...listeners.keys()].sort()).toEqual(["dragover", "drop"]);
    for (const handler of listeners.values()) {
      const preventDefault = vi.fn();
      handler({ preventDefault } as unknown as Event);
      expect(preventDefault).toHaveBeenCalledOnce();
    }
  });
});
