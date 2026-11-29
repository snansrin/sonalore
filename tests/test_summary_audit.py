import unittest
from sonalore.summary_audit import audit_claims


class SummaryAuditTests(unittest.TestCase):
    def test_only_explicit_human_verdicts_count(self):
        data=[dict(verdict='supported')]*90+[dict(verdict='contradicted',decision_error=True)]*5+[dict(verdict='uncertain')]*5
        result=audit_claims(data)
        self.assertEqual(result['reviewed_claims'],100)
        self.assertEqual(result['supported_fraction'],.9)
        self.assertEqual(result['decision_errors'],5)
        self.assertTrue(result['minimum_100_reviewed'])
        self.assertFalse(audit_claims(data[:1])['minimum_100_reviewed'])
        with self.assertRaises(ValueError): audit_claims([{'verdict':'AI guesses'}])
