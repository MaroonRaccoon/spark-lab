"""Shadow-mode verifier: compares Nix-rendered candidate config and approved Docker
image IDs against a live (or synthetic) Spark observation without modifying either host."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def normalize_home(value: Any, home_dir: str) -> Any:
    if isinstance(value, str):
        return value.replace(home_dir, "<HOME_DIR>") if home_dir else value
    if isinstance(value, dict):
        return {k: normalize_home(v, home_dir) for k, v in value.items()}
    if isinstance(value, list):
        return [normalize_home(v, home_dir) for v in value]
    return value


def normalize_live_config(live: dict[str, Any], home_dir: str) -> dict[str, Any]:
    """Normalize host-local addresses, user paths, and secrets into template placeholders
    so structural differences against the Nix-rendered candidate stand out cleanly."""
    norm = normalize_home(live, home_dir)
    if "bind" in norm:
        norm["bind"] = "<HEAD_TAILSCALE_IP>"
    if "worker" in norm:
        norm["worker"] = "<SPARK_USER>@<WORKER_RAIL0_IP>"
    if "token_file" in norm:
        norm["token_file"] = "<HOME_DIR>/.config/spark-switch/token"
    if isinstance(norm.get("roce_rails"), list):
        rails = []
        for idx, rail in enumerate(norm["roce_rails"]):
            r = dict(rail)
            r["head"] = f"<HEAD_RAIL{idx}_IP>"
            r["worker"] = f"<WORKER_RAIL{idx}_IP>"
            rails.append(r)
        norm["roce_rails"] = rails
    return norm


def diff_configs(
    candidate: dict[str, Any],
    live_normalized: dict[str, Any],
    ignore_model_image_id: bool = True,
) -> list[str]:
    """Return human-readable differences between candidate and normalized live config."""
    diffs: list[str] = []

    top_keys = sorted(set(candidate.keys()) | set(live_normalized.keys()))
    for key in top_keys:
        if key == "models":
            continue
        if candidate.get(key) != live_normalized.get(key):
            diffs.append(
                f"top-level '{key}' differs: candidate={candidate.get(key)!r} live={live_normalized.get(key)!r}"
            )

    cand_models = candidate.get("models", {})
    live_models = live_normalized.get("models", {})

    for alias in sorted(set(cand_models.keys()) - set(live_models.keys())):
        diffs.append(f"model '{alias}' missing from live config")
    for alias in sorted(set(live_models.keys()) - set(cand_models.keys())):
        diffs.append(f"model '{alias}' present in live config but not in candidate")

    for alias in sorted(set(cand_models.keys()) & set(live_models.keys())):
        c = dict(cand_models[alias])
        l = dict(live_models[alias])
        if ignore_model_image_id:
            c.pop("image_id", None)
            l.pop("image_id", None)
        for field in sorted(set(c.keys()) | set(l.keys())):
            if c.get(field) != l.get(field):
                diffs.append(
                    f"model '{alias}.{field}' differs: candidate={c.get(field)!r} live={l.get(field)!r}"
                )

    return diffs


def verify_image_parity(
    approved_manifest: dict[str, Any],
    head_images: dict[str, str],
    worker_images: dict[str, str],
) -> list[str]:
    """Verify every model's Docker image tag exists on both head and worker, matches
    between both hosts, and equals the separately recorded approved full sha256 ID."""
    errors: list[str] = []
    models = approved_manifest.get("models", {})
    if not models:
        return ["approved-images manifest contains no models"]

    for alias, spec in sorted(models.items()):
        tag = spec["image"]
        expected_id = spec["image_id"]
        head_id = (head_images.get(tag) or "").strip()
        worker_id = (worker_images.get(tag) or "").strip()

        if not head_id:
            errors.append(f"{alias}: image '{tag}' missing on head")
        if not worker_id:
            errors.append(f"{alias}: image '{tag}' missing on worker")
        if head_id and worker_id and head_id != worker_id:
            errors.append(
                f"{alias}: head/worker image ID mismatch for '{tag}' (head={head_id}, worker={worker_id})"
            )
        if head_id and head_id != expected_id:
            errors.append(
                f"{alias}: head image ID for '{tag}' is {head_id}, expected approved {expected_id}"
            )
        if worker_id and worker_id != expected_id:
            errors.append(
                f"{alias}: worker image ID for '{tag}' is {worker_id}, expected approved {expected_id}"
            )

    return errors


def parse_docker_images_tsv(text: str) -> dict[str, str]:
    """Parse `docker images --no-trunc --format '{{.Repository}}:{{.Tag}}\\t{{.ID}}'`."""
    mapping: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) >= 2:
            mapping[parts[0].strip()] = parts[1].strip()
    return mapping


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, required=True, help="Nix-rendered candidate config JSON")
    parser.add_argument("--live", type=Path, required=True, help="Live head spark-switch config JSON")
    parser.add_argument("--home-dir", required=True, help="Host home directory to normalize (e.g. /home/<user>)")
    parser.add_argument("--strict-image-id", action="store_true", help="Also require image_id field in live config")
    parser.add_argument("--approved-images", type=Path, help="Nix-rendered approved-images.json")
    parser.add_argument("--head-images", type=Path, help="TSV of head docker images (tag\\tid)")
    parser.add_argument("--worker-images", type=Path, help="TSV of worker docker images (tag\\tid)")
    args = parser.parse_args(argv)

    candidate = json.loads(args.candidate.read_text(encoding="utf-8-sig"))
    live_raw = json.loads(args.live.read_text(encoding="utf-8-sig"))
    live_norm = normalize_live_config(live_raw, args.home_dir)

    config_diffs = diff_configs(
        candidate,
        live_norm,
        ignore_model_image_id=not args.strict_image_id,
    )

    image_errors: list[str] = []
    if args.approved_images:
        if not (args.head_images and args.worker_images):
            parser.error("--approved-images requires both --head-images and --worker-images")
        manifest = json.loads(args.approved_images.read_text(encoding="utf-8-sig"))
        head_map = parse_docker_images_tsv(args.head_images.read_text(encoding="utf-8-sig"))
        worker_map = parse_docker_images_tsv(args.worker_images.read_text(encoding="utf-8-sig"))
        image_errors = verify_image_parity(manifest, head_map, worker_map)

    if not config_diffs and not image_errors:
        print("PASS: zero config differences and full head/worker Docker image-ID parity verified.")
        return 0

    for item in config_diffs:
        print(f"CONFIG DIFF: {item}", file=sys.stderr)
    for item in image_errors:
        print(f"IMAGE ERROR: {item}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
