import plistlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILDER = ROOT / "ios" / "build_shortcut.py"
SIGNED = ROOT / "ios" / "ForwardOTP.shortcut"


class ShortcutTests(unittest.TestCase):
    def test_builder_outputs_code_relay_workflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.shortcut"
            subprocess.run(
                [sys.executable, str(BUILDER), "--out", str(out)],
                check=True,
                capture_output=True,
            )
            workflow = plistlib.loads(out.read_bytes())
        self.assertEqual(workflow["WFWorkflowName"], "转发验证码")
        actions = workflow["WFWorkflowActions"]
        self.assertEqual(len(actions), 5)
        self.assertIn("/v1/code", actions[-1]["WFWorkflowActionParameters"]["WFURL"]["Value"]["string"])
        self.assertNotIn("WinToolbox", workflow["WFWorkflowImportQuestions"][0]["Text"])
        params = actions[-1]["WFWorkflowActionParameters"]
        body = params["WFJSONValues"]["Value"]["WFDictionaryFieldValueItems"]
        self.assertEqual(body[0]["WFKey"]["Value"]["string"], "message")
        self.assertEqual(
            body[0]["WFValue"]["Value"]["attachmentsByRange"]["{0, 1}"],
            {"Type": "ExtensionInput"},
        )

    def test_signed_artifact_is_present(self):
        self.assertTrue(SIGNED.exists())
        self.assertEqual(SIGNED.read_bytes()[:4], b"AEA1")


if __name__ == "__main__":
    unittest.main()
