# spark-lab

Declarative Nix configuration, Docker image-ID pinning, and shadow-mode verification for Mapa's two NVIDIA DGX Sparks (`spark-ca72` head / rank 0 and `spark-1e51` worker / rank 1).

**Design rule:** Keep NVIDIA DGX OS, TensorFold, Docker, dual-RoCE networking, and `spark-switch`. This repo never touches either Spark automatically — it builds reproducible candidate configs and verifies them against live host state before any manual release.

## What's in this repository

- [flake.nix](flake.nix) + [flake.lock](flake.lock) — Pinned `nixpkgs` (`nixos-26.11`), builds candidate `spark-switch` JSON and `approved-images.json`, and runs snapshot + Python unit tests on `x86_64-linux` and `aarch64-linux`.
- [models/deepseek-1214.nix](models/deepseek-1214.nix) & [models/glm.nix](models/glm.nix) — All 5 active serving models (`DeepSeek-V4.1-Flash-1214-EXL3`, `DeepSeek-V4.1-Flash-1214-DERISKED-EXL3`, `GLM-5.3-Flash-EXL3`, `GLM-5.3-Flash-EXL3-Ablit`, `GLM-Steam-320B-A18B-v2-EXL3`) with pinned full `sha256` Docker image IDs and DeepSeek rollback history.
- [render/spark-switch.nix](render/spark-switch.nix) & [render/shadow_diff.py](render/shadow_diff.py) — Renders candidate configs with placeholders and diffs them against live head config + head/worker Docker image inventories.
- [switcher/adapter.py](switcher/adapter.py) — Production `spark-switch` adapter enforcing full head/worker Docker image-ID parity and approved-ID verification in `Fleet.preflight()`.
- [patches/](patches/manifest.json) — SHA-256-pinned local recipe patches (dual-RoCE two-rail guards + DeepSeek `dsv41-1214` worker isolation + GLM Steam MTP fix).
- [SECURITY.md](SECURITY.md) — Public-repo hardening guide and GitHub Settings checklist for Mapa and Elle.
- [runbooks/ROLLBACK.md](runbooks/ROLLBACK.md) & [runbooks/UPGRADE-1214.md](runbooks/UPGRADE-1214.md) — Rollback and DeepSeek 1214 upgrade checklists.
- [INVENTORY.md](INVENTORY.md) — Sanitized Phase 1 baseline captured 2026-12-22.
- [VERIFY.md](VERIFY.md) — Full verification and recovery runbook.

## Running checks locally

```bash
# Nix build + snapshot + Python unit tests (Linux or nixos/nix container)
nix flake check --no-write-lock-file --print-build-logs
nix build --no-write-lock-file .#spark-switch-config
nix build --no-write-lock-file .#approved-images

# Python tests directly (Windows, macOS, or Linux)
python3 -m unittest discover -s switcher -p 'test_*.py' -v
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

## Running a read-only shadow diff against the Sparks

```bash
python3 render/shadow_diff.py \
  --candidate result-config \
  --live /tmp/live-config.json \
  --home-dir /home/<user> \
  --approved-images result-images \
  --head-images /tmp/head-images.tsv \
  --worker-images /tmp/worker-images.tsv
```

Never commit live snapshots, private Tailscale/LAN IPs, tokens, or account paths into this repository.
