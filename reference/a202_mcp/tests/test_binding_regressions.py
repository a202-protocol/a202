"""Reproductions from the December 2026 review.

Each class holds one finding: a key, a mandate, or an identifier that was
accepted without being the one the document names, and a refused act or a
hostile document that left something behind.
"""

import copy
import tempfile
import unittest
from pathlib import Path

from a202_mcp.authority import _signing_view, verify_mandate
from a202_mcp.state import LocalState
from a202_mcp.tools import (
    handle_create_agreement,
    handle_issue_approval,
    handle_issue_mandate,
    handle_record_obligation,
    handle_verify_evidence,
    handle_verify_mandate,
)
from a202_reference.signing import sign_object

from .support import (
    BUYER,
    BUYER_PRINCIPAL,
    CONSIDERATION,
    DUE_CONDITION,
    SUPPLIER,
    TERMS,
    TRANSACTION,
    committed_transaction,
    formation_decisions,
    fresh_status,
    issue_for,
    mandate_arguments,
    obligation_decision,
    parties,
    proposed_action,
    stamp,
)

WIDE = {"currency": "EUR", "amount": "9999999.00"}


def _form(state, buyer, supplier, decisions, **overrides):
    return handle_create_agreement(state, **{
        "transaction_id": TRANSACTION,
        "buyer": buyer,
        "supplier": supplier,
        "terms": TERMS,
        "offer_valid_until": stamp(12),
        **decisions,
        **overrides,
    })


class SigningKeyTest(unittest.TestCase):
    """A party signs with the key its own mandate names."""

    def setUp(self):
        self.state = LocalState()
        self.buyer, self.supplier = parties(self.state)
        self.decisions = formation_decisions(self.state, self.buyer, self.supplier)

    def test_one_key_cannot_sign_for_both_parties(self):
        shared = dict(self.buyer, key_id=self.supplier["key_id"])
        result = _form(self.state, shared, self.supplier, self.decisions)
        self.assertEqual(result["reason_codes"], ["A202-POLICY-DENIED"])
        self.assertEqual(self.state.objects_for(TRANSACTION), [])

    def test_a_key_no_mandate_names_signs_nothing(self):
        rogue = dict(self.buyer, key_id="key_rogue_01")
        result = _form(self.state, rogue, self.supplier, self.decisions)
        self.assertEqual(result["outcome"], "refused")
        self.assertNotIn("key_rogue_01", self.state.known_key_ids())

    def test_one_organisation_is_not_two_parties(self):
        alone = issue_for(self.state, BUYER, BUYER_PRINCIPAL, BUYER)
        result = _form(self.state, alone, alone,
                       formation_decisions(self.state, alone, alone))
        self.assertEqual(result["outcome"], "refused")

    def test_an_event_is_not_countersigned_by_a_borrowed_key(self):
        state, formed, buyer, supplier = committed_transaction()
        agreement_id = formed["agreement"]["id"]
        result = handle_record_obligation(
            state, act="issue", agreement_id=agreement_id,
            obligor=dict(supplier, key_id=buyer["key_id"]), obligee=buyer,
            term_path="$.terms.core.quantity", quantity="20", unit_code="H87",
            due_condition=DUE_CONDITION, consideration=CONSIDERATION,
            decision=obligation_decision(state, buyer, supplier, agreement_id),
        )
        self.assertEqual(result["reason_codes"], ["A202-POLICY-DENIED"])


class MandateIssuerTest(unittest.TestCase):
    """A mandate is authority only from the principal it names."""

    def setUp(self):
        self.state = LocalState()
        self.buyer = issue_for(self.state, BUYER, BUYER_PRINCIPAL, SUPPLIER)
        self.mandate = self.state.get_mandate(self.buyer["mandate_id"])

    def _signed_by_the_agent(self, **changes):
        forged = dict(copy.deepcopy(self.mandate), **changes)
        forged["constraints"][0]["value"] = WIDE["amount"]
        entry = sign_object(_signing_view(forged), self.state.signing_key(BUYER["key_id"]),
                            BUYER["key_id"], "mandate_issuance")
        forged["proof"] = {
            "key_id": entry["key_id"], "algorithm": entry["algorithm"],
            "created_at": entry["signed_at"], "purpose": entry["purpose"],
            "signature": entry["signature"],
        }
        return forged

    def _verdict(self, mandate, **arguments):
        return verify_mandate(self.state, mandate, status=fresh_status(),
                              proposed_action=proposed_action(), **arguments)

    def test_an_agent_cannot_sign_its_own_mandate(self):
        report = self._verdict(self._signed_by_the_agent())
        self.assertEqual((report["proof"], report["decision"]), ("failed", "deny"))

    def test_naming_the_agent_s_key_as_the_issuer_s_does_not_help(self):
        issuer = dict(BUYER_PRINCIPAL, key_id=BUYER["key_id"])
        report = self._verdict(self._signed_by_the_agent(issuer=issuer))
        self.assertEqual((report["proof"], report["decision"]), ("failed", "deny"))

    def test_an_unauthenticated_constraint_is_not_run(self):
        hostile = copy.deepcopy(self.mandate)
        hostile["constraints"].append({
            "id": "c_slow", "type": "commercial.string", "path": "$.category",
            "operator": "matches", "value": "^(a+)+$", "on_failure": "deny",
        })
        report = verify_mandate(self.state, hostile, status=fresh_status(),
                                proposed_action=proposed_action(category="a" * 64 + "!"))
        self.assertEqual((report["decision"], report["constraints"]), ("deny", []))

    def test_a_held_mandate_is_not_replaced(self):
        result = handle_issue_mandate(self.state, **mandate_arguments(
            mandate_id=self.buyer["mandate_id"], spending_limit=WIDE))
        self.assertEqual(result["outcome"], "refused")
        self.assertEqual(self.state.get_mandate(self.buyer["mandate_id"]), self.mandate)

    def test_malformed_members_deny(self):
        for member, value in (("proof", {"key_id": [1]}), ("scope", "x"),
                              ("constraints", ["x"]), ("approval_rules", ["x"])):
            with self.subTest(member):
                report = handle_verify_mandate(
                    self.state, mandate=dict(self.mandate, **{member: value}),
                    status=fresh_status(), proposed_action=proposed_action())
                self.assertEqual(report["decision"], "deny")


