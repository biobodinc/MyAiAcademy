// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
import { formatBytes, titleCase, type CleanupCandidate } from "@myai/api-client";
import { Lock, Trash2 } from "lucide-react";
import { useState } from "react";

import { Alert, Button, Card, PageHeader, Spinner } from "../../components/ui";
import {
  describeError,
  useCleanupPlan,
  useRunCleanup,
  useSetCategoryOverride,
  useStorage,
} from "../../lib/api";
import { cx } from "../../lib/cx";
import { pickDirectory } from "../../lib/tauri";
import { driveShares } from "./shares";
import { StoragePicker } from "./StoragePicker";

export function StoragePage() {
  const storage = useStorage();
  const override = useSetCategoryOverride();
  const [relocating, setRelocating] = useState(false);

  if (storage.isPending) return <Spinner label="Measuring storage…" />;
  if (storage.isError) return <Alert tone="danger">{describeError(storage.error)}</Alert>;
  const data = storage.data;

  if (!data.configured || relocating) {
    return (
      <>
        <PageHeader
          title="MyAI Storage"
          subtitle="Choose where your AI keeps models, training data and checkpoints."
        />
        <Card>
          <StoragePicker
            onConfigured={() => {
              setRelocating(false);
            }}
          />
          {relocating && (
            <Button
              variant="ghost"
              className="mt-3"
              onClick={() => {
                setRelocating(false);
              }}
            >
              Cancel
            </Button>
          )}
        </Card>
      </>
    );
  }

  const volumeUsed = (data.volume_total_bytes ?? 0) - (data.volume_free_bytes ?? 0);

  return (
    <>
      <PageHeader
        title="MyAI Storage"
        subtitle={<span className="font-mono text-xs">{data.root_path}</span>}
        action={
          <Button
            variant="secondary"
            onClick={() => {
              setRelocating(true);
            }}
          >
            Change location
          </Button>
        }
      />
      <div className="space-y-5">
        <Card title="Usage">
          {data.volume_total_bytes != null ? (
            <DriveBar
              myai={data.total_bytes_used}
              used={volumeUsed}
              total={data.volume_total_bytes}
            />
          ) : (
            <p className="text-sm">
              MyAI uses <strong>{formatBytes(data.total_bytes_used)}</strong>. The size of the drive
              it is on could not be read.
            </p>
          )}
        </Card>
        <Card title="Categories">
          <ul className="divide-y divide-border">
            {data.categories.map((c) => (
              <li key={c.category} className="flex items-center gap-4 py-3 text-sm">
                <div className="w-32 font-medium">
                  {titleCase(c.category)}
                  {c.protected && (
                    <Lock
                      className="ml-1 inline h-3 w-3 text-fg-muted"
                      aria-label="Protected: warns before deletion"
                    />
                  )}
                </div>
                <div className="w-24 tabular-nums">{formatBytes(c.bytes_used)}</div>
                <div className="w-20 text-fg-muted tabular-nums">{c.file_count} files</div>
                <div className="min-w-0 flex-1 truncate font-mono text-xs text-fg-muted">
                  {c.path}
                </div>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() =>
                    void pickDirectory(`Store ${titleCase(c.category)} in…`).then((p) => {
                      if (p) override.mutate({ category: c.category, path: p });
                    })
                  }
                >
                  Move…
                </Button>
                {data.category_overrides[c.category] && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => {
                      override.mutate({ category: c.category, path: null });
                    }}
                  >
                    Reset
                  </Button>
                )}
              </li>
            ))}
          </ul>
          {override.isError && <Alert tone="danger">{describeError(override.error)}</Alert>}
          <p className="mt-3 text-xs text-fg-muted">
            "Move" changes where new files for that category are stored. Existing files are not
            moved automatically in this version.
          </p>
        </Card>
        <CleanupCard />
      </div>
    </>
  );
}

