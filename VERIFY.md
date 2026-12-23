# How to verify Nix and protect inference

Use this checklist twice. The operator records the results. The second person verifies the same revision from a separate checkout and witnesses the before/after checks. Treat an unknown result as a reason to pause that step. [Change record](CHANGE.md)

**Only the CPU example is implemented in this package.** The inventory, comparison and release procedures below describe future work. No credential or direct connection to a Spark is required for the lab.

## 1 · Reproduce the example off the Sparks

Read the [script](probe/check.sh) and [flake](probe/flake.nix) first. Run from this folder in a disposable Linux environment with Bash, GNU core utilities and Nix. A first run needs access to Nixpkgs and the official binary cache. It writes to the Nix store and cache. It does not install a profile, contact model APIs, launch containers or change services.

```bash
bash probe/check.sh lab
```

On Elle’s Windows computer, this PowerShell alternative uses Docker Desktop with Linux containers. Run it from the extracted folder. It mounts just the probe directory read-only. No home directory, SSH agent, GPU, Docker socket or published port is needed.

```powershell
$probe = (Resolve-Path -LiteralPath './probe').Path
$image = 'nixos/nix@sha256:b49cb33f3a7e5cf3933ad8774529de0e3807ec5cf54987aa7ccdfb49f2fc55ed'
docker run --rm --platform linux/amd64 --cpus 1 --memory 1400m --pids-limit 768 --mount "type=bind,src=$probe,dst=/probe,readonly" -w /probe $image bash -c 'bash check.sh lab && bash check.sh lab-arm'
```

The second command in the container requires working ARM64 emulation. On a native ARM64 Linux system use `lab` directly. An x86-only success leaves ARM execution open. The lab enables flake features per command. It does not qualify systemd, the host sandbox, a GPU or a network link.

**Pass when** exit status is zero, the expected modes print `PASS`, both hashes match the [tested values](REHEARSAL.md) and the checkout stays unchanged. The script evaluates both targets in lab mode, builds the selected checks, forces a rebuild of the tiny JSON output and verifies its store integrity. Nix can reuse successful checks on later runs. The forced rebuild still exercises the builder.

**Prove that failure is visible.** In a disposable copy only, change `requiredRails = 2` to `1` in the flake. Expect a nonzero exit and a fixture mismatch. Discard the copy. A lock change or an unexpected file in the probe directory also stops the check. The fixture and embedded hashes are regression checks. A reviewer must verify changes to those values independently.

