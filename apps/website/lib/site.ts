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
  license: "Apache-2.0",
  // The licence links to its own text rather than to the repository, which works whether or
  // not the repository is reachable.
  licenseUrl: "https://www.apache.org/licenses/LICENSE-2.0",
} as const;
