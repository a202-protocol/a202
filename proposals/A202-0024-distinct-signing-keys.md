# A202-0024: One key signing twice meets a requirement for two signatures

**Status:** 3. Fixtures and compatibility, of [README.md](README.md) section 3. The specification text, the runner change and the fixtures are carried by the pull request that submits this proposal, and nothing lands until it is merged.

**Date:** 28 December 2026

**Status of this document:** Informative in full. It states no requirement on an implementation. The normative material it amends is [canonical-commercial-model-v0.1.md](../schemas/canonical-commercial-model-v0.1.md) section 10, [evidence-verification-v0.1.md](../evidence/evidence-verification-v0.1.md) step 2, and [conformance/run-conformance.py](../conformance/run-conformance.py).

## 1. Problem

Section 10 of the canonical model forms an agreement only when both parties sign the agreement hash. The runner checks that by counting entries in the `signatures` array. An agreement whose `signatures` holds the buyer's entry twice has two entries, satisfies the schema's `minItems` of 2, and passes the runner both as a single object and inside a bundle. The supplier has signed nothing.

The same gap exists on an invitation acceptance. The runner looks for one signature with purpose `invitation_claim` and one with purpose `object_issuance`, and does not look at who made them. An operator that signs under both purposes with its own key produces an onboarding record that passes, although section 3 of the invitation document requires the claimant to attest with its own key.

In commercial terms: a buyer takes the supplier's offer, writes the agreement, signs it twice, and presents it as executed. A relying party that treats the published suite as its acceptance test reads it as an agreement both sides signed.

The specification text allows the misreading. Step 2 of the verification procedure says an agreement "carries at least two" signatures and never says two of what.

Verifying the signature values does not close this. Both copies are valid signatures over the right bytes, under a real key, for the right purpose.

## 2. Change

1. **Canonical model, section 10, item 7** becomes: "both parties sign the agreement hash, each under its own key: two signatures under one `key_id` are one signature;"

2. **Evidence verification, step 2, item 4** gains: "A count is of distinct `key_id` values, never of entries: a key that appears twice is counted once, and the two signatures on an invitation acceptance MUST be under different keys."

3. **The runner counts distinct keys** in both places it checks an agreement's signatures. For an invitation acceptance it requires the claim and the issuance to come from at least two keys between them.

No reason code is added. A repeated signature leaves a required signature absent, which `A202-EVIDENCE-SIGNATURE-INVALID` already covers for an agreement and `A202-INVITATION-CLAIM-UNSIGNED` for an invitation acceptance.

A repeated entry is not itself an offence. An agreement carrying the buyer's signature twice and the supplier's once has two distinct keys and is accepted.

## 3. What this does not settle

Distinct keys are necessary and not sufficient. A buyer holding two keys can still sign once with each. Refusing that needs each `key_id` resolved to the organisation that controls it, through the `key_record` or the party's mandate, and no bundle in the fixture set carries a key record. The same applies to one public key registered under two identifiers. A verifier that can resolve keys should make both checks, and this proposal does not claim the runner does.

Whether that resolution becomes a requirement at step 2, and what a verifier reports when a key does not resolve, is left as a question for a later proposal.

## 4. Alternatives considered

**`uniqueItems` in the schema.** It refuses only byte-identical entries. Changing `signed_at` by one second makes the two entries different and the gap is back.

**Compare signature values.** ES256 signatures are normally randomised, so one key signing the same bytes twice yields two different values.

**Require the full key-to-party check now.** This is the stronger rule and the right direction. It needs key records or mandates in every bundle that carries an agreement, which changes what a party has to disclose, so it should be argued separately. Holding this correction for it would leave the simpler gap open.

**Do nothing.** The suite would go on certifying as executed an agreement that one party never signed.

## 5. Compatibility

No schema changes, and no existing fixture changes classification. Every positive fixture that carries two signatures already carries two keys.

An implementation that counts entries accepts objects the revised text refuses, and has to change. Objects two parties really signed are unaffected. A party that uses one `key_id` for both sides of an agreement, in a test environment for example, has to issue a second key.

[RELEASES.md](../RELEASES.md) section 2 treats an ambiguous change as MAJOR. This one makes explicit what "both parties sign" already meant, but an implementation that passed the suite before can fail it after, so it is read as MAJOR here. During `0.x`, section 4 of that document lets it land in a MINOR increment with this section as the migration note.

## 6. Fixtures

| Fixture | Kind | Refused with |
|---|---|---|
| `negative/agreement-repeated-signature.json` | kernel | `A202-EVIDENCE-SIGNATURE-INVALID` |
| `negative/evidence-bundle-agreement-repeated-signature.json` | bundle | `A202-EVIDENCE-SIGNATURE-INVALID` |
| `negative/invitation-acceptance-one-key-both-purposes.json` | kernel | `A202-INVITATION-CLAIM-UNSIGNED` |

The runner before this change accepts all three. With the change it refuses all three, and the 148 existing fixtures keep their classification.

The allow direction is carried by fixtures already in the set: `valid-agreement-direct-formation.json`, `valid-agreement-amendment.json`, and `valid-invitation-acceptance.json`.

## 7. Origin

Found in December 2026 during a maintainer review of the runner against the specification text. The reference verifier had the same defect on agreements and was corrected in pull request 5; this change applies the same count to every object type there.
