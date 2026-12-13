// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
/**
 * What the download page offers, and where the bytes come from.
 *
 * This used to read GitHub's public Releases API, which ties the download page to the
 * repository staying public and to a release being published there rather than to what is
 * actually downloadable. Builds go to the site's own storage instead, and the list of what was
 * published is committed here as a manifest: no API, no token, no runtime dependency on
 * anything outside this deployment, and no change needed if the repository's visibility ever
 * does change.
 *
 * The manifest holds names, sizes and hashes; it does not hold URLs. The host is one
 * environment variable, so moving the files does not mean rewriting a release record, and a
 * deployment with no host configured says so rather than rendering links that 404.
 */
import manifest from "./release-manifest.json";

export type Platform = "windows" | "macos" | "linux" | "chromeos" | "android" | "ios" | "cli";

export interface DownloadFile {
  platform: Platform;
  label: string;
  fileName: string;
  sizeBytes: number;
  /** Hex SHA-256 of the file as published, so an unsigned installer is still checkable. */
  sha256: string;
  url: string;
}

export interface ReleaseInfo {
  version: string;
  publishedAt: string;
  files: DownloadFile[];
}

interface ManifestFile {
  fileName: string;
  sizeBytes: number;
  sha256: string;
  /** Set only to override the filename-based guess. */
  platform?: Platform;
  label?: string;
}

interface Manifest {
  version: string;
  publishedAt: string;
  files: ManifestFile[];
}

/**
 * Filename to platform. The release workflow names its own artifacts, so this stays the one
 * place that decides which card a file belongs on, and the manifest only overrides it for a
 * file whose name cannot say (an .AppImage built for a Chromebook is still an .AppImage).
 */
const RULES: Array<{ test: RegExp; platform: Platform; label: string }> = [
  { test: /-setup\.exe$/i, platform: "windows", label: "Windows installer (.exe)" },
  { test: /\.msi$/i, platform: "windows", label: "Windows installer (.msi)" },
  // Both Mac builds are a plain .dmg, so the architecture has to come out of the name or
  // the page offers two identical-looking links and a Mac owner has to guess. Apple silicon
  // is the common case and Rosetta hides the mistake; Intel hardware running the arm64
  // build does not start at all.
  {
    test: /[_-](aarch64|arm64)\.dmg$/i,
    platform: "macos",
    label: "macOS disk image (Apple silicon)",
  },
  {
    test: /[_-](x64|x86_64|amd64|intel)\.dmg$/i,
    platform: "macos",
    label: "macOS disk image (Intel)",
  },
  { test: /\.dmg$/i, platform: "macos", label: "macOS disk image (.dmg)" },
  {
    test: /_arm64\.AppImage$|-aarch64\.AppImage$/i,
    platform: "linux",
    label: "Linux AppImage (ARM64)",
  },
  { test: /\.AppImage$/i, platform: "linux", label: "Linux AppImage (x86-64)" },
  {
    test: /[_-](arm64|aarch64)\.deb$/i,
    platform: "linux",
    label: "Debian / Ubuntu package (.deb, ARM64)",
  },
  { test: /\.deb$/i, platform: "linux", label: "Debian / Ubuntu package (.deb, x86-64)" },
  // Same trap as the .dmg pair, waiting on the LINUX_ARM64 matrix leg being turned on:
  // rpm names carry the architecture too, and the label has to, or the two collide.
  {
    test: /[_.-](aarch64|arm64)\.rpm$/i,
    platform: "linux",
    label: "Fedora / RHEL package (.rpm, ARM64)",
  },
  { test: /\.rpm$/i, platform: "linux", label: "Fedora / RHEL package (.rpm, x86-64)" },
  { test: /\.apk$/i, platform: "android", label: "Android package (.apk)" },
  { test: /^myai-cli-.*\.(zip|tar\.gz)$/i, platform: "cli", label: "Command-line interface" },
  { test: /^myai_cli-.*\.whl$/i, platform: "cli", label: "Command-line interface (Python wheel)" },
];

export function classifyFile(fileName: string): { platform: Platform; label: string } | null {
  const rule = RULES.find((r) => r.test.test(fileName));
  return rule ? { platform: rule.platform, label: rule.label } : null;
}

/** Where published builds are served from, without a trailing slash. */
export function downloadBase(): string | null {
  const base = process.env.NEXT_PUBLIC_DOWNLOAD_BASE?.trim();
  return base ? base.replace(/\/+$/, "") : null;
}

