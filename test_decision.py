"""Run with python3 -m unittest test_decision from this directory."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

if __package__:
    from . import decision
else:
    import decision


DIGEST = "7b" * 32
FINDING = {"code": "sample finding", "detail": "Inspect this example."}
REPORT = {"sha256": DIGEST, "status": "SMOKE_REQUIRED", "findings": []}
REVIEW = dict(REPORT, status="REVIEW", findings=[FINDING])
BLOCK = dict(REVIEW, status="BLOCK")
PASSED = dict.fromkeys(("embed", "first_input", "restart", "phone", "audio_after_gesture"), "pass")
EVIDENCE = {"sha256": DIGEST, "checks": PASSED}


class DecisionTests(unittest.TestCase):
    def check(self, expected, report, evidence):
        result = decision.decide(report, evidence)
        self.assertEqual(set(result), {"decision", "reason"})
        self.assertEqual(result["decision"], expected)
        self.assertIsInstance(result["reason"], str)
        self.assertTrue(result["reason"].strip())
        return result["reason"]

    def test_ready_requires_only_the_five_checks(self):
        for extra in ({}, {"offline": False}, {"offline": True}):
            reason = self.check("READY_FOR_REVIEW", REPORT, {**EVIDENCE, **extra})
            self.assertIn("human", reason.lower())

    def test_each_check_can_prevent_readiness(self):
        for name in PASSED:
            for value, expected in ((None, "RETEST"), ("unknown", "RETEST"), ("fail", "FIX_RUNTIME")):
                with self.subTest(name=name, value=value):
                    checks = PASSED.copy()
                    if value is None:
                        del checks[name]
                    else:
                        checks[name] = value
                    self.assertIn(name, self.check(expected, REPORT, dict(EVIDENCE, checks=checks)))

    def test_precedence(self):
        failed = dict(EVIDENCE, checks={"embed": "fail", "restart": "fail"})
        stale = dict(failed, sha256="c" * 64)
        self.check("INVALID", BLOCK, dict(stale, checks={"embed": True}))
        self.check("FIX_PACKAGE", BLOCK, stale)
        self.check("RETEST", REVIEW, stale)
        reason = self.check("FIX_RUNTIME", REVIEW, failed)
        for name in failed["checks"]:
            self.assertIn(name, reason)
        self.check("INSPECT", REVIEW, dict(EVIDENCE, checks={}))
        self.check("INSPECT", REVIEW, EVIDENCE)
        self.check("RETEST", REPORT, dict(EVIDENCE, checks={}))

    def test_invalid_digests(self):
        for digest in (None, 123, [], DIGEST.upper(), DIGEST + "\n", "g" * 64, "a" * 63, "a" * 65):
            with self.subTest(digest=digest):
                self.check("INVALID", dict(REPORT, sha256=digest), EVIDENCE)
                self.check("INVALID", BLOCK, dict(EVIDENCE, sha256=digest))

    def test_invalid_reports(self):
        for report in (
            None, [], {}, "BLOCK", dict(REPORT, status="PASS"), dict(REPORT, status=[]),
            dict(REPORT, status="BLOCK"), dict(REPORT, status="REVIEW"),
            dict(REPORT, findings=[FINDING]), dict(REPORT, findings={}),
            {"status": "SMOKE_REQUIRED", "sha256": DIGEST},
        ):
            with self.subTest(report=report):
                self.check("INVALID", report, EVIDENCE)
        for bad in (None, {}, [], "error", dict(FINDING, code=" "), dict(FINDING, code=2),
                    dict(FINDING, detail=None), dict(FINDING, detail="")):
            with self.subTest(finding=bad):
                self.check("INVALID", dict(BLOCK, findings=[FINDING, bad]), EVIDENCE)

    def test_invalid_evidence(self):
        for evidence in (
            None, {}, [], {"sha256": DIGEST}, dict(EVIDENCE, checks=None),
            dict(EVIDENCE, checks=[]), dict(EVIDENCE, offline=0), dict(EVIDENCE, offline="false"),
            dict(EVIDENCE, checks={**PASSED, "unknown_check": "pass"}),
        ):
            with self.subTest(evidence=evidence):
                self.check("INVALID", REPORT, evidence)
        for value in ("PASS", "no", 1, [], {}, None, True):
            with self.subTest(value=value):
                self.check("INVALID", REPORT, dict(EVIDENCE, checks={"phone": value}))

    def test_cli_json_and_exit_code(self):
        good = json.dumps(EVIDENCE)
        for raw, expected in (
            (good, "READY_FOR_REVIEW"), ("{", "INVALID"),
            ('{"checks": {}, ' + good[1:], "INVALID"),
            ('{"extra": NaN, ' + good[1:], "INVALID"),
        ):
            with self.subTest(raw=raw):
                output = io.StringIO()
                streams = [io.StringIO(json.dumps(REPORT)), io.StringIO(raw)]
                with patch("builtins.open", side_effect=streams), redirect_stdout(output):
                    self.assertEqual(decision.main(["report", "evidence"]), 0)
                self.assertEqual(json.loads(output.getvalue())["decision"], expected)

    def test_cli_file_and_argument_errors(self):
        output = io.StringIO()
        with patch("builtins.open", side_effect=OSError), redirect_stdout(output):
            self.assertEqual(decision.main(["missing", "missing"]), 0)
        self.assertEqual(json.loads(output.getvalue())["decision"], "INVALID")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            decision.main(["report"])
        self.assertEqual(error.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
