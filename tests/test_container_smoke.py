"""Regression tests for the publishing workflow's embedded smoke checks."""
import io
import json
from contextlib import redirect_stdout
from email.message import Message
from pathlib import Path
import textwrap
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "deploy.yml"


def smoke_script(step_name="Verify packaged health endpoint and UI"):
    workflow = WORKFLOW.read_text(encoding="utf-8")
    step = workflow.split(f"- name: {step_name}\n", 1)[1]
    return textwrap.dedent(step.split("<<'PY'\n", 1)[1].split("\n          PY", 1)[0])


def response(body, content_type):
    result = io.BytesIO(body)
    result.status = 200
    result.headers = Message()
    result.headers["Content-Type"] = content_type
    return result


class ContainerSmokeTests(unittest.TestCase):
    def run_smoke(self, responses):
        output = io.StringIO()
        with patch("urllib.request.urlopen", side_effect=responses), \
                patch("time.sleep"), redirect_stdout(output):
            exec(compile(smoke_script(), str(WORKFLOW), "exec"), {})
        return output.getvalue()

    def test_connection_reset_retries_then_checks_ui(self):
        output = self.run_smoke([
            ConnectionResetError(104, "Connection reset by peer"),
            response(b'{"status": "healthy"}', "application/json"),
            response(b"<title>AI Logistics Assistant</title>", "text/html"),
        ])
        self.assertIn("Waiting for startup (1/60)", output)
        self.assertIn("Container health and packaged UI checks passed", output)

    def test_repeated_connection_resets_exhaust_retries(self):
        with patch("urllib.request.urlopen", side_effect=ConnectionResetError(104, "reset")) as request, \
                patch("time.sleep"), redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "Container did not become healthy"):
                exec(compile(smoke_script(), str(WORKFLOW), "exec"), {})
        self.assertEqual(request.call_count, 60)

    def test_recovery_does_not_allow_missing_ui(self):
        with self.assertRaisesRegex(AssertionError, "Root did not serve HTML"):
            self.run_smoke([
                ConnectionResetError(104, "Connection reset by peer"),
                response(b'{"status": "healthy"}', "application/json"),
                response(b'{"message": "UI missing"}', "application/json"),
            ])


class EmbeddingSmokeTests(unittest.TestCase):
    def run_smoke(self, vector, load_error=None):
        embeddings = ModuleType("app.embeddings")
        model = Mock()
        model.embed_text.return_value = vector
        embeddings.get_embedding_model = Mock(return_value=model, side_effect=load_error)
        resource = ModuleType("resource")
        resource.RUSAGE_SELF = 0
        resource.getrusage = Mock(return_value=SimpleNamespace(ru_maxrss=524288))
        output = io.StringIO()
        with patch.dict("sys.modules", {"app.embeddings": embeddings, "resource": resource}), \
                patch("time.perf_counter", side_effect=[10.0, 12.0, 13.0]), \
                redirect_stdout(output):
            exec(compile(smoke_script("Verify cold embedding model load"), str(WORKFLOW), "exec"), {})
        model.embed_text.assert_called_once_with("Warehouse closes at 6 PM")
        return json.loads(output.getvalue())

    def test_reports_valid_embedding_and_measured_timings_and_memory(self):
        report = self.run_smoke([0.25] * 384)
        self.assertEqual(report, {
            "status": "passed",
            "dimensions": 384,
            "cold_load_seconds": 2.0,
            "first_encode_seconds": 1.0,
            "peak_process_rss_mib": 512.0,
        })

    def test_rejects_wrong_dimensions_and_nonfinite_values(self):
        for vector in ([0.25] * 383, [0.25] * 385,
                       [float("nan")] + [0.25] * 383,
                       [float("inf")] + [0.25] * 383):
            with self.subTest(length=len(vector), first=vector[0]):
                with self.assertRaisesRegex(ValueError, "Expected 384 finite embedding values"):
                    self.run_smoke(vector)

    def test_model_download_failure_is_not_hidden(self):
        with self.assertRaisesRegex(OSError, "Model download failed"):
            self.run_smoke(None, load_error=OSError("Model download failed"))
