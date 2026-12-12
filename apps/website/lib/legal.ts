// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Biobodinc. Part of MyAI Academy.
/**
 * The facts the legal pages need that live outside the code.
 *
 * These are gathered here rather than written into the prose because every one of them is a
 * decision only the publisher can make, and because getting one wrong should be a one-line
 * change rather than a hunt through two documents. `reviewed` gates a banner on both pages:
 * while it is false they say they are a draft that no lawyer has read, which is the truthful
 * state of any document generated rather than advised.
 */

/**
 * Where the publisher actually lives. Governing law is derived from this rather than written
 * out, because the two clauses that use it have to agree and because the honest answer
 * changes shape depending on how much is known.
 *
 * The country is known. The state is not, and that distinction is real rather than
 * pedantic: in the United States the law of contract is state law, not federal law, so
 * "the laws of the United States" names no body of rules that could decide a contract
 * dispute. Naming the wrong state would be worse — a forum with no connection to either
 * party is the kind of clause a court disregards — so until the real one is known the
 * clause points at the federal and state courts of the publisher's residence without
 * asserting which state that is. Fill `state` in and both clauses tighten by themselves.
 */
const RESIDENCE = {
  country: "United States",
  state: "",
} as const;

export const LEGAL = {
  /**
   * The party the contract is with. A registered company limits personal liability in a way
   * no wording in a terms document can; an individual trading under a name does not.
   */
  entity: "Biobodinc",
  entityKind: "individual" as "individual" | "company",

  residence: RESIDENCE,

  /**
   * The body of law these documents are read under. Phrased as the publisher's state of
   * residence rather than as the country, so that it names a determinate body of contract
   * law without naming a state that might be the wrong one.
   */
  jurisdiction: RESIDENCE.state
    ? `the State of ${RESIDENCE.state}, ${RESIDENCE.country}`
    : `the publisher's state of residence in the ${RESIDENCE.country}`,

  /** The courts that hear a dispute. */
  courts: RESIDENCE.state
    ? `the state and federal courts sitting in ${RESIDENCE.state}`
    : "the state and federal courts of that state",

  /**
   * Where legal, privacy and security notices are received. One mailbox for all three: a
   * project this size splitting them would only mean three places to forget to check.
   *
   * It has to be an address that actually receives mail. The previous value was on a domain
   * with no mail set up, so every message would have bounced — worse than naming none, since
   * a policy exists partly to give people a working route to exercise their rights. Swap this
   * for an address on biobod.net once that domain has mail routing.
   */
  contactEmail: "biobodinc@gmail.com",
  privacyEmail: "biobodinc@gmail.com",
  securityEmail: "biobodinc@gmail.com",

  /**
   * 13 is the floor set by COPPA in the United States; the EU's GDPR lets member states set
   * the digital-consent age anywhere from 13 to 16, so 16 is the safe number there.
   */
  minimumAge: 13,
  minimumAgeEea: 16,

  effectiveDate: "2026-10-01",
  lastUpdated: "2026-12-12",

  /** Flip to true only once a lawyer has actually read these. */
  reviewed: false,
} as const;