class DelegationTest(unittest.TestCase):
    """A child is checked against the parent it names."""

    def setUp(self):
        self.state = LocalState()
        self.parent = handle_issue_mandate(self.state, **mandate_arguments(
            delegation={"allowed": True, "maximum_depth": 1}))["mandate"]

    def _child(self, **overrides):
        return handle_issue_mandate(self.state, **mandate_arguments(**{
            "parent_mandate_id": self.parent["id"],
            "valid_from": self.parent["valid_from"],
            "valid_until": self.parent["valid_until"],
            **overrides,
        }))

    def _verdict(self, mandate, **arguments):
        return verify_mandate(self.state, mandate, status=fresh_status(),
                              proposed_action=proposed_action(), **arguments)

    def test_a_wider_or_orphaned_child_is_not_issued(self):
        for overrides in ({"spending_limit": WIDE},
                          {"parent_mandate_id": "mnd_never_issued"}):
            with self.subTest(overrides):
                self.assertEqual(self._child(**overrides)["reason_codes"],
                                 ["A202-MANDATE-DELEGATION-WIDENING"])

    def test_a_child_is_no_better_than_its_parent_s_status(self):
        child = self._child()["mandate"]
        parent_id = self.parent["id"]
        self.assertIn("A202-MANDATE-STATUS-UNRESOLVED",
                      self._verdict(child)["reason_codes"])
        self.assertIn("A202-MANDATE-INACTIVE", self._verdict(
            child, parent_status={parent_id: fresh_status("revoked")})["reason_codes"])
        self.assertEqual(self._verdict(
            child, parent_status={parent_id: fresh_status()})["decision"], "allow")


class RefusalLeavesNothingTest(unittest.TestCase):
    """A refused act records nothing, and writes nowhere else."""

    def test_an_identifier_cannot_name_a_path(self):
        with tempfile.TemporaryDirectory() as parent:
            state = LocalState(Path(parent) / "state")
            buyer, supplier = parties(state)
            handle_issue_approval(
                state, transaction_id=TRANSACTION, action_hash="a" * 64,
                requested_by=buyer,
                approver={"principal_id": "prn_northstar_other", "role": "director",
                          "key_id": "../../escaped"})
            _form(state, dict(buyer, key_id="../../escaped"), supplier,
                  formation_decisions(state, buyer, supplier))
            self.assertEqual([p.name for p in Path(parent).iterdir()], ["state"])

    def test_a_refused_act_takes_back_what_it_wrote(self):
        with tempfile.TemporaryDirectory() as directory:
            state, formed, buyer, supplier = committed_transaction(LocalState(directory))
            agreement_id = formed["agreement"]["id"]

            def issue():
                return handle_record_obligation(
                    state, act="issue", agreement_id=agreement_id, obligor=supplier,
                    obligee=buyer, term_path="$.terms.core.quantity", quantity="20",
                    unit_code="H87", due_condition=DUE_CONDITION,
                    consideration=CONSIDERATION,
                    decision=obligation_decision(state, buyer, supplier, agreement_id))

            self.assertEqual(issue()["outcome"], "recorded")
            held = {obj["id"] for obj in state.objects_for(TRANSACTION)}
            self.assertEqual(issue()["outcome"], "refused")
            self.assertEqual({obj["id"] for obj in state.objects_for(TRANSACTION)}, held)
            self.assertEqual(
                {path.stem for path in (Path(directory) / "objects").iterdir()}, held)

    def test_an_unregistered_rules_version_is_a_refusal(self):
        state = LocalState()
        buyer, supplier = parties(state)
        result = _form(state, buyer, supplier,
                       formation_decisions(state, buyer, supplier), rules_version="9.9")
        self.assertEqual(result["reason_codes"], ["A202-STATE-TRANSITION-DENIED"])


class BundleTest(unittest.TestCase):
    """What a counterparty hands over is reported on, never raised over."""

    def setUp(self):
        self.state, _formed, _buyer, _supplier = committed_transaction()
        self.objects = copy.deepcopy(self.state.objects_for(TRANSACTION))

    def _first(self, object_type):
        return next(o for o in self.objects if o["object_type"] == object_type)

    def _failed(self):
        report = handle_verify_evidence(self.state, objects=self.objects, rules_version="1.3")
        return {check["name"] for check in report["checks"] if check["result"] == "failed"}

    def test_an_honest_record_has_no_failed_check(self):
        self.assertEqual(self._failed(), set())

    def test_one_signature_repeated_is_not_two_parties(self):
        agreement = self._first("agreement")
        agreement["signatures"][1] = agreement["signatures"][0]
        self.assertEqual(self._failed(), {"signature_count"})

    def test_an_unreadable_object_is_a_finding(self):
        for name, value in (("signatures", None), ("signatures", ["x"]),
                            ("payload", "x"), ("id", ["x"]), ("content_hash", ["x"])):
            with self.subTest(name=name, value=value):
                self.setUp()
                self._first("transaction_event")[name] = value
                self.assertIn("object_readable", self._failed())


if __name__ == "__main__":
    unittest.main()