[Flake checks](https://nix.dev/manual/nix/stable/command-ref/new-cli/nix3-flake-check.html) · [Build and rebuild](https://nix.dev/manual/nix/stable/command-ref/new-cli/nix3-build.html) · [Store verification](https://nix.dev/manual/nix/2.35/command-ref/new-cli/nix3-store-verify.html)

## 2 · Establish the baseline before a host change

1. Confirm current access to **each** host, a separate recovery route, a quiet window with Mapa, who is operating and how long recovery may take. Check for vLLM, ComfyUI, Spark Hub and other users. The two Sparks are one serving pair. The worker cannot absorb a head failure on its own.
2. Record OS, architecture, kernel, driver, free disk and inodes, `MemAvailable`, active GPU processes, container start times, restart counts, OOM flags and systemd state. Look for an existing Nix install, daemon, users, store, profile edits or installer receipt. Reconcile any existing installation before choosing an installer.
3. Capture the effective switcher code and configuration locally under restricted permissions. Retain the previous scripts, exact patch set, image IDs and usable image copies, model manifests, ready markers, variant-specific directories, compatible caches and switch-enable state. Verify both operators can reach the recovery copy without the inference service.
4. Record the direct engine model ID and health, authenticated switcher aliases, active alias and operation, both rank identities, vision if enabled, and both RoCE paths. Check traffic and error counters during an agreed small request. If the engine was deliberately idle, record idle and skip inference. Never start a model just to make this checklist green.

A December build under memory pressure interrupted service. A cached 1214 load previously took about 5½ minutes. Allow for both a failed attempt and a full return to the prior version, plus checks. Set an explicit abort time before work starts. Keep heavyweight builds and model preparation off a busy pair. A job limit is no guarantee of safe memory usage.

## 3 · Optional installation pilot

**Skip this stage if the off-host workflow is sufficient.** Otherwise rehearse the following on a disposable Ubuntu ARM64 systemd VM first, including removal. Recheck current [Nix platform instructions](https://nix.dev/install-nix.html) and the [NixOS project installer](https://github.com/NixOS/nix-installer) at execution time.

- Choose a reviewed installer release for Linux ARM64. Verify its provenance, record its version and hash and use the same binary on both hosts. Review `nix-installer plan` and the release’s `--explain` output before approving any privileged change. Use multi-user systemd mode, explicitly enable `nix-command` and `flakes` and retain the installation receipt privately. Include build users, socket, daemon, store and shell initialization in the planned diff.
- Preserve sandboxing, signature checks and the approved cache keys. Keep normal operators out of `trusted-users`. Review the daemon’s effective config and startup overrides separately from client output. Leave the GPU stack, network, SSH, Docker, reboot policy and existing service PATHs alone. No remote builders or third-party caches for this pilot.
- Pilot the **worker first** because the head owns the control services. This still affects a live rank. Use an agreed maintenance window with recovery access. Stop if resource use or the service deviates from baseline. Repeat on the head only after the worker and end-to-end checks pass.
- From a fresh non-root login on each enrolled host, use a clean copy of the same reviewed revision. Check available resources before fetching dependencies. Run the command below once per intended operator account.

```bash
bash probe/check.sh spark
```

Expect `PASS spark / aarch64-linux / Nix example only`, the approved Nix client and daemon versions, an untrusted daemon client and matching hashes. The probe requires Python 3, a working Nix login, the standard local daemon and an active `nix-daemon.socket`. It does not inject missing feature flags in Spark mode. Investigate any unexpected trust, disabled sandbox, alternate store, version mismatch or warning. Never weaken a check to obtain a pass.

After each install, repeat the baseline comparison. Rank start times and restart counts must stay unchanged during a tooling-only installation. Require the same listeners, service identities, drivers, networking and loaded model or idle state. Check a fresh shell and a second login. Use the next planned reboot to verify persistence. Keep reboot recovery open until witnessed.

[Multi-user Nix](https://nix.dev/manual/nix/stable/installation/multi-user.html) · [Trust and settings](https://nix.dev/manual/nix/stable/command-ref/conf-file.html) · [Daemon check](https://nix.dev/manual/nix/2.35/command-ref/new-cli/nix3-store-info) · [Secrets in the Nix store](https://nix.dev/manual/nix/2.33/store/secrets.html)

## 4 · Verify a future release separately

A passing Nix check establishes that a small build works. It says nothing about which image or model a Spark is running.

| Verify | Independent pass condition |
|---|---|
| Rendered configuration | Compare normalized generated output with a fresh, redacted export of the installed configuration. Check exact aliases, upstream IDs, unique mappings, per-variant cache paths, minimum memory, vision placement, launch flags and the two-rail patch. Reject unexplained differences. |
| Image identity | Inspect full `.Id` for the candidate image on **both** hosts. Each must equal the approved local image ID. For running containers compare `.Image` to the intended ID as well. Track registry manifest digests separately. |
| Network and memory | Both RoCE paths pass the existing full-MTU tests in both directions. Under a short controlled request both paths carry traffic with no new error or discard counts. Check available memory per rank against the recipe at the correct point in the transition. |
| Serving | Both expected ranks are present, health is OK and warming is over. Confirm vision readiness when configured. Match the direct 8888 engine ID to the switcher’s authenticated 8890 loaded alias. Verify an unauthorized 8890 request fails. Use only the verified current alias for a short streaming test. |
| Recovery | In simulation first, reject a stale image on one host, matching wrong images on both, a missing rail, insufficient memory, a missing cache and a failed start. Confirm the previous model stays up or is restored as appropriate. |

For an intentional release, coordinate every caller including direct 8888 traffic. Hold new requests, wait for the switcher and engine to drain, then let one operator use the existing controller. Never launch two independent node deploys. The first tooling pilot requires no model swap. A live swap and return need a separate window. Check client discovery after the release and record any restart or memory regression.

## 5 · Stop and recover

- **Before activation**, discard the candidate if any required check fails. Keep the known-good service running. A missing check remains unverified.
- **If a tools-only install fails**, halt the rollout. Keep the previous launch paths active. Restore changed shell or service settings from the baseline. If removal is necessary, review the matching installer’s receipt and dependency impact first. Do not delete a shared store by hand.
- **If a serving change fails**, keep traffic paused. Let the switcher finish any recovery already underway. Confirm which ranks survived before further action. Restore the previous reviewed config, patches, retained images and compatible caches together. Recheck capacity on both nodes and restore the original model or idle state. Reopen traffic only after both operators confirm the direct and switched paths. If restoration fails, keep the outage visible and use the independent recovery route.
- **Before closing**, compare against the original baseline and record the actual recovery time. A Git revert alone cannot recover Docker images, weights or running state.
