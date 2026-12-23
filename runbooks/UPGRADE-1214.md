# Upgrading DeepSeek 1214 & Updating `spark-lab`

Use this repeatable checklist whenever a new upstream DeepSeek 1214 release (e.g. `v1.7`) is ready.

## 1. Upgrade on `spark-ca72` (head) and sync to `spark-1e51` (worker)

1. Confirm TensorFold `:8888` is idle (`connections: 0, waiting: 0`) and save a backup of the current recipe working tree and `config.json`.
2. In `~/DeepSeek-V4.1-Flash-1214-2x-DGX-Sparks`:
   - `git fetch --all --tags`
   - Fast-forward / checkout the new target commit (e.g., `v1.7`), preserving our local dual-RoCE guard in `scripts/nodes.sh` and `dsv41-1214` worker isolation in `start.sh` / `stop.sh` (see `patches/deepseek-1214-f8a3630-local.patch`).
3. Build the new Docker image (`tensorfold-dsv41:elle-1214-<shortrev>`) and sync it to `spark-1e51`.
4. Capture the new full `sha256` Docker image ID on **both** Sparks and confirm they match byte-for-byte:
   ```bash
   docker image inspect --format '{{.Id}}' tensorfold-dsv41:elle-1214-<shortrev>
   ```
5. Update both `DeepSeek-V4.1-Flash-1214-EXL3` and `DeepSeek-V4.1-Flash-1214-DERISKED-EXL3` entries in `~/.config/spark-switch/config.json` (both `image` and `image_id`), keep the previous `f8a3630` image retained on both nodes for rollback, restart `spark-switch.service`, and verify inference + vision + `Fleet.preflight()`.

## 2. Update `spark-lab` Nix config & verify

1. Move `f8a3630` into `rollbackImages` in `models/deepseek-1214.nix`, and update `activeRelease` (`rev`, `shortRev`, `image`, `imageId`) to the new `v1.7` values.
2. Refresh `patches/deepseek-1214-<shortrev>-local.patch` and its SHA-256 in `patches/manifest.json`.
3. Update `tests/expected-models.json` and `tests/expected-images.json`.
4. Run `nix flake check` (all snapshot + Python + patch tests pass).
5. Run `render/shadow_diff.py --strict-image-id` against live `spark-ca72` and `spark-1e51` — confirm `PASS: zero config differences and full head/worker Docker image-ID parity verified.`
6. Open a PR to `main` for the other operator to approve.
