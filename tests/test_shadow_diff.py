import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "render") not in sys.path:
    sys.path.insert(0, str(ROOT / "render"))

from shadow_diff import (  # noqa: E402
    diff_configs,
    normalize_live_config,
    parse_docker_images_tsv,
    verify_image_parity,
)


class ShadowDiffTest(unittest.TestCase):
    def setUp(self):
        self.template = json.loads((ROOT / "inventory" / "host-template.json").read_text(encoding="utf-8"))
        self.models = json.loads((ROOT / "tests" / "expected-models.json").read_text(encoding="utf-8"))
        self.manifest = json.loads((ROOT / "tests" / "expected-images.json").read_text(encoding="utf-8"))
        self.candidate = {**self.template, "models": copy.deepcopy(self.models)}

        # Synthetic live config using RFC 5737 TEST-NET addresses and synthetic home dir
        self.live = copy.deepcopy(self.candidate)
        self.live["bind"] = "198.51.100.2"
        self.live["worker"] = "operator@198.51.100.11"
        self.live["token_file"] = "/srv/test-home/.config/spark-switch/secret-token"
        self.live["switch_enabled_file"] = "/srv/test-home/.config/spark-switch/enable-switching"
        self.live["launcher_log"] = "/srv/test-home/.local/state/spark-switch/launchers.log"
        self.live["roce_rails"][0]["head"] = "198.51.100.10"
        self.live["roce_rails"][0]["worker"] = "198.51.100.11"
        self.live["roce_rails"][1]["head"] = "198.51.101.10"
        self.live["roce_rails"][1]["worker"] = "198.51.101.11"
        for m in self.live["models"].values():
            m.pop("image_id", None)
            m["directory"] = m["directory"].replace("<HOME_DIR>", "/srv/test-home")
            if "ready_file" in m:
                m["ready_file"] = m["ready_file"].replace("<HOME_DIR>", "/srv/test-home")
            m["start_env"] = {
                k: v.replace("<HOME_DIR>", "/srv/test-home") for k, v in m["start_env"].items()
            }

        self.good_images = {
            spec["image"]: spec["image_id"] for spec in self.manifest["models"].values()
        }

    def test_matching_live_config_has_zero_diffs(self):
        norm = normalize_live_config(self.live, "/srv/test-home")
        self.assertEqual(diff_configs(self.candidate, norm), [])

    def test_catches_drifted_image_tag(self):
        self.live["models"]["DeepSeek-V4.1-Flash-1214-EXL3"]["image"] = "tensorfold-dsv41:elle-1214-67f7fe4"
        norm = normalize_live_config(self.live, "/srv/test-home")
        diffs = diff_configs(self.candidate, norm)
        self.assertTrue(any("DeepSeek-V4.1-Flash-1214-EXL3.image" in d for d in diffs))

    def test_catches_missing_roce_rail(self):
        self.live["roce_rails"].pop()
        norm = normalize_live_config(self.live, "/srv/test-home")
        diffs = diff_configs(self.candidate, norm)
        self.assertTrue(any("roce_rails" in d for d in diffs))

    def test_catches_extra_retired_model(self):
        self.live["models"]["DeepSeek-V4.1-Flash-1017-EXL3"] = copy.deepcopy(
            self.live["models"]["DeepSeek-V4.1-Flash-1214-EXL3"]
        )
        norm = normalize_live_config(self.live, "/srv/test-home")
        diffs = diff_configs(self.candidate, norm)
        self.assertTrue(any("1017" in d for d in diffs))

    def test_image_parity_passes_when_both_hosts_match_approved_ids(self):
        self.assertEqual(verify_image_parity(self.manifest, self.good_images, self.good_images), [])

    def test_image_parity_rejects_head_worker_mismatch(self):
        target_tag = self.manifest["models"]["DeepSeek-V4.1-Flash-1214-EXL3"]["image"]
        bad_worker = dict(self.good_images)
        bad_worker[target_tag] = "sha256:" + "0" * 64
        errors = verify_image_parity(self.manifest, self.good_images, bad_worker)
        self.assertTrue(any("mismatch" in e for e in errors))

    def test_image_parity_rejects_two_identical_unapproved_images(self):
        target_tag = self.manifest["models"]["DeepSeek-V4.1-Flash-1214-EXL3"]["image"]
        wrong_id = "sha256:" + "f" * 64
        bad_both = dict(self.good_images)
        bad_both[target_tag] = wrong_id
        errors = verify_image_parity(self.manifest, bad_both, bad_both)
        self.assertTrue(any("head image ID" in e for e in errors))
        self.assertTrue(any("worker image ID" in e for e in errors))

    def test_parse_docker_images_tsv(self):
        tsv = "tensorfold-dsv41:elle-1214-f8a3630\tsha256:" + "a" * 64 + "\n"
        parsed = parse_docker_images_tsv(tsv)
        self.assertEqual(parsed["tensorfold-dsv41:elle-1214-f8a3630"], "sha256:" + "a" * 64)


if __name__ == "__main__":
    unittest.main()
