"""Engine settings in project.json: Seedance 2.5 (default) or MAGI-2, and the clip limit each one implies."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import config as CFG  # noqa: E402


def _cfg(video):
    return {"audit": dict(CFG.DEFAULTS["audit"]), "video": video, "user_language": "en"}


class Engine(unittest.TestCase):
    def test_default_is_seedance_30s(self):
        with mock.patch.object(CFG, "load", return_value=_cfg({"engine": "seedance-2.5"})):
            self.assertEqual(CFG.engine(), "seedance")
            self.assertEqual(CFG.engine_name(), "Seedance 2.5")
            self.assertEqual(CFG.video("max_clip_seconds"), 30)

    def test_magi_defaults_to_10s(self):
        with mock.patch.object(CFG, "load", return_value=_cfg({"engine": "MAGI-2"})):
            self.assertEqual(CFG.engine(), "magi")
            self.assertEqual(CFG.engine_name(), "MAGI-2")
            self.assertEqual(CFG.video("max_clip_seconds"), 10)

    def test_explicit_limit_wins(self):
        with mock.patch.object(CFG, "load", return_value=_cfg({"engine": "magi-2", "max_clip_seconds": 15})):
            self.assertEqual(CFG.video("max_clip_seconds"), 15)

    def test_missing_engine(self):
        with mock.patch.object(CFG, "load", return_value=_cfg({})):
            self.assertEqual(CFG.video("engine"), "seedance-2.5")
            self.assertEqual(CFG.video("max_clip_seconds"), 30)


if __name__ == "__main__":
    unittest.main()
