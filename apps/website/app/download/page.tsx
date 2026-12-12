// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
import type { Metadata } from "next";
import Link from "next/link";

import { Command } from "@/components/Command";
import { PhaseNotice } from "@/components/PhaseNotice";
import {
  checksumsUrl,
  cliTargets,
  formatSize,
  getLatestRelease,
  type DownloadFile,
  type Platform,
} from "@/lib/releases";

export const metadata: Metadata = {
  title: "Download",
  description:
    "Installers for Windows, macOS, Linux and Chromebooks, the myai command line, and the hash of every file.",
};

const PLATFORMS: Array<{ platform: Platform; title: string; blurb: string; note?: string }> = [
  {
    platform: "windows",
    title: "Windows",
    blurb: "10 or 11, 64-bit.",
    note: "Not signed by a certificate authority, so SmartScreen warns the first time. See First run.",
  },
  {
    platform: "linux",
    title: "Linux",
    blurb: "x86-64 and ARM64. AppImage runs anywhere; the .deb is for Debian and Ubuntu.",
    note: "Needs WebKitGTK 4.1.",
  },
  {
    platform: "chromeos",
    title: "Chromebook",
    blurb: "Runs as a Linux app inside ChromeOS.",
    note: "No separate build — use the Linux package that matches your processor.",
  },
  {
    platform: "macos",
    title: "macOS",
    blurb: "Monterey (12.0) or later, Apple silicon and Intel.",
    note: "Not notarised by Apple, so Gatekeeper refuses the first launch. See First run.",
  },
];

/** What each system does the first time, and the way out. No signing we can do removes these. */
const FIRST_RUN = [
  {
    os: "Windows",
    sees: "“Windows protected your PC” from SmartScreen, because this installer has no reputation with Microsoft yet.",
    does: "Choose More info, check the file name against the list above, then Run anyway. If Defender quarantines it instead, that is a heuristic match on the bundled Python runtime rather than a detection of anything in it — verify the hash.",
  },
  {
    os: "macOS",
    sees: "“Apple could not verify that this app is free of malware”, because the app is not notarised.",
    does: "Open it once and let it be refused, then go to System Settings, Privacy & Security, and choose Open Anyway. On macOS 14 and earlier you can right-click the app and choose Open; Apple removed that shortcut in macOS 15.",
  },
  {
    os: "Linux and ChromeOS",
    sees: "Nothing. There is no gatekeeper to get past.",
    does: "Install the .deb with your package manager, or mark the AppImage executable and run it.",
  },
];

function FileRow({ file }: { file: DownloadFile }) {
  return (
    <li className="min-w-0 border-t border-border pt-3 first:border-t-0 first:pt-0">
      <a
        className="font-medium text-accent underline underline-offset-4 hover:text-fg"
        href={file.url}
        rel="noopener noreferrer"
      >
        {file.label}
      </a>
      <p className="datum mt-1 text-fg-muted">
        {file.fileName} · {formatSize(file.sizeBytes)}
      </p>
      {file.sha256 && (
        <p className="mt-1 font-mono text-[0.65rem] break-all text-fg-faint">
          sha256 {file.sha256}
        </p>
      )}
    </li>
  );
}

