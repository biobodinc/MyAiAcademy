// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import {
  checksumsUrl,
  classifyFile,
  cliTargets,
  downloadBase,
  formatSize,
  toReleaseInfo,
} from "../lib/releases";

const file = (fileName: string) => ({
  fileName,
  sizeBytes: 1024 ** 2 * 80,
  sha256: "a".repeat(64),
});

describe("classifyFile", () => {
  it("recognises installer types", () => {
    expect(classifyFile("MyAI-Academy_0.1.3_x64-setup.exe")?.platform).toBe("windows");
    expect(classifyFile("MyAI-Academy_0.1.3_x64_en-US.msi")?.platform).toBe("windows");
    expect(classifyFile("MyAI Academy_0.1.3_aarch64.dmg")?.platform).toBe("macos");
    expect(classifyFile("myai-academy_0.1.3_amd64.AppImage")?.platform).toBe("linux");
    expect(classifyFile("myai-cli-0.1.3-windows-x64.zip")?.platform).toBe("cli");
    expect(classifyFile("myai_cli-0.1.3-py3-none-any.whl")?.platform).toBe("cli");
    expect(classifyFile("checksums.txt")).toBeNull();
  });

  it("tells the two Linux architectures apart, since a Chromebook needs the right one", () => {
    expect(classifyFile("myai-academy_0.1.3_arm64.deb")?.label).toContain("ARM64");
    expect(classifyFile("myai-academy_0.1.3_amd64.deb")?.label).toContain("x86-64");
    expect(classifyFile("myai-academy_0.1.3_arm64.AppImage")?.label).toContain("ARM64");
  });
});

describe("toReleaseInfo", () => {
  const base = "https://example.invalid/releases";

  it("builds a URL per file under the configured host", () => {
    const info = toReleaseInfo(
      { version: "0.1.3", publishedAt: "2026-09-30T00:00:00Z", files: [file("a.dmg")] },
      base,
    );
    expect(info?.version).toBe("0.1.3");
    expect(info?.files[0]?.url).toBe(`${base}/0.1.3/a.dmg`);
    expect(info?.files[0]?.sha256).toHaveLength(64);
  });

  it("drops files it cannot place rather than inventing a card for them", () => {
    const info = toReleaseInfo(
      {
        version: "0.1.3",
        publishedAt: "2026-09-30T00:00:00Z",
        files: [file("a.dmg"), file("SHA256SUMS")],
      },
      base,
    );
    expect(info?.files).toHaveLength(1);
  });

  it("honours an explicit platform for a file whose name cannot say", () => {
    const info = toReleaseInfo(
      {
        version: "0.1.3",
        publishedAt: "2026-09-30T00:00:00Z",
        files: [
          { ...file("myai-chromeos.tar.xz"), platform: "chromeos", label: "ChromeOS bundle" },
        ],
      },
      base,
    );
    expect(info?.files[0]?.platform).toBe("chromeos");
  });

  it("offers nothing when no version has been recorded", () => {
    expect(toReleaseInfo({ version: "", publishedAt: "", files: [] }, base)).toBeNull();
  });

  it("escapes a filename rather than letting it break the URL", () => {
    const info = toReleaseInfo(
      { version: "0.1.3", publishedAt: "", files: [file("MyAI Academy_0.1.3_x64-setup.exe")] },
      base,
    );
    expect(info?.files[0]?.url).toContain("MyAI%20Academy");
  });
});

describe("downloadBase", () => {
  const original = process.env.NEXT_PUBLIC_DOWNLOAD_BASE;
  afterEach(() => {
    if (original === undefined) delete process.env.NEXT_PUBLIC_DOWNLOAD_BASE;
    else process.env.NEXT_PUBLIC_DOWNLOAD_BASE = original;
  });

  it("is null when nothing is configured, so the page says there is no download", () => {
    delete process.env.NEXT_PUBLIC_DOWNLOAD_BASE;
    expect(downloadBase()).toBeNull();
  });

  it("strips a trailing slash so URLs never double up", () => {
    process.env.NEXT_PUBLIC_DOWNLOAD_BASE = "https://example.invalid/releases/";
    expect(downloadBase()).toBe("https://example.invalid/releases");
  });
});

describe("formatSize", () => {
  it("formats", () => {
    expect(formatSize(80 * 1024 ** 2)).toBe("80 MB");
    expect(formatSize(2.5 * 1024 ** 3)).toBe("2.5 GB");
  });
});

