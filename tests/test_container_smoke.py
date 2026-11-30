"""Regression tests for the publishing workflow's embedded smoke check."""
import io
from contextlib import redirect_stdout
from email.message import Message
from pathlib import Path
import textwrap
import unittest
from unittest.mock import patch


WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "deploy.yml"


def smoke_script():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    step = workflow.split("- name: Verify packaged health endpoint and UI\n", 1)[1]
    return textwrap.dedent(step.split("python3 - <<'PY'\n", 1)[1].split("\n          PY", 1)[0])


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
