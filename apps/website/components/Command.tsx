// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
import { CopyButton } from "@/components/CopyButton";

/**
 * A command to run, with a copy button. Server component: only the button needs the client,
 * so the command text itself ships as HTML and is selectable with JavaScript unavailable.
 */
export function Command({ children, label }: { children: string; label?: string }) {
  return (
    <div className="well flex items-start justify-between gap-3 p-3 text-xs sm:text-sm">
      <code className="min-w-0 break-all whitespace-pre-wrap">{children}</code>
      <CopyButton value={children} label={label ?? "command"} />
    </div>
  );
}
