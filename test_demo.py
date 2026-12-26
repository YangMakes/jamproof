import unittest
if __package__:
    from .demo import demo
else:
    from demo import demo


class OverwriteTest(unittest.TestCase):
    def test_same_path_new_asset_needs_new_evidence(self):
        result = demo()
        self.assertEqual(result["build_A"]["status"], "SMOKE_REQUIRED")
        self.assertEqual(result["build_B"]["status"], "SMOKE_REQUIRED")
        self.assertNotEqual(result["build_A"]["sha256"], result["build_B"]["sha256"])
        self.assertEqual(result["A_checks_on_A"]["decision"], "READY_FOR_REVIEW")
        self.assertEqual(result["A_checks_on_B"]["decision"], "RETEST")