export function toReleaseInfo(data: Manifest, base: string): ReleaseInfo | null {
  if (!data.version.trim()) return null;
  const files: DownloadFile[] = [];
  for (const file of data.files) {
    const guess = classifyFile(file.fileName);
    const platform = file.platform ?? guess?.platform;
    const label = file.label ?? guess?.label;
    if (!platform || !label) continue;
    files.push({
      platform,
      label,
      fileName: file.fileName,
      sizeBytes: file.sizeBytes,
      sha256: file.sha256,
      url: `${base}/${encodeURIComponent(data.version)}/${encodeURIComponent(file.fileName)}`,
    });
  }
  return { version: data.version, publishedAt: data.publishedAt, files };
}

/**
 * The published release, or null when there is nothing to offer — either because no release
 * has been recorded or because this deployment has no download host configured. Both read the
 * same way on the page, which is the honest answer: there is no file you can fetch.
 */
export function getLatestRelease(): ReleaseInfo | null {
  const base = downloadBase();
  if (!base) return null;
  return toReleaseInfo(manifest as Manifest, base);
}

export function formatSize(bytes: number): string {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`;
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(0)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

/**
 * The command line is distributed as an archive rather than an installer, so "download" on
 * its own is not useful: what someone needs is the two lines that put `myai` on their PATH.
 * These are built from the published filenames so the version in the command is always the
 * version that exists, and they live here rather than in the page because a wrong command is
 * a bug worth a test.
 *
 * The release workflow names CLI archives `myai-cli-<version>-<os>-<arch>.<ext>`, which is
 * what the matching below relies on.
 */
export interface CliTarget {
  id: string;
  label: string;
  shell: string;
  file: DownloadFile | null;
  install: string | null;
  note?: string;
}

/** `~/.local/bin` over `/usr/local/bin`: no sudo, and it is on PATH by default on most setups. */
const UNIX_DIR = "~/.local/bin";

function findCli(release: ReleaseInfo | null, needle: string): DownloadFile | null {
  return release?.files.find((f) => f.platform === "cli" && f.fileName.includes(needle)) ?? null;
}

export function cliTargets(release: ReleaseInfo | null): CliTarget[] {
  const mac = findCli(release, "macos");
  const linux = findCli(release, "linux-x64");
  const win = findCli(release, "windows");
  const wheel = release?.files.find((f) => f.fileName.endsWith(".whl")) ?? null;

  return [
    {
      id: "macos",
      label: "macOS",
      shell: "Terminal",
      file: mac,
      install: mac
        ? `mkdir -p ${UNIX_DIR} && curl -fsSL "${mac.url}" | tar -xz -C ${UNIX_DIR} && myai --version`
        : null,
      note: "Gatekeeper does not block a command-line binary the way it blocks an app bundle.",
    },
    {
      id: "linux",
      label: "Linux and ChromeOS",
      shell: "Terminal",
      file: linux,
      install: linux
        ? `mkdir -p ${UNIX_DIR} && curl -fsSL "${linux.url}" | tar -xz -C ${UNIX_DIR} && myai --version`
        : null,
      note: "On a Chromebook, run this inside the Linux development environment.",
    },
    {
      id: "windows",
      label: "Windows",
      shell: "PowerShell",
      file: win,
      install: win
        ? [
            '$dir = "$env:LOCALAPPDATA\Programs\myai"',
            "New-Item -ItemType Directory -Force $dir | Out-Null",
            `Invoke-WebRequest "${win.url}" -OutFile "$env:TEMP\myai.zip"`,
            'Expand-Archive -Force "$env:TEMP\myai.zip" $dir',
            '& "$dir\myai.exe" --version',
          ].join("\n")
        : null,
      note: "Add that folder to your PATH to call `myai` from any directory.",
    },
    {
      id: "pipx",
      label: "Already have Python",
      shell: "Any shell",
      file: wheel,
      install: wheel ? `pipx install "${wheel.url}"` : null,
      note: "Installs the same command from a wheel, managed by pipx rather than by hand.",
    },
  ];
}

/** The checksums file published next to the installers, if there is a release. */
export function checksumsUrl(release: ReleaseInfo | null): string | null {
  const base = downloadBase();
  if (!release || !base) return null;
  return `${base}/${encodeURIComponent(release.version)}/SHA256SUMS`;
}
