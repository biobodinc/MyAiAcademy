// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
import Link from "next/link";

import { SITE } from "@/lib/site";

/**
 * Four claims, deliberately not four equal cards. Real features are lopsided — the first
 * two are what the project *is*, the second two are what it does — so they are set as an
 * indexed list with rules rather than a grid of identical boxes.
 */
const pillars = [
  {
    title: "Your AI",
    body: "Name it, give it a personality, and watch it level up skills you chose.",
  },
  {
    title: "Your hardware",
    body: "It runs and trains on your own computer. You decide how much power it may use.",
  },
  {
    title: "Your data",
    body: "Conversations, memories, files and model weights stay on your devices by default.",
  },
  {
    title: "Your skills",
    body: "Learn coding, writing, video, music and more, one measurable level at a time.",
  },
];

/**
 * The hero's second column. Not a screenshot and not styled as one: a mock of real output
 * would be a claim dressed as evidence, which is the opposite of what this page is for. It
 * is a ledger, set in the face reserved for facts, and every row is checkable against the
 * privacy policy.
 */
const ledger: Array<{ what: string; leaves: string; emphasis?: boolean }> = [
  { what: "Conversations", leaves: "Nothing", emphasis: true },
  { what: "Memories and files", leaves: "Nothing", emphasis: true },
  { what: "Model weights", leaves: "Nothing", emphasis: true },
  { what: "Online check", leaves: "TCP connect, no payload" },
  { what: "Model downloads", leaves: "Only when you ask" },
  { what: "Account, if you make one", leaves: "Email, device list" },
];

/**
 * The most unusual thing on this site is that it says what is not finished. Set as a
 * spec sheet in monospace, so a state reads as a measurement rather than a promise.
 */
const status = [
  { label: "Desktop app, dashboard, hardware and storage", phase: "1", state: "done" },
  { label: "Local chat, memory, knowledge and models", phase: "2", state: "done, see disclosures" },
  { label: "Skills, /learn, benchmarks and levels", phase: "3", state: "done" },
  { label: "/train, training jobs and checkpoints", phase: "4", state: "done" },
  { label: "Device pairing, revocation and audit", phase: "5", state: "no account server" },
  { label: "Mobile pairing over a pinned certificate", phase: "6", state: "needs a dev build" },
  { label: "Direct device sync, projects, encrypted relay", phase: "7", state: "no relay server" },
  {
    label: "Portable .myai export, import and encryption",
    phase: "8",
    state: "no scheduled backup",
  },
  {
    label: "Local API and scoped capability permissions",
    phase: "9",
    state: "no web authorization",
  },
  {
    label: "Creative skills: games learnable, media honest",
    phase: "10",
    state: "no generation yet",
  },
];

