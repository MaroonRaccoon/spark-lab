# Phase 1 Baseline Inventory (Sanitized)

**Captured:** 2026-12-22 (read-only SSH inspection of both Sparks; zero changes made to either host)

All private Tailscale addresses, LAN/interconnect IPs, account names, and secret paths are redacted with placeholders so this baseline is safe for the shared `spark-lab` GitHub repository.

## Host summary

| Role | Hostname | Kernel | Arch | Available RAM | Root Disk Free | RoCE Rails | Active Inference Containers |
|---|---|---|---|---:|---:|---|---|
| Head (rank 0) | `spark-ca72` | `7.0.0-1019-nvidia` | `aarch64` | 7.8 GiB / 121 GiB | 1.5 TB / 3.7 TB (59% used) | 2× ACTIVE (`rocep1s0f1/1`, `roceP2p1s0f1/1`) | `dsv41-1214-exl3-tf` (Up 43h) |
| Worker (rank 1) | `spark-1e51` | `7.0.0-1019-nvidia` | `aarch64` | 7.6 GiB / 121 GiB | 2.0 TB / 3.7 TB (45% used) | 2× ACTIVE (`rocep1s0f1/1`, `roceP2p1s0f1/1`) | `dsv41-1214-exl3-tf`, `dsv41-1214-vision` (Up 43h) |

- **Currently serving:** `DeepSeek-V4.1-Flash-1214-DERISKED` (`status: ok`, `vision: ok`, `max_batch_size: 4`, `context_length: 1048576`, `default_output_tokens: 262144`). Note: `/health` reports `"version": "1.4.2"` inside the `f8a3630` build.
- **Switcher service:** `spark-switch.service` active/running on head, `enable-switching` sentinel present. Live `adapter.py` SHA-256 matches `switcher/adapter.py`.
- **Dashboard:** `sparkDash` (`sparkdash-tool-eval:2.32.0-uv0.13.5`) running on head loopback.

## Verified 5-model registry and image ID parity

Every active and rollback inference Docker image was inspected on both `spark-ca72` and `spark-1e51`. **All 5 active model images match byte-for-byte across both nodes:**

| Switcher Alias | Upstream Model ID | Container | Image Tag | Full Image ID (Head == Worker) | Min GiB |
|---|---|---|---|---|---:|
| `GLM-5.3-Flash-EXL3` | `GLM-5.3-Flash-EXL3` | `glm53-spark` | `tensorfold-glm53-spark:1210-matched-video-d9244d16f2dc` | `sha256:b11b7677f91c11922b9224954602374bb37522a864b3e041688c450de6092bd2` | 100 |
| `GLM-5.3-Flash-EXL3-Ablit` | `GLM-5.3-Flash-EXL3-Ablit` | `glm53-spark` | `tensorfold-glm53-spark:5e43b816c610` | `sha256:c3a33556765de6b53d286e1eb3ba6e177f1816e88793c6fcbe1f7e708a0771bb` | 100 |
| `GLM-Steam-320B-A18B-v2-EXL3` | `GLM-Steam-320B-A18B-v2-EXL3` | `glm-steam-spark` | `tensorfold-glm53-spark:8b2dac68b20b` | `sha256:3c213aa8b8788bf1cc7c88ffb2703ddb13b6b5671cab23bf9bff83fd8bb84ef3` | 100 |
| `DeepSeek-V4.1-Flash-1214-EXL3` | `DeepSeek-V4.1-Flash-1214` | `dsv41-1214-exl3-tf` | `tensorfold-dsv41:elle-1214-f8a3630` | `sha256:09121ee5470ef682d094dbf0e3cd1dbd939c5e4578326612d340c2af35af016e` | 110 |
| `DeepSeek-V4.1-Flash-1214-DERISKED-EXL3` | `DeepSeek-V4.1-Flash-1214-DERISKED` | `dsv41-1214-exl3-tf` | `tensorfold-dsv41:elle-1214-f8a3630` | `sha256:09121ee5470ef682d094dbf0e3cd1dbd939c5e4578326612d340c2af35af016e` | 110 |

### Retained DeepSeek 1214 rollback images (Head == Worker)

| Tag | Full Image ID |
|---|---|
| `tensorfold-dsv41:elle-1214-e3571c7` (v1.4.5) | `sha256:69d7df8178a8df051b458f6b6eb79ff2e7b3b9ac49e1e9d4ba8c07ccbc1dac99` |
| `tensorfold-dsv41:elle-1214-7a7a9e3` (v1.4.3) | `sha256:e25f7ca08593e64e36b21b8c655c0a8dcff0c265048e67596c8b1196284ddb85` |
| `tensorfold-dsv41:elle-1214-67f7fe4` | `sha256:8b676eb623166309cabd3528826d1a431ac8d5a5df4069783ee814767b5f7101` |
| `tensorfold-dsv41:elle-1214-f740dc9` | `sha256:0f2f6dbc481ce92886db04e92da655e2b40622cfb587b80d97ab7fa129aa4a26` |

## Recipe repositories and local patch footprint on head

| Directory | Git Commit | Modified Tracked Files | Notes |
|---|---|---|---|
| `<home>/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks` | `f8a363081c04248f061b7432c17afa0036156c00` (`main`) | `scripts/nodes.sh`, `start.sh`, `stop.sh` (+19/-15 lines) | Dual-RoCE guard + worker isolation + untracked logs/backups |
| `<home>/GLM-5.3-Flash-1210-DGX-Spark` | `ccfc2be6681f76d3dcd9bc1e83865cccc8ec5a00` (`main`) | `scripts/nodes.sh`, `scripts/prepare.sh` (+6/-1 lines) | Used by `GLM-Steam-320B-A18B-v2-EXL3` |
| `<home>/GLM-5.3-Flash-DGX-Sparks-1104` | `6c55c20da31a02d6d381a268fa42f8a9ebe0c5d2` (`main`) | `scripts/nodes.sh` (+5 lines) | Used by `GLM-5.3-Flash-EXL3-Ablit` |
| `<home>/GLM-5.3-Flash-1210-TP2-matched` | *(not a git repo)* | N/A | Used by `GLM-5.3-Flash-EXL3`; needs provenance capture before Phase 4 |

## Key Phase 1 findings for Phase 2 (Shadow Generation)

1. **All 5 live model entries and full image IDs are verified** across both hosts, giving us an exact target for Phase 2 shadow config generation.
2. **Confirmed local-vs-live drift:** Local workspace `spark-switch/deepseek-1214*.json` still reference `67f7fe4`, whereas live `spark-ca72` runs `f8a3630`.
3. **Unversioned GLM Flash directory:** `GLM-5.3-Flash-1210-TP2-matched` has no `.git` metadata — Phase 2 should record its exact directory/image pin and flag it as an explicit provenance item before any GLM upgrade.
4. **Clean patch surface:** All local recipe modifications across the three git-tracked repos total only ~30 changed lines across `nodes.sh`, `start.sh`, `stop.sh`, and `prepare.sh` — very easy to capture as clean, testable Nix patches.