describe("cliTargets", () => {
  const base = "https://example.invalid/releases";
  const release = toReleaseInfo(
    {
      version: "0.1.3",
      publishedAt: "2026-10-01T00:00:00Z",
      files: [
        file("myai-cli-0.1.3-macos-arm64.tar.gz"),
        file("myai-cli-0.1.3-linux-x64.tar.gz"),
        file("myai-cli-0.1.3-windows-x64.zip"),
        file("myai_cli-0.1.3-py3-none-any.whl"),
      ],
    },
    base,
  );

  it("offers one target per system plus the Python route", () => {
    expect(cliTargets(release).map((t) => t.id)).toEqual(["macos", "linux", "windows", "pipx"]);
  });

  it("builds an install command against the published archive, not a guessed name", () => {
    const targets = cliTargets(release);
    const linux = targets.find((t) => t.id === "linux");
    expect(linux?.install).toContain(`${base}/0.1.3/myai-cli-0.1.3-linux-x64.tar.gz`);
    expect(linux?.install).toContain("tar -xz");
    // No sudo: ~/.local/bin needs none and is on PATH on most setups.
    expect(linux?.install).not.toContain("sudo");
  });

  it("gives Windows a PowerShell command and the others a shell one", () => {
    const targets = cliTargets(release);
    expect(targets.find((t) => t.id === "windows")?.install).toContain("Expand-Archive");
    expect(targets.find((t) => t.id === "windows")?.shell).toBe("PowerShell");
    expect(targets.find((t) => t.id === "macos")?.install).toContain("curl -fsSL");
  });

  it("matches the macOS archive by name rather than by position", () => {
    const targets = cliTargets(release);
    expect(targets.find((t) => t.id === "macos")?.file?.fileName).toContain("macos");
    expect(targets.find((t) => t.id === "pipx")?.install).toContain(".whl");
  });

  it("has no command to offer when nothing is published", () => {
    for (const target of cliTargets(null)) {
      expect(target.install).toBeNull();
      expect(target.file).toBeNull();
    }
  });
});

describe("checksumsUrl", () => {
  // It reads the download host from the environment, so the test sets one rather than
  // inheriting whatever the shell happens to have — this passed locally and failed in CI.
  const original = process.env.NEXT_PUBLIC_DOWNLOAD_BASE;
  beforeEach(() => {
    process.env.NEXT_PUBLIC_DOWNLOAD_BASE = "https://example.invalid/releases";
  });
  afterEach(() => {
    if (original === undefined) delete process.env.NEXT_PUBLIC_DOWNLOAD_BASE;
    else process.env.NEXT_PUBLIC_DOWNLOAD_BASE = original;
  });

  it("sits beside the files of that version", () => {
    const release = toReleaseInfo(
      { version: "0.1.3", publishedAt: "", files: [file("a.dmg")] },
      "https://example.invalid/releases",
    );
    expect(checksumsUrl(release)).toBe("https://example.invalid/releases/0.1.3/SHA256SUMS");
  });

  it("is null with no release", () => {
    expect(checksumsUrl(null)).toBeNull();
  });
});

/**
 * The names release 0.1.3 really produced, copied from the build logs, plus the ARM64
 * Linux names the `LINUX_ARM64` matrix leg adds when it is turned on.
 *
 * Two files that classify to the same label are not a cosmetic problem: the download page
 * renders one link per file, so the page showed "macOS disk image (.dmg)" twice with
 * nothing to choose between them. That only appeared once the Intel macOS leg started
 * building again — while its runner label was retired there was one .dmg and the clash
 * could not happen.
 */
describe("the names the release workflow actually produces", () => {
  const REAL = [
    "MyAI Academy-0.1.3-1.x86_64.rpm",
    "MyAI Academy_0.1.3_aarch64.dmg",
    "MyAI Academy_0.1.3_amd64.AppImage",
    "MyAI Academy_0.1.3_amd64.deb",
    "MyAI Academy_0.1.3_x64-setup.exe",
    "MyAI Academy_0.1.3_x64.dmg",
    "MyAI Academy_0.1.3_x64_en-US.msi",
    "MyAI Academy-0.1.3-1.aarch64.rpm",
    "MyAI Academy_0.1.3_arm64.AppImage",
    "MyAI Academy_0.1.3_arm64.deb",
  ];

  it("classifies every one of them", () => {
    expect(REAL.filter((name) => classifyFile(name) === null)).toEqual([]);
  });

  it("gives each a label of its own, so no two links read the same", () => {
    const byLabel = new Map<string, string[]>();
    for (const name of REAL) {
      const label = classifyFile(name)!.label;
      byLabel.set(label, [...(byLabel.get(label) ?? []), name]);
    }
    expect([...byLabel].filter(([, names]) => names.length > 1)).toEqual([]);
  });

  it("names the architecture on both Mac builds", () => {
    expect(classifyFile("MyAI Academy_0.1.3_aarch64.dmg")?.label).toContain("Apple silicon");
    expect(classifyFile("MyAI Academy_0.1.3_x64.dmg")?.label).toContain("Intel");
  });

  it("still classifies a .dmg whose name says no architecture", () => {
    expect(classifyFile("MyAI Academy_0.1.3.dmg")?.platform).toBe("macos");
  });
});
