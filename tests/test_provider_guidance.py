"""Typed provider failures and bounded guidance against a loopback provider."""

import json
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from pocketchat import provider
from pocketchat.session import Session
from tests import _helpers as hp


class ProviderModelErrorTests(unittest.TestCase):
    def setUp(self):
        self.status = 404
        self.body = b""
        self.streaming = False
        self.requests = []
        case = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                case.requests.append(json.loads(self.rfile.read(length)))
                self.send_response(case.status)
                self.send_header("Content-Type", "text/event-stream" if case.streaming
                                 else "application/json")
                self.send_header("Content-Length", str(len(case.body)))
                self.end_headers()
                self.wfile.write(case.body)

            def log_message(self, *args):
                pass

        self.stub = hp.StubHTTPServer(Handler)
        self.addCleanup(self.stub.close)
        self.config = {"base_url": "http://127.0.0.1:%d/v1" % self.stub.port,
                       "model": "demo-model", "timeout_seconds": 3}

    def failure(self, payload):
        self.body = json.dumps(payload).encode()
        if self.streaming:
            self.body = b"data: " + self.body + b"\n\n"
        with self.assertRaises(provider.ProviderError) as failure:
            provider.complete(
                [{"role": "user", "content": "hi"}], self.config,
                "test-secret-value",
                on_delta=(lambda *args: None) if self.streaming else None)
        return failure.exception

    def test_explicit_model_error_codes_are_typed_on_http_errors(self):
        for status in (400, 404):
            self.status = status
            for field in ("code", "type"):
                for code in ("model_not_found", "model_not_found_error"):
                    with self.subTest(status=status, field=field, code=code):
                        error = self.failure({"error": {field: code,
                                                       "message": "unavailable"}})
                        self.assertEqual(error.error_type, "model_not_found")
                        self.assertEqual(error.status_code, status)
                        self.assertFalse(error.retryable)

    def test_json_success_status_can_carry_an_explicit_model_error(self):
        self.status = 200
        error = self.failure({"error": {"code": "model_not_found",
                                        "message": "unavailable"}})
        self.assertEqual(error.error_type, "model_not_found")
        self.assertEqual(error.status_code, 200)
        self.assertFalse(error.retryable)

    def test_streamed_explicit_model_errors_are_typed_and_redacted(self):
        self.status = 200
        self.streaming = True
        for field in ("code", "type"):
            with self.subTest(field=field):
                error = self.failure({"error": {
                    field: "model_not_found_error",
                    "message": "unavailable: test-secret-value"}})
                self.assertEqual(error.error_type, "model_not_found")
                self.assertNotIn("test-secret-value", str(error))
                self.assertIn("[redacted]", str(error))
                self.assertFalse(error.retryable)

    def test_redaction_precedes_clipping_at_each_error_boundary(self):
        credential = "BOUNDARY_SECRET_PREFIX_" + "s" * 100
        for mode in ("http", "json", "sse"):
            with self.subTest(mode=mode):
                self.status = 400 if mode == "http" else 200
                self.streaming = mode == "sse"
                self.body = json.dumps({"error": {"message": "x" * 1940 + credential}}).encode()
                if self.streaming:
                    self.body = b"data: " + self.body + b"\n\n"
                with self.assertRaises(provider.ProviderError) as caught:
                    provider.complete([{"role": "user", "content": "hello"}], self.config,
                                      credential, on_delta=(lambda *args: None) if self.streaming else None)
                self.assertNotIn("BOUNDARY_SECRET", caught.exception.message)
                self.assertLess(len(caught.exception.message), 2100)

    def test_generic_404_never_proves_a_missing_model(self):
        payloads = (
            {}, [], "model_not_found",
            {"code": "model_not_found"},
            {"error": "model_not_found"},
            {"error": {"message": "model_not_found"}},
            {"error": {"param": "model_not_found"}},
            {"error": {"code": "not_found", "param": "model"}},
            {"error": {"code": "model_not_found_extra"}},
            {"error": {"code": "MODEL_NOT_FOUND"}},
            {"error": {"code": " model_not_found "}},
            {"error": {"code": ["model_not_found"]}},
            {"error": {"type": {"code": "model_not_found"}}},
        )
        for payload in payloads:
            with self.subTest(payload=payload):
                error = self.failure(payload)
                self.assertEqual(error.error_type, "not_found")
                self.assertEqual(error.status_code, 404)
                self.assertFalse(error.retryable)

    def test_non_json_404_keeps_existing_contract(self):
        self.body = b"<html>model_not_found</html>"
        with self.assertRaises(provider.ProviderError) as failure:
            provider.complete([{"role": "user", "content": "hi"}],
                              self.config, "test-secret-value")
        self.assertEqual(failure.exception.error_type, "not_found")
        self.assertEqual(failure.exception.message,
                         "provider returned HTTP 404: <html>model_not_found</html>")

    def test_other_http_statuses_keep_type_retry_and_redaction(self):
        for status, error_type, retryable in (
                (400, "bad_request", False), (401, "unauthorized", False),
                (403, "forbidden", False), (408, "timeout", True),
                (413, "payload_too_large", False), (422, "unprocessable", False),
                (429, "rate_limited", True), (500, "http_error", True)):
            with self.subTest(status=status):
                self.status = status
                error = self.failure({"error": {
                    "code": "other_error", "message": "test-secret-value"}})
                self.assertEqual(error.error_type, error_type)
                self.assertEqual(error.status_code, status)
                self.assertEqual(error.retryable, retryable)
                self.assertNotIn("test-secret-value", error.message)
                self.assertIn("[redacted]", error.message)
                self.assertEqual(error.as_trace_error(),
                                 {"type": error_type, "message": error.message})

    def test_http_model_error_retains_bounded_redacted_message(self):
        error = self.failure({"error": {"code": "model_not_found",
                                        "message": "test-secret-value " + "x" * 4000}})
        self.assertEqual(error.error_type, "model_not_found")
        self.assertNotIn("test-secret-value", error.message)
        self.assertIn("[redacted]", error.message)
        self.assertIn("[clipped]", error.message)
        self.assertLess(len(error.message), 2100)

    def test_other_json_error_codes_keep_the_existing_error_contract(self):
        self.status = 200
        error = self.failure({"error": {"code": "unknown",
                                        "message": "test-secret-value"}})
        self.assertEqual(error.error_type, "provider_error")
        self.assertEqual(error.message, "provider reported an error: [redacted]")
        self.assertEqual(error.status_code, 200)
        self.assertFalse(error.retryable)

    def test_stream_message_text_does_not_classify_a_missing_model(self):
        self.status = 200
        self.streaming = True
        error = self.failure({"error": {"message": "model_not_found"}})
        self.assertEqual(error.error_type, "provider_error")
        self.assertEqual(error.message, "model_not_found")
        self.assertIsNone(error.status_code)

    def test_generic_streamed_error_redacts_the_request_credential(self):
        self.status = 200
        self.streaming = True
        error = self.failure({"error": {"message": "bad test-secret-value"}})
        self.assertEqual(error.error_type, "provider_error")
        self.assertEqual(error.message, "bad [redacted]")
        self.assertIsNone(error.status_code)

    def test_guarded_office_http_errors_do_not_start_reading_error_bodies(self):
        checks = []
        self.config["_transport_check"] = lambda: checks.append(True)
        error = self.failure({"error": {"code": "model_not_found"}})
        self.assertEqual(error.error_type, "http_error")
        self.assertEqual(error.message, "Provider returned HTTP 404")
        self.assertGreaterEqual(len(checks), 2)
        self.assertEqual(len(self.requests), 1)

    def test_session_keeps_the_404_distinction_after_discarding_http_status(self):
        config = dict(self.config, api_key_env="TEST_KEY",
                      max_context_chars=1000, summary_prefix_chars=40)
        for detail, error_type, guidance_term in (
                ({"code": "model_not_found"}, "model_not_found", "/model --id"),
                ({"message": "model_not_found"}, "not_found", "endpoint/api path")):
            with self.subTest(error_type=error_type), tempfile.TemporaryDirectory() as directory:
                self.body = json.dumps({"error": detail}).encode()
                session = Session(config, Path(directory) / "run.jsonl",
                                  api_key="test-secret-value")
                self.assertEqual(session.run(["hi"]), "failed")
                self.assertEqual(set(session.last_error), {"type", "message"})
                self.assertEqual(session.last_error["type"], error_type)
                guidance = provider.provider_error_guidance(session.last_error["type"])
                self.assertIn(guidance_term, guidance.lower())


