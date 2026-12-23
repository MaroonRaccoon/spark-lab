# Rollback Runbook

## 1. Roll back `spark-switch` adapter or config on head (`spark-ca72`)

Zero inference downtime — restarting `spark-switch.service` does not stop TensorFold on port `8888`.

```bash
# Find the timestamped backup created before the change
ls -la ~/.local/lib/spark-switch/adapter.py.bak-* ~/.config/spark-switch/config.json.bak-*

# Restore both files and restart the user service
cp ~/.local/lib/spark-switch/adapter.py.bak-<TIMESTAMP> ~/.local/lib/spark-switch/adapter.py
cp ~/.config/spark-switch/config.json.bak-<TIMESTAMP> ~/.config/spark-switch/config.json
systemctl --user restart spark-switch.service
systemctl --user status spark-switch.service --no-pager
```

## 2. Roll back a DeepSeek 1214 engine release

Retained rollback images exist on **both** `spark-ca72` and `spark-1e51` (see `models/deepseek-1214.nix` for full `sha256` IDs):
- `tensorfold-dsv41:elle-1214-e3571c7` (v1.4.5)
- `tensorfold-dsv41:elle-1214-7a7a9e3` (v1.4.3)
- `tensorfold-dsv41:elle-1214-67f7fe4`
- `tensorfold-dsv41:elle-1214-f740dc9`

Update `models/deepseek-1214.nix` to the desired rollback release, run `nix flake check`, update `config.json` on head, and switch via `spark-switch` (or run `./stop.sh && ./start.sh` from the matching recipe backup directory).
