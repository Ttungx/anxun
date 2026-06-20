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


class BenignTrafficRecoveryTests(unittest.TestCase):
    """Reverse-direction guardrail: recover a Suspicious label back to Normal
    when the payload shows clear benign HTTP-response characteristics.

    NOTE on signal choice: real-traffic diagnostics showed svm_confidence is
    NOT a usable discriminator here — the SVM model mislabels Gmail (benign)
    as high-confidence anomaly (0.85-1.0), indistinguishable from genuine
    malware like Tinba/Miuref. The reliable benign/malicious discriminator
    lives in the payload text itself: Gmail is "HTTP/1.1 200 OK" responses,
    Miuref is "502 Bad Gateway" + encoded URLs, Tinba is DGA-style DNS names.
    """

    def _suspicious_classification(self, parse_status="ok"):
        return {
            "llm_raw_label": "Suspicious",
            "llm_confidence": 0.9,
            "final_label": "Suspicious",
            "final_reason": "model judged suspicious",
            "parse_status": parse_status,
            "guardrail_candidate": parse_status != "ok",
            "evidence_signals": [],
        }

    # ---- Recovery fires on benign HTTP responses ----

    def test_recovers_normal_http_200_response(self):
        """Gmail-style: HTTP/1.1 200 OK with normal headers on benign port → Normal."""
        result = apply_guardrails(
            flow={
                "five_tuple": {"dst_port": 443, "protocol": "TCP"},
                "flow_metadata": {"packet_count": 3},
                "flow_text": "HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\nServer: gws",
            },
            classification=self._suspicious_classification(),
            svm_confidence=0.95,  # SVM mislabels Gmail as high-confidence anomaly
        )

        self.assertEqual(result["final_label"], "Normal")
        self.assertTrue(result["guardrail_adjusted"])
        self.assertIn("recovered_to_normal", result["final_reason"])

    def test_recovers_normal_http_200_on_port_80(self):
        """Benign HTTP 200 OK on port 80 also recovered (Gmail case)."""
        result = apply_guardrails(
            flow={
                "five_tuple": {"dst_port": 80, "protocol": "TCP"},
                "flow_metadata": {"packet_count": 4},
                "flow_text": "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nDate: now",
            },
            classification=self._suspicious_classification(),
            svm_confidence=0.9,
        )

        self.assertEqual(result["final_label"], "Normal")
        self.assertTrue(result["guardrail_adjusted"])

    def test_recovers_normal_http_302_redirect(self):
        """A 302 redirect response is also a normal web response."""
        result = apply_guardrails(
            flow={
                "five_tuple": {"dst_port": 443, "protocol": "TCP"},
                "flow_metadata": {"packet_count": 2},
                "flow_text": "HTTP/1.1 302 Found\r\nLocation: /mail/\r\n",
            },
            classification=self._suspicious_classification(),
            svm_confidence=0.9,
        )

        self.assertEqual(result["final_label"], "Normal")
        self.assertTrue(result["guardrail_adjusted"])

    def test_recovers_normal_google_http_request(self):
        """Gmail-style: a GET request to a known benign Google host on a
        benign port recovers to Normal even with binary prefix bytes."""
        result = apply_guardrails(
            flow={
                "five_tuple": {"dst_port": 80, "protocol": "TCP"},
                "flow_metadata": {"packet_count": 5},
                "flow_text": "w\\nd)\\nGET http://www.google.ro/account",
            },
            classification=self._suspicious_classification(),
            svm_confidence=0.95,
        )

        self.assertEqual(result["final_label"], "Normal")
        self.assertTrue(result["guardrail_adjusted"])

    def test_recovers_normal_webmail_http_request(self):
        """A GET to a mail.* / gmail.com host is benign webmail traffic."""
        result = apply_guardrails(
            flow={
                "five_tuple": {"dst_port": 443, "protocol": "TCP"},
                "flow_metadata": {"packet_count": 3},
                "flow_text": "GET https://mail.google.com/mail/u/0/ HTTP/1.1",
            },
            classification=self._suspicious_classification(),
            svm_confidence=0.95,
        )

        self.assertEqual(result["final_label"], "Normal")
        self.assertTrue(result["guardrail_adjusted"])

    # ---- Recovery does NOT fire on malicious payloads (key safety) ----

    def test_does_not_recover_miuref_502_bad_gateway(self):
        """Miuref-style: 502 Bad Gateway + encoded URL → stays Suspicious."""
        result = apply_guardrails(
            flow={
                "five_tuple": {"dst_port": 80, "protocol": "TCP"},
                "flow_metadata": {"packet_count": 4},
                "flow_text": "GET /R8nvgFP2S%2bOJevWlBehgHfaUD HTTP/1.1 502 Bad Gateway",
            },
            classification=self._suspicious_classification(),
            svm_confidence=1.0,
        )

        self.assertEqual(result["final_label"], "Suspicious")
        self.assertFalse(result["guardrail_adjusted"])

    def test_does_not_recover_dga_dns_query(self):
        """Tinba-style: random DGA-style subdomain on DNS → stays Suspicious."""
        result = apply_guardrails(
            flow={
                "five_tuple": {"dst_port": 53, "protocol": "UDP"},
                "flow_metadata": {"packet_count": 1},
                "flow_text": "ghxsihgjehgo.xyz query",
            },
            classification=self._suspicious_classification(),
            svm_confidence=0.9,
        )

        self.assertEqual(result["final_label"], "Suspicious")
        self.assertFalse(result["guardrail_adjusted"])

    def test_does_not_recover_when_payload_has_shell_command(self):
        """Benign-looking 200 OK but payload contains shell command → no recovery."""
        result = apply_guardrails(
            flow={
                "five_tuple": {"dst_port": 443, "protocol": "TCP"},
                "flow_metadata": {"packet_count": 3},
                "flow_text": "HTTP/1.1 200 OK\r\nwhoami\r\npowershell -enc payload",
            },
            classification=self._suspicious_classification(),
            svm_confidence=0.9,
        )

        self.assertEqual(result["final_label"], "Suspicious")
        self.assertFalse(result["guardrail_adjusted"])

    # ---- Recovery requires benign port ----

    def test_does_not_recover_on_non_benign_port(self):
        """200 OK on port 445 (SMB) is anomalous → stays Suspicious."""
        result = apply_guardrails(
            flow={
                "five_tuple": {"dst_port": 445, "protocol": "TCP"},
                "flow_metadata": {"packet_count": 4},
                "flow_text": "HTTP/1.1 200 OK\r\nServer: samba",
            },
            classification=self._suspicious_classification(),
            svm_confidence=0.5,
        )

        self.assertEqual(result["final_label"], "Suspicious")
        self.assertFalse(result["guardrail_adjusted"])

    def test_does_not_recover_on_random_high_port(self):
        """200 OK on a non-service high port (e.g. 1337) → stays Suspicious."""
        result = apply_guardrails(
            flow={
                "five_tuple": {"dst_port": 1337, "protocol": "TCP"},
                "flow_metadata": {"packet_count": 3},
                "flow_text": "HTTP/1.1 200 OK",
            },
            classification=self._suspicious_classification(),
            svm_confidence=0.5,
        )

        self.assertEqual(result["final_label"], "Suspicious")
        self.assertFalse(result["guardrail_adjusted"])

    # ---- Edge cases ----

    def test_recovery_fires_regardless_of_parse_status(self):
        """Recovery depends on payload evidence, not parse_status — both
        parse_failed and ok Suspicious labels are eligible."""
        for status in ["parse_failed", "parse_incomplete", "ok"]:
            classification = self._suspicious_classification(parse_status=status)
            result = apply_guardrails(
                flow={
                    "five_tuple": {"dst_port": 443, "protocol": "TCP"},
                    "flow_metadata": {"packet_count": 3},
                    "flow_text": "HTTP/1.1 200 OK\r\nServer: nginx",
                },
                classification=classification,
                svm_confidence=0.95,
            )
            self.assertEqual(
                result["final_label"], "Normal",
                f"should recover for parse_status={status}",
            )

    def test_normal_label_not_affected_by_recovery_path(self):
        """A genuine Normal label is never flipped (recovery only targets Suspicious)."""
        classification = {
            "llm_raw_label": "Normal",
            "llm_confidence": 0.95,
            "final_label": "Normal",
            "final_reason": "benign",
            "parse_status": "ok",
            "guardrail_candidate": True,
            "evidence_signals": [],
        }
        result = apply_guardrails(
            flow={
                "five_tuple": {"dst_port": 80, "protocol": "TCP"},
                "flow_metadata": {"packet_count": 4},
                "flow_text": "HTTP/1.1 200 OK",
            },
            classification=classification,
            svm_confidence=0.5,
        )

        self.assertEqual(result["final_label"], "Normal")
        self.assertFalse(result["guardrail_adjusted"])

    def test_empty_or_binary_payload_does_not_recover(self):
        """Payload without recognizable HTTP response structure (e.g. pure
        binary) stays Suspicious — we only recover on clear benign evidence."""
        result = apply_guardrails(
            flow={
                "five_tuple": {"dst_port": 443, "protocol": "TCP"},
                "flow_metadata": {"packet_count": 3},
                "flow_text": "\x16\x03\x01\x00\x05\x01\x00\x00\x01",
            },
            classification=self._suspicious_classification(),
            svm_confidence=0.9,
        )

        self.assertEqual(result["final_label"], "Suspicious")
        self.assertFalse(result["guardrail_adjusted"])


if __name__ == "__main__":
    unittest.main()
