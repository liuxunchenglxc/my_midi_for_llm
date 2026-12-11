from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

import mido

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build.py"
SPEC = importlib.util.spec_from_file_location("music_build", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
build = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build)


class KeySignatureTests(unittest.TestCase):
    def test_mido_major_key_signature(self):
        message = mido.MetaMessage("key_signature", key="D")
        self.assertEqual(build.describe_key_signature(message), {"key": "D", "mode": "major"})

    def test_mido_minor_key_signature(self):
        message = mido.MetaMessage("key_signature", key="Dm")
        self.assertEqual(build.describe_key_signature(message), {"key": "Dm", "mode": "minor"})


if __name__ == "__main__":
    unittest.main()