class ProviderGuidanceTests(unittest.TestCase):
    def guidance(self, error_type, status_code=None):
        function = getattr(provider, "provider_error_guidance", None)
        self.assertTrue(callable(function), "provider_error_guidance must be reusable")
        return function(error_type, status_code)

    def test_guidance_has_distinct_bounded_next_actions(self):
        cases = (
            ("unauthorized", ("credential", "permission")),
            ("forbidden", ("credential", "permission")),
            ("model_not_found", ("/model --id", "model")),
            ("not_found", ("endpoint", "path", "model")),
            ("timeout", ("timeout", "retry")),
            ("connection_error", ("network", "endpoint")),
            ("rate_limited", ("wait", "limit")),
            ("malformed_response", ("response", "compatible")),
            ("incomplete_response", ("response", "retry")),
            ("incomplete_stream", ("response", "retry")),
        )
        results = {}
        for error_type, terms in cases:
            guidance = self.guidance(error_type)
            self.assertIsInstance(guidance, str)
            self.assertLessEqual(len(guidance), 300)
            for term in terms:
                self.assertIn(term, guidance.lower())
            results[error_type] = guidance
        self.assertNotEqual(results["model_not_found"], results["not_found"])
        self.assertGreaterEqual(len(set(results.values())), 8)

    def test_generic_http_status_can_supply_guidance_without_reclassification(self):
        for status, typed in ((401, "unauthorized"), (403, "forbidden"),
                              (404, "not_found"), (408, "timeout"),
                              (429, "rate_limited")):
            with self.subTest(status=status):
                self.assertEqual(self.guidance("http_error", status),
                                 self.guidance(typed))
        self.assertEqual(self.guidance("model_not_found", 404),
                         self.guidance("model_not_found"))

    def test_generic_http_error_without_status_has_useful_uncertain_guidance(self):
        guidance = self.guidance("http_error").lower()
        for term in ("http status", "endpoint", "path", "model"):
            self.assertIn(term, guidance)
        self.assertNotIn("model was not found", guidance)
        self.assertLessEqual(len(guidance), 300)

    def test_unknown_error_type_is_never_echoed_into_guidance(self):
        marker = "body-credential-test-secret-value\x1b[31m"
        guidance = self.guidance(marker)
        self.assertEqual(guidance, self.guidance("unknown"))
        self.assertNotIn(marker, guidance)
        self.assertNotIn("test-secret-value", guidance)
        self.assertNotIn("\x1b", guidance)
        self.assertGreater(len(guidance), 10)
        self.assertLessEqual(len(guidance), 300)


if __name__ == "__main__":
    unittest.main()
