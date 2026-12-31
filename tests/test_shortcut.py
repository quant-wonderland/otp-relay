import plistlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILDER = ROOT / "ios" / "build_shortcut.py"
SIGNED = ROOT / "otp_relay" / "ForwardOTP.shortcut"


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
        self.assertNotIn("WinToolbox", workflow["WFWorkflowImportQuestions"][0]["Text"])
        config, split, host, token, params = [
            action["WFWorkflowActionParameters"] for action in actions
        ]
        self.assertEqual(split["WFTextCustomSeparator"], "|")
        self.assertEqual(
            split["text"]["Value"]["attachmentsByRange"]["{0, 1}"]["OutputUUID"],
            config["UUID"],
        )
        for item, position in ((host, "First Item"), (token, "Last Item")):
            self.assertEqual(item["WFInput"]["Value"]["OutputUUID"], split["UUID"])
            self.assertEqual(item["WFItemSpecifier"], position)
        self.assertEqual(params["WFHTTPMethod"], "POST")
        self.assertEqual(params["WFHTTPBodyType"], "JSON")
        url = params["WFURL"]["Value"]
        self.assertEqual(url["string"], "https://\ufffc/v1/code")
        self.assertEqual(
            url["attachmentsByRange"]["{8, 1}"]["OutputUUID"], host["UUID"]
        )
        header = params["WFHTTPHeaders"]["Value"]["WFDictionaryFieldValueItems"][0]
        self.assertEqual(header["WFKey"]["Value"]["string"], "Authorization")
        auth = header["WFValue"]["Value"]
        self.assertEqual(auth["string"], "Bearer \ufffc")
        self.assertEqual(
            auth["attachmentsByRange"]["{7, 1}"]["OutputUUID"], token["UUID"]
        )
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
