import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

import unittest

from app.classification_guardrail_policy import GuardrailPolicy
from app.classification_guardrails import apply_guardrails


class ApplyGuardrailsTests(unittest.TestCase):

    # ---- Rule 1: SMB-exploit-like pattern ----

    def test_guardrails_override_normal_for_smb_exploit_like_flow(self):
        """dst_port 445 + packet_count >= 3 + SVM anomaly + LLM Normal → Suspicious."""
        classification = {
            "llm_raw_label": "Normal",
            "llm_confidence": 0.52,
            "final_label": "Normal",
            "final_reason": "no suspicious activity detected",
            "guardrail_candidate": True,
        }
        flow = {
            "five_tuple": {"dst_port": 445, "protocol": "TCP"},
            "flow_metadata": {"packet_count": 10},
        }

        result = apply_guardrails(
            flow=flow, classification=classification, svm_confidence=0.91
        )

        self.assertEqual(result["final_label"], "Suspicious")
        self.assertTrue(result["guardrail_adjusted"])
        self.assertIn("smb_exploit_pattern", result["final_reason"])

    def test_guardrails_do_not_override_when_not_smb_port(self):
        """Non-445 port should not trigger SMB rule, and SVM not strong enough for rule 4."""
        classification = {
            "llm_raw_label": "Normal",
            "llm_confidence": 0.52,
            "final_label": "Normal",
            "final_reason": "looks normal",
            "guardrail_candidate": True,
        }
        flow = {
            "five_tuple": {"dst_port": 80, "protocol": "TCP"},
            "flow_metadata": {"packet_count": 10},
        }

        result = apply_guardrails(
            flow=flow, classification=classification, svm_confidence=0.8
        )

        self.assertEqual(result["final_label"], "Normal")
        self.assertFalse(result["guardrail_adjusted"])

    def test_guardrails_do_not_override_when_packet_count_low(self):
        """SMB port but fewer than 3 packets should not trigger rule 1."""
        classification = {
            "llm_raw_label": "Normal",
            "llm_confidence": 0.52,
            "final_label": "Normal",
            "final_reason": "looks normal",
            "guardrail_candidate": True,
        }
        flow = {
            "five_tuple": {"dst_port": 445, "protocol": "TCP"},
            "flow_metadata": {"packet_count": 2},
        }

        result = apply_guardrails(
            flow=flow, classification=classification, svm_confidence=0.8
        )

        self.assertEqual(result["final_label"], "Normal")
        self.assertFalse(result["guardrail_adjusted"])

    def test_guardrails_do_not_override_when_svm_low(self):
        """SMB port but SVM not confident enough."""
        classification = {
            "llm_raw_label": "Normal",
            "llm_confidence": 0.52,
            "final_label": "Normal",
            "final_reason": "looks normal",
            "guardrail_candidate": True,
        }
        flow = {
            "five_tuple": {"dst_port": 445, "protocol": "TCP"},
            "flow_metadata": {"packet_count": 10},
        }

        result = apply_guardrails(
            flow=flow, classification=classification, svm_confidence=0.5
        )

        self.assertEqual(result["final_label"], "Normal")
        self.assertFalse(result["guardrail_adjusted"])

    # ---- Rule 2: High LLM confidence Normal is preserved ----

    def test_guardrails_preserve_high_confidence_normal(self):
        """LLM Normal with high confidence should survive even with SMB port."""
        classification = {
            "llm_raw_label": "Normal",
            "llm_confidence": 0.95,
            "final_label": "Normal",
            "final_reason": "benign SMB traffic",
            "guardrail_candidate": True,
        }
        flow = {
            "five_tuple": {"dst_port": 445, "protocol": "TCP"},
            "flow_metadata": {"packet_count": 10},
        }

        result = apply_guardrails(
            flow=flow, classification=classification, svm_confidence=0.91
        )

        self.assertEqual(result["final_label"], "Normal")
        self.assertFalse(result["guardrail_adjusted"])

    # ---- Non-candidate guardrail skip ----

    def test_guardrails_skip_when_not_candidate(self):
        """Non-Normal, non-failure classifications are never inspected."""
        classification = {
            "llm_raw_label": "Exploit",
            "llm_confidence": 0.88,
            "final_label": "Exploit",
            "final_reason": "exploit detected",
            "guardrail_candidate": False,
        }
        flow = {
            "five_tuple": {"dst_port": 445, "protocol": "TCP"},
            "flow_metadata": {"packet_count": 10},
        }

        result = apply_guardrails(
            flow=flow, classification=classification, svm_confidence=0.91
        )

        self.assertEqual(result["final_label"], "Exploit")
        self.assertFalse(result["guardrail_adjusted"])

    # ---- Rule 4: SVM strongly disagrees ----

    def test_guardrails_override_normal_when_svm_very_high(self):
        """SVM >= 0.9 + LLM Normal low confidence → Suspicious (even without port 445)."""
        classification = {
            "llm_raw_label": "Normal",
            "llm_confidence": 0.6,
            "final_label": "Normal",
            "final_reason": "nothing unusual",
            "guardrail_candidate": True,
        }
        flow = {
            "five_tuple": {"dst_port": 80, "protocol": "TCP"},
            "flow_metadata": {"packet_count": 5},
        }

        result = apply_guardrails(
            flow=flow, classification=classification, svm_confidence=0.95
        )

        self.assertEqual(result["final_label"], "Suspicious")
        self.assertTrue(result["guardrail_adjusted"])
        self.assertIn("svm_llm_conflict", result["final_reason"])

    def test_custom_policy_can_preserve_normal_for_scan_signal(self):
        classification = {
            "llm_raw_label": "Normal",
            "llm_confidence": 0.95,
            "final_label": "Normal",
            "final_reason": "nothing unusual",
            "guardrail_candidate": True,
            "evidence_signals": ["port_scan_pattern"],
        }
        flow = {
            "five_tuple": {"dst_port": 80, "protocol": "TCP"},
            "flow_metadata": {"packet_count": 5},
        }

        default_result = apply_guardrails(
            flow=flow, classification=classification, svm_confidence=0.75
        )
        custom_result = apply_guardrails(
            flow=flow,
            classification=classification,
            svm_confidence=0.75,
            policy=GuardrailPolicy(scan_conflict_threshold=0.8),
        )

        self.assertEqual(default_result["final_label"], "Suspicious")
        self.assertTrue(default_result["guardrail_adjusted"])
        self.assertEqual(custom_result["final_label"], "Normal")
        self.assertFalse(custom_result["guardrail_adjusted"])

    # ---- Original classification never mutated ----

    def test_guardrails_return_new_dict(self):
        """apply_guardrails must not mutate the input classification."""
        classification = {
            "llm_raw_label": "Normal",
            "llm_confidence": 0.4,
            "final_label": "Normal",
            "final_reason": "ok",
            "guardrail_candidate": True,
        }
        flow = {
            "five_tuple": {"dst_port": 445, "protocol": "TCP"},
            "flow_metadata": {"packet_count": 8},
        }

        original_final_label = classification["final_label"]
        _ = apply_guardrails(
            flow=flow, classification=classification, svm_confidence=0.91
        )

        self.assertEqual(classification["final_label"], original_final_label)

    # ---- Missing fields degrade gracefully ----

    def test_guardrails_handle_missing_fields_gracefully(self):
        """Missing five_tuple or flow_metadata should not crash."""
        classification = {
            "llm_raw_label": "Normal",
            "llm_confidence": None,
            "final_label": "Normal",
            "final_reason": "",
            "guardrail_candidate": True,
        }
        flow = {}

        result = apply_guardrails(
            flow=flow, classification=classification, svm_confidence=None
        )

        # No rule fires; return as-is
        self.assertEqual(result["final_label"], "Normal")
        self.assertFalse(result["guardrail_adjusted"])


if __name__ == "__main__":
    unittest.main()
