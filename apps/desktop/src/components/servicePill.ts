// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
import type { ServiceState } from "../lib/tauri";

/**
 * What the sidebar pill says about the service.
 *
 * It used to be the literal string "MyAI running locally" with `tone="success"`, which is
 * reassuring and, when the service has stopped, false. The whole point of the pill is to be
 * the one place you can glance at to know, so it reads the real state.
 */
export function servicePillFor(state: ServiceState | undefined): {
  tone: "success" | "warning" | "danger";
  label: string;
} {
  switch (state?.kind) {
    case "running":
      return { tone: "success", label: "MyAI running locally" };
    case "failed":
      return { tone: "danger", label: "MyAI service stopped" };
    default:
      return { tone: "warning", label: "Starting MyAI…" };
  }
}