export default function DownloadPage() {
  const release = getLatestRelease();
  const targets = cliTargets(release);
  const sums = checksumsUrl(release);
  const published = release !== null && release.files.length > 0;

  return (
    <div>
      <header className="ruled animate-rise max-w-3xl">
        <p className="eyebrow text-accent">Download</p>
        <h1 className="display mt-4 text-4xl sm:text-5xl md:text-6xl">
          Install it on your own
          <br />
          machine.
        </h1>
        <p className="mt-6 text-lg text-fg-muted">
          Served from this site, with the SHA-256 of every file printed next to it. The desktop app
          bundles the local AI service, so there is nothing else to install and nothing to sign up
          for.
        </p>
        {published ? (
          <p className="datum mt-6 text-fg-muted">
            Latest release <strong className="text-fg">v{release.version}</strong>
            {release.publishedAt && (
              <>
                {" · "}
                {new Date(release.publishedAt).toLocaleDateString("en", { dateStyle: "medium" })}
              </>
            )}
            {" · "}
            {release.files.length} files
          </p>
        ) : null}
      </header>

      {!published && (
        <div className="mt-10">
          <PhaseNotice phase={1}>
            <strong className="text-fg">No release is published yet.</strong> The build pipeline
            produces Windows, Linux and macOS bundles and command-line archives for all three, but
            none has been published to this page, to Google Play or to the App Store. When one is,
            it appears here with its hash and the install commands below fill in automatically.
            Meanwhile the{" "}
            <Link className="underline" href="/features">
              feature list
            </Link>{" "}
            says what the program does and the{" "}
            <Link className="underline" href="/disclosures">
              disclosures
            </Link>{" "}
            say what is unfinished.
          </PhaseNotice>
        </div>
      )}

      {/* ---------------------------------------------------------------- desktop app */}
      <section className="mt-20">
        <div className="flex items-baseline justify-between gap-4 border-b border-fg pb-3">
          <h2 className="display text-2xl sm:text-3xl">Desktop app</h2>
          <p className="eyebrow text-fg-faint">The whole thing</p>
        </div>
        <div className="mt-8 grid gap-5 md:grid-cols-2">
          {PLATFORMS.map((entry) => {
            const files = release?.files.filter((f) => f.platform === entry.platform) ?? [];
            return (
              <div key={entry.platform} className="panel-interactive flex flex-col p-5 sm:p-6">
                <h3 className="display text-xl">{entry.title}</h3>
                <p className="mt-1 text-sm text-fg-muted">{entry.blurb}</p>
                {entry.note && <p className="mt-2 text-xs text-fg-faint">{entry.note}</p>}
                <div className="mt-5 flex-1">
                  {files.length === 0 ? (
                    <p className="datum text-fg-faint">Not available yet</p>
                  ) : (
                    <ul className="space-y-3">
                      {files.map((f) => (
                        <FileRow key={f.url} file={f} />
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* ---------------------------------------------------------------- command line */}
      <section className="mt-20">
        <div className="flex items-baseline justify-between gap-4 border-b border-fg pb-3">
          <h2 className="display text-2xl sm:text-3xl">Command line</h2>
          <p className="eyebrow text-fg-faint">myai</p>
        </div>
        <p className="mt-6 max-w-2xl text-fg-muted">
          A single executable with no Python to install, which does everything the desktop app does
          against the same local service. It ships as an archive rather than an installer, so what
          you want is the line that puts it on your PATH.{" "}
          <Link className="underline underline-offset-4 hover:text-fg" href="/cli">
            Every command is documented here
          </Link>
          .
        </p>

        <div className="mt-8 space-y-5">
          {targets.map((target) => (
            <div key={target.id} className="panel p-5 sm:p-6">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                <h3 className="display text-xl">{target.label}</h3>
                <p className="eyebrow text-fg-faint">{target.shell}</p>
              </div>
              {target.install ? (
                <div className="mt-4">
                  <Command label={`${target.label} install command`}>{target.install}</Command>
                </div>
              ) : (
                <p className="datum mt-4 text-fg-faint">Fills in when a release is published</p>
              )}
              {target.note && <p className="mt-3 text-sm text-fg-muted">{target.note}</p>}
              {target.file && (
                <p className="datum mt-3 text-fg-faint">
                  <a className="underline underline-offset-4 hover:text-fg" href={target.file.url}>
                    {target.file.fileName}
                  </a>{" "}
                  · {formatSize(target.file.sizeBytes)}
                </p>
              )}
            </div>
          ))}
        </div>
      </section>

      {/* ---------------------------------------------------------------- verification */}
      <section className="mt-20">
        <div className="flex items-baseline justify-between gap-4 border-b border-fg pb-3">
          <h2 className="display text-2xl sm:text-3xl">Check what you got</h2>
          <p className="eyebrow text-fg-faint">SHA-256</p>
        </div>
        <p className="mt-6 max-w-2xl text-fg-muted">
          Nothing here is signed by a certificate authority, and{" "}
          <Link className="underline underline-offset-4 hover:text-fg" href="/disclosures">
            signing it ourselves would not change that
          </Link>
          . A published hash is the claim that can actually be checked, so every file carries one
          {sums ? " and a SHA256SUMS file is published alongside them." : "."}
        </p>
        <div className="mt-6 max-w-2xl space-y-3">
          <p className="eyebrow text-fg-faint">macOS and Linux</p>
          <Command label="verify command">{"shasum -a 256 -c SHA256SUMS"}</Command>
          <p className="eyebrow text-fg-faint pt-2">Windows, PowerShell</p>
          <Command label="verify command">
            {"Get-FileHash .\\MyAI-Academy-setup.exe -Algorithm SHA256"}
          </Command>
        </div>
        {sums && (
          <p className="datum mt-4">
            <a className="text-accent underline underline-offset-4" href={sums}>
              SHA256SUMS
            </a>
          </p>
        )}
      </section>

      {/* ---------------------------------------------------------------- first run */}
      <section className="mt-20">
        <div className="flex items-baseline justify-between gap-4 border-b border-fg pb-3">
          <h2 className="display text-2xl sm:text-3xl">First run</h2>
          <p className="eyebrow text-fg-faint">What to expect</p>
        </div>
        <p className="mt-6 max-w-2xl text-fg-muted">
          Two of the three systems will stop you the first time. That is about reputation with
          Microsoft and Apple, not about what the build contains, so here is the prompt you will get
          and what to do with it.
        </p>
        <dl className="mt-8">
          {FIRST_RUN.map((entry) => (
            <div
              key={entry.os}
              className="grid gap-x-8 gap-y-3 border-b border-border py-6 sm:grid-cols-12"
            >
              <dt className="display text-xl sm:col-span-3">{entry.os}</dt>
              <dd className="space-y-3 text-sm text-fg-muted sm:col-span-9">
                <div>
                  <p className="eyebrow text-accent">You see</p>
                  <p className="mt-1">{entry.sees}</p>
                </div>
                <div>
                  <p className="eyebrow text-fg-faint">You do</p>
                  <p className="mt-1">{entry.does}</p>
                </div>
              </dd>
            </div>
          ))}
        </dl>
      </section>

      {/* ---------------------------------------------------------------- caveats */}
      <section className="mt-16 grid gap-6 md:grid-cols-2">
        <div role="note" className="border-l-2 border-border py-1 pl-5 text-sm text-fg-muted">
          <p className="eyebrow text-fg-faint">About Chromebooks</p>
          <div className="mt-2 space-y-2">
            <p>
              Turn on the Linux development environment in Settings, then install the{" "}
              <code>.deb</code> that matches your Chromebook&apos;s processor — ARM64 for most,
              x86-64 for Intel and AMD models.
            </p>
            <p>
              Be warned that the point of this program is running a model on your own hardware, and
              most Chromebooks have little memory and no usable graphics card. It will install and
              it will talk to you; a model large enough to be interesting may not fit.
            </p>
          </div>
        </div>
        <PhaseNotice phase={6}>
          <strong className="text-fg">Android and iOS</strong> are authenticated controllers for the
          AI on your computer, not a place it runs. They arrive once pairing works on real hardware,
          and will be listed on Google Play and the App Store here.
        </PhaseNotice>
      </section>
    </div>
  );
}
