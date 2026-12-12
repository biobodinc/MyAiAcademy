// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
/**
 * Blocks the UI until the local service is reachable, and explains failures instead of
 * showing a broken dashboard (spec §67: never hide failures).
 */
import { useEffect, type ReactNode } from "react";

import { describeError, useServiceState, useStatus } from "../lib/api";
import { inTauri, restartService } from "../lib/tauri";
import { Alert, Button, Spinner } from "./ui";

export function ServiceGate({ children }: { children: ReactNode }) {
  // Keeps polling after the service comes up. It used to stop at the first success, so a
  // service that died later was never noticed: the sidebar went on claiming it was running
  // while every action failed with no way to retry. See `useServiceState`.
  const shell = useServiceState();
  const status = useStatus(shell.data?.kind === "running" ? 10_000 : 0);

  /**
   * A failing status poll is the earliest evidence the service has gone, and it arrives
   * before the next shell poll would. Asking the shell straight away turns a ten-second
   * window of "nothing works and nothing says why" into roughly one.
   */
  useEffect(() => {
    if (status.isError) void shell.refetch();
    // `shell.refetch` is stable; depending on the whole query object would re-run this on
    // every poll result rather than on a transition into failure.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status.isError, status.errorUpdatedAt]);

  if (shell.data?.kind === "failed") {
    return (
      <Centered>
        <Alert tone="danger" title="The local AI service could not start">
          <pre className="mt-2 overflow-auto rounded-lg bg-bg p-3 font-mono text-xs whitespace-pre-wrap">
            {shell.data.error}
          </pre>
          <div className="mt-3 flex gap-2">
            <Button onClick={() => void restartService().then(() => shell.refetch())}>
              Try again
            </Button>
          </div>
        </Alert>
      </Centered>
    );
  }

  if (shell.isPending || shell.data?.kind === "starting") {
    return (
      <Centered>
        <Spinner label="Starting your local AI service…" />
      </Centered>
    );
  }

  // Asking the shell for the service state can itself fail. Without this the failure fell
  // through to the checks below and the one-second retry spun on in silence.
  if (!shell.data) {
    return (
      <Centered>
        <Alert tone="danger" title="Could not ask the app about the local AI service">
          <p>{shell.isError ? describeError(shell.error) : "The shell reported no state."}</p>
          <div className="mt-3">
            <Button onClick={() => void shell.refetch()}>Try again</Button>
          </div>
        </Alert>
      </Centered>
    );
  }

  if (status.isPending) {
    return (
      <Centered>
        <Spinner label="Connecting to your AI…" />
      </Centered>
    );
  }

  /**
   * Only fatal when there is nothing to show. This check used to fire on `status.isError`
   * alone, so a single failed poll of a status endpoint — it polls every ten seconds —
   * replaced the whole running application, sidebar included, with this card, and it stayed
   * until a later poll happened to succeed. The query keeps the last good status on a failed
   * refetch, so when there is data the honest thing is to keep the app on screen and let the
   * poll recover. A service that has actually gone away shows up as a `failed` shell state
   * above, and anything done against it reports its own error.
   */
  if (status.isError && !status.data) {
    return (
      <Centered>
        <Alert tone="danger" title="Cannot reach the local AI service">
          <p>{describeError(status.error)}</p>
          {!inTauri && (
            <p className="mt-2 text-fg-muted">
              You are running the UI in a browser. Start the service with <code>myai serve</code>{" "}
              and set <code>VITE_MYAI_DEV_TOKEN</code> in <code>apps/desktop/.env.local</code>.
            </p>
          )}
          <div className="mt-3">
            <Button onClick={() => void status.refetch()}>Retry</Button>
          </div>
        </Alert>
      </Centered>
    );
  }

  return <>{children}</>;
}

function Centered({ children }: { children: ReactNode }) {
  return <div className="flex h-full items-center justify-center p-8">{children}</div>;
}
