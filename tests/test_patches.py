import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATCH_DIR = ROOT / "patches"


class PatchManifestTest(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((PATCH_DIR / "manifest.json").read_text(encoding="utf-8"))

    def test_all_patches_exist_and_match_sha256(self):
        patches = self.manifest["patches"]
        self.assertEqual(set(patches.keys()), {"deepseek-1214", "glm-1210-steam", "glm-1104-ablit"})
        for name, entry in patches.items():
            patch_path = PATCH_DIR / entry["file"]
            self.assertTrue(patch_path.is_file(), f"Missing patch file for {name}: {patch_path}")
            raw = patch_path.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            self.assertEqual(digest, entry["sha256"], f"SHA-256 mismatch for {name}")
            text = raw.decode("utf-8")
            self.assertIn("diff --git ", text, f"{name} is not a unified git diff")
            self.assertIn("Both probed RoCE rails are required", text, f"{name} missing dual-RoCE guard")


if __name__ == "__main__":
    unittest.main()
