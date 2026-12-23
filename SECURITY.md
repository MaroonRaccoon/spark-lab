# Public Repository Security & Hardening Guide

`MaroonRaccoon/spark-lab` is a **public** repository. It is safe to keep public **as long as we enforce strict separation between declarative config (in Git) and host-local state/secrets (only on the Sparks).**

This guide lists what is already hardened in code and the exact GitHub Settings Mapa (repo owner) and Elle (collaborator) should enable and follow.

---

## 1. Already hardened in this repository

- **Zero secrets or live credentials:** No bearer tokens, SSH keys, Tailscale IPs, LAN IPs, or deploy keys are stored in Git. All host-specific values use placeholders (`<HEAD_TAILSCALE_IP>`, `<HOME_DIR>`, `<SPARK_USER>`, etc.).
- **Zero auto-deploy:** Merging to `main` never touches either Spark. Applying a config or adapter change is always a separate, manual operator action.
- **Generic CI leak scanner (`.github/workflows/ci.yml`):** Fails any PR or push containing CGNAT/Tailscale IPs (`100.64.0.0/10`), RFC1918 `192.168.x.x` addresses, `/home/<user>` paths, private keys, GitHub tokens, or bearer tokens — without listing our real subnets or usernames in the workflow file.
- **Supply-chain-hardened CI:**
  - `permissions: contents: read` (read-only `GITHUB_TOKEN`).
  - `persist-credentials: false` on checkout.
  - All GitHub Actions pinned to **full 40-character commit SHAs** rather than mutable `@v4` / `@v16` tags.
  - Runs only on disposable GitHub-hosted `ubuntu-latest` runners (never attach a self-hosted runner on our tailnet to a public repo!).

---

## 2. GitHub Settings checklist (for Mapa / repo owner)

Open **https://github.com/MaroonRaccoon/spark-lab/settings** and configure these five items:

### A. Protect `main` with a Ruleset
**Settings → Rules → Rulesets → New ruleset → New branch ruleset**
- **Ruleset name:** `protect-main`
- **Enforcement status:** `Active`
- **Target branches:** Include `Default branch` (`main`)
- **Branch rules (check all):**
  - [x] **Restrict deletions**
  - [x] **Block force pushes**
  - [x] **Require a pull request before merging**
    - Required approvals: **1** (so Mapa reviews Elle's PRs and Elle reviews Mapa's PRs)
    - [x] Dismiss stale pull request approvals when new commits are pushed
  - [x] **Require status checks to pass**
    - Add required check: `verify` (from `spark-lab-ci`)

### B. Enable Secret Scanning & Push Protection (free on public repos)
**Settings → Code security**
- [x] Enable **Secret scanning**
- [x] Enable **Push protection** (blocks accidental pushes containing tokens/keys *before* GitHub accepts the push)
- [x] Enable **Dependabot alerts** (optional, notifies on workflow/action advisories)

### C. Restrict Fork Pull Request Workflows
**Settings → Actions → General**
- **Fork pull request workflows from outside collaborators:** select **"Require approval for all outside collaborators"** (prevents random strangers on GitHub from burning CI or probing workflows without approval).
- **Workflow permissions:** select **"Read repository contents and packages permissions"** (least privilege).

### D. Never connect a Self-Hosted Runner
- Do **not** register `spark-ca72`, `spark-1e51`, or any tailnet machine as a GitHub Actions runner on a public repo. Any public PR could execute untrusted code on a self-hosted runner.

### E. Use Fine-Grained PATs for Agents (if needed)
- If giving an AI agent or script GitHub push access, use a **Fine-Grained Personal Access Token** scoped **only** to `MaroonRaccoon/spark-lab` with `Contents: Read and write` and `Pull requests: Read and write` (no admin, no delete, no access to other repos).

---

## 3. Day-to-day operator rules (Mapa & Elle)

| Allowed in `spark-lab` | Never commit to `spark-lab` |
|---|---|
| Nix flakes, `flake.lock`, model definitions | Tailscale IPs (`100.x.x.x`) or RoCE/LAN IPs (`192.168.x.x`) |
| Full `sha256` Docker image IDs & public upstream commits | Bearer tokens, `token_file` contents, SSH keys, `.env` files |
| Unified recipe patches (`patches/*.patch`) | Real `/home/<username>` paths or live `config.json` snapshots |
| Synthetic unit/negative tests (using RFC 5737 `198.51.100.x` IPs) | Model weights, prepared caches, or private logs |

---

## 4. What to do if a secret or private IP is ever accidentally pushed

1. **Rotate the secret immediately** (e.g., regenerate the `spark-switch` bearer token on `spark-ca72` and update LiteLLM/Open WebUI — assume any token pushed to a public repo is compromised within seconds).
2. **Remove it from Git history** (rewrite/filter or recreate the repo) — a normal revert commit leaves the secret visible in old commits.
3. **Update `.github/workflows/ci.yml`** if a new pattern slipped past the scanner.