export default function HomePage() {
  return (
    <div>
      {/* Hero. Asymmetric on purpose: the claim takes the wide column and the ledger that
          backs it sits alongside, so the page opens with the promise and the receipt. */}
      <section className="ruled animate-rise grid gap-10 md:grid-cols-12 md:gap-10">
        <div className="md:col-span-7">
          <p className="eyebrow text-accent">{SITE.tagline}</p>
          <h1 className="display mt-5 text-[2.75rem] sm:text-6xl md:text-[4.25rem]">
            A personal AI you
            <br />
            actually own.
          </h1>
          <p className="mt-6 max-w-xl text-lg text-fg-muted">{SITE.description}</p>
          <div className="mt-9 flex flex-col gap-3 sm:flex-row">
            <Link
              href="/download"
              className="rounded-sharp bg-fg px-6 py-3 text-center font-medium text-bg transition-opacity hover:opacity-85"
            >
              Download
            </Link>
            <Link
              href="/features"
              className="rounded-sharp border border-fg px-6 py-3 text-center font-medium transition-colors hover:bg-fg hover:text-bg"
            >
              See what it does
            </Link>
          </div>
          <p className="mt-4 text-sm text-fg-muted">
            Free, and nothing to sign up for. The{" "}
            <Link className="underline underline-offset-4 hover:text-fg" href="/privacy">
              privacy promise
            </Link>{" "}
            explains what that buys you.
          </p>
        </div>

        <aside className="panel self-start p-5 md:col-span-5 md:p-6" aria-labelledby="ledger">
          <h2 id="ledger" className="eyebrow text-fg-faint">
            What leaves this machine
          </h2>
          <dl className="mt-4">
            {ledger.map((row) => (
              <div
                key={row.what}
                className="flex items-baseline justify-between gap-4 border-b border-border py-2.5 last:border-b-0"
              >
                <dt className="text-sm">{row.what}</dt>
                <dd
                  className={`datum shrink-0 text-right ${row.emphasis ? "text-accent" : "text-fg-muted"}`}
                >
                  {row.leaves}
                </dd>
              </div>
            ))}
          </dl>
          <p className="mt-4 text-xs text-fg-muted">
            Not a screenshot — a list you can check against the{" "}
            <Link className="underline underline-offset-4 hover:text-fg" href="/legal/privacy">
              privacy policy
            </Link>
            .
          </p>
        </aside>
      </section>

      {/* An indexed list, not a card grid. The rules carry the structure. */}
      <section className="mt-16 border-t border-border sm:mt-24">
        <dl>
          {pillars.map((p, i) => (
            <div
              key={p.title}
              className="group grid items-baseline gap-x-6 gap-y-2 border-b border-border py-6 transition-colors hover:bg-bg-elevated sm:grid-cols-12 sm:py-7"
            >
              <dt className="flex items-baseline gap-4 sm:col-span-4">
                <span className="datum text-fg-faint transition-colors group-hover:text-accent">
                  {String(i + 1).padStart(2, "0")}
                </span>
                <span className="display text-2xl sm:text-3xl">{p.title}</span>
              </dt>
              <dd className="text-fg-muted sm:col-span-8 sm:text-lg">{p.body}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="mt-20 sm:mt-28">
        <div className="max-w-2xl">
          <p className="eyebrow text-fg-faint">Build status</p>
          <h2 className="display mt-3 text-3xl sm:text-4xl">Where the project is</h2>
          <p className="mt-4 text-fg-muted">
            MyAI Academy is built phase by phase, by{" "}
            <a
              className="underline underline-offset-4 hover:text-fg"
              href={SITE.authorUrl}
              rel="author noopener noreferrer"
              target="_blank"
            >
              {SITE.author}
            </a>
            . This table names what is missing, not just what works, because a status page that only
            lists wins is a marketing page.
          </p>
        </div>

        <table className="mt-10 w-full border-collapse text-left">
          <caption className="sr-only">Build status by phase</caption>
          <thead>
            <tr className="border-b border-fg">
              <th scope="col" className="eyebrow text-fg-faint py-2 pr-4 font-normal">
                Phase
              </th>
              <th scope="col" className="eyebrow text-fg-faint py-2 pr-4 font-normal">
                Capability
              </th>
              <th scope="col" className="eyebrow text-fg-faint py-2 text-right font-normal">
                State
              </th>
            </tr>
          </thead>
          <tbody>
            {status.map((s) => (
              <tr
                key={s.label}
                className="border-b border-border align-baseline transition-colors hover:bg-bg-elevated"
              >
                <td className="datum py-4 pr-4 text-fg-faint whitespace-nowrap">{s.phase}</td>
                <td className="py-4 pr-4">{s.label}</td>
                <td className="datum py-4 text-right">
                  <span className={s.state.startsWith("done") ? "text-fg-muted" : "text-accent"}>
                    {s.state}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        <p className="mt-6 text-sm text-fg-muted">
          Every limit above is written out in the{" "}
          <Link className="underline underline-offset-4 hover:text-fg" href="/disclosures">
            disclosures
          </Link>
          , which is the page to read before trusting any of this with something that matters.
        </p>
      </section>
    </div>
  );
}