function CleanupCard() {
  const plan = useCleanupPlan();
  const cleanup = useRunCleanup();
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [confirming, setConfirming] = useState(false);

  if (plan.isPending) return <Card title="Clean up">{<Spinner label="Scanning…" />}</Card>;
  if (plan.isError) {
    return (
      <Card title="Clean up">
        <Alert tone="danger">{describeError(plan.error)}</Alert>
      </Card>
    );
  }
  const candidates = plan.data.candidates;
  const chosen = candidates.filter((c) => selected.has(c.path));
  const chosenProtected = chosen.filter((c) => c.protected);
  const chosenBytes = chosen.reduce((sum, c) => sum + c.size_bytes, 0);

  const toggle = (c: CleanupCandidate) => {
    const next = new Set(selected);
    if (next.has(c.path)) next.delete(c.path);
    else next.add(c.path);
    setSelected(next);
  };

  const run = (acknowledge: boolean) => {
    cleanup.mutate(
      { paths: chosen.map((c) => c.path), acknowledge_protected: acknowledge },
      {
        onSuccess: () => {
          setSelected(new Set());
          setConfirming(false);
        },
      },
    );
  };

  return (
    <Card title="Clean up">
      {candidates.length === 0 ? (
        <p className="text-sm text-fg-muted">
          Nothing to clean up. Interrupted downloads and untracked model files show up here.
        </p>
      ) : (
        <>
          <p className="text-sm text-fg-muted">
            {formatBytes(plan.data.reclaimable_bytes)} could be reclaimed. Items marked with a lock
            are training resources; deleting them cannot be undone.
          </p>
          <ul className="mt-3 divide-y divide-border">
            {candidates.map((c) => (
              <li key={c.path} className="flex items-start gap-3 py-2 text-sm">
                <input
                  type="checkbox"
                  className="mt-1 h-4 w-4 accent-accent"
                  aria-label={`Select ${c.path}`}
                  checked={selected.has(c.path)}
                  onChange={() => {
                    toggle(c);
                  }}
                />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="font-medium">{titleCase(c.kind)}</span>
                    {c.protected && (
                      <Lock className="h-3 w-3 text-warning" aria-label="Protected" />
                    )}
                    <span className="text-fg-muted tabular-nums">{formatBytes(c.size_bytes)}</span>
                  </div>
                  <div className="truncate font-mono text-xs text-fg-muted">{c.path}</div>
                  <div className="text-xs text-fg-muted">{c.reason}</div>
                </div>
              </li>
            ))}
          </ul>
          {cleanup.isError && (
            <div className="mt-3">
              <Alert tone="danger">{describeError(cleanup.error)}</Alert>
            </div>
          )}
          {cleanup.data && cleanup.data.refused.length > 0 && (
            <div className="mt-3">
              <Alert tone="warning" title="Some files were not deleted">
                <ul className="list-disc pl-5">
                  {cleanup.data.refused.map((r) => (
                    <li key={r}>{r}</li>
                  ))}
                </ul>
              </Alert>
            </div>
          )}
          {confirming ? (
            <Alert tone="warning" title="Delete training resources?">
              <p>
                {chosenProtected.length} of the selected files belong to protected categories
                (checkpoints, training data or memory). They cannot be recovered.
              </p>
              <div className="mt-3 flex gap-2">
                <Button
                  variant="danger"
                  onClick={() => {
                    run(true);
                  }}
                  disabled={cleanup.isPending}
                >
                  Delete anyway
                </Button>
                <Button
                  variant="ghost"
                  onClick={() => {
                    setConfirming(false);
                  }}
                >
                  Keep them
                </Button>
              </div>
            </Alert>
          ) : (
            <div className="mt-3 flex items-center gap-3">
              <Button
                variant="danger"
                disabled={chosen.length === 0 || cleanup.isPending}
                onClick={() => {
                  if (chosenProtected.length > 0) setConfirming(true);
                  else run(false);
                }}
              >
                <Trash2 className="h-4 w-4" aria-hidden />
                Delete {chosen.length > 0 ? `${chosen.length} (${formatBytes(chosenBytes)})` : ""}
              </Button>
              {cleanup.data && cleanup.data.deleted.length > 0 && (
                <span className="text-xs text-success">
                  Freed {formatBytes(cleanup.data.freed_bytes)}.
                </span>
              )}
            </div>
          )}
        </>
      )}
    </Card>
  );
}

/**
 * One bar for the whole drive, with MyAI's share drawn inside it.
 *
 * The page used to put "MyAI uses 0 B" directly above a bar that was four fifths full,
 * because the bar was the drive and nothing on it said so loudly enough. A fresh install
 * on a nearly full disk therefore read as MyAI having eaten the disk. Now the two
 * quantities are in the same picture: the accent segment is MyAI, the muted segment is
 * everything else on the drive, and the gap is what is free.
 */
function DriveBar({ myai, used, total }: { myai: number; used: number; total: number }) {
  const { others, free, percent, tight } = driveShares(myai, used, total);

  return (
    <>
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2 text-sm">
        <span>
          MyAI uses <strong>{formatBytes(myai)}</strong>
        </span>
        <span className="text-fg-muted">
          {formatBytes(free, 0)} free of {formatBytes(total, 0)}
        </span>
      </div>
      <div
        role="progressbar"
        aria-valuenow={Math.round(percent.myai + percent.others)}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={`Drive: ${formatBytes(used, 0)} of ${formatBytes(total, 0)} used, of which MyAI is ${formatBytes(myai)}`}
        className="flex h-2.5 w-full overflow-hidden rounded-full bg-bg-muted"
      >
        <div
          className="h-full bg-accent transition-[width] duration-500"
          style={{ width: `${percent.myai}%` }}
        />
        <div
          className={cx(
            "h-full transition-[width] duration-500",
            tight ? "bg-danger" : "bg-border",
          )}
          style={{ width: `${percent.others}%` }}
        />
      </div>
      <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-xs text-fg-muted">
        <div className="flex items-center gap-2">
          <span className="h-2 w-2 shrink-0 rounded-full bg-accent" aria-hidden />
          <dt>MyAI</dt>
          <dd className="tabular-nums">{formatBytes(myai)}</dd>
        </div>
        <div className="flex items-center gap-2">
          <span
            className={cx("h-2 w-2 shrink-0 rounded-full", tight ? "bg-danger" : "bg-border")}
            aria-hidden
          />
          <dt>Everything else on this drive</dt>
          <dd className="tabular-nums">{formatBytes(others, 0)}</dd>
        </div>
        <div className="flex items-center gap-2">
          <span className="h-2 w-2 shrink-0 rounded-full bg-bg-muted" aria-hidden />
          <dt>Free</dt>
          <dd className="tabular-nums">{formatBytes(free, 0)}</dd>
        </div>
      </dl>
      {tight && (
        <p className="mt-2 text-xs text-danger">
          This drive is nearly full. Models are large; downloading one may fail.
        </p>
      )}
    </>
  );
}
