// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
export const SITE = {
  name: "MyAI Academy",
  tagline: "Build it. Teach it. Make it yours.",
  description:
    "A personal AI you build, teach, train, specialize and carry across your devices. Private by default, local by design, sharing by choice.",
  url: process.env.NEXT_PUBLIC_SITE_URL?.trim() || "http://localhost:3000",
  author: "Biobodinc",
  authorUrl: "https://github.com/biobodinc",
  repoUrl: "https://github.com/biobodinc/MyAiAcademy",
  license: "Apache-2.0",
  // The licence links to its own text rather than to the repository, which works whether or
  // not the repository is reachable.
  licenseUrl: "https://www.apache.org/licenses/LICENSE-2.0",

  /**
   * Whether the repository is actually public. Several pages lean on this to explain why the
   * project can or cannot be checked, and it must track reality: a site claiming its source is
   * private while the repository is open is as wrong as the reverse, and this project's whole
   * argument is that its claims can be verified. One flag, so it cannot drift page by page
   * again — it already has, in both directions.
   */
  sourcePublic: true,
} as const;
