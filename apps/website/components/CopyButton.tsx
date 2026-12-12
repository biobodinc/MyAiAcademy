// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
"use client";

/**
 * Copies a command to the clipboard and says so.
 *
 * The command is always visible as selectable text next to this, so the button is a
 * convenience rather than the only way to get it: `navigator.clipboard` needs a secure
 * context and a permission that can be refused, and a reader with neither still has the
 * text. Failures are reported rather than swallowed, because a button that silently does
 * nothing is worse than one that admits it could not.
 */

import { useEffect, useRef, useState } from "react";

type State = "idle" | "copied" | "failed";

const LABEL: Record<State, string> = {
  idle: "Copy",
  copied: "Copied",
  failed: "Press ⌘/Ctrl+C",
};

export function CopyButton({ value, label = "command" }: { value: string; label?: string }) {
  const [state, setState] = useState<State>("idle");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  const copy = async () => {
    if (timer.current) clearTimeout(timer.current);
    try {
      await navigator.clipboard.writeText(value);
      setState("copied");
    } catch {
      setState("failed");
    }
    timer.current = setTimeout(() => setState("idle"), 2400);
  };

  return (
    <button
      type="button"
      onClick={() => void copy()}
      aria-label={`Copy ${label}`}
      className="datum shrink-0 rounded-sharp border border-border px-2.5 py-1 text-fg-muted transition-colors hover:border-border-strong hover:text-fg"
    >
      <span aria-hidden={state !== "idle"}>{LABEL[state]}</span>
      {/* Announced once when it changes, so a screen reader hears the outcome. */}
      <span role="status" aria-live="polite" className="sr-only">
        {state === "copied" ? `${label} copied` : state === "failed" ? "copy failed" : ""}
      </span>
    </button>
  );
}
