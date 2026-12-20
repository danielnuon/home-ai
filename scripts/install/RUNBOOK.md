# Install Phases 1 to 8 on the Mac mini (one step)

`scripts/install/install.sh` installs Phases 1 to 8 in order (6 and 7 are optional and stay off), checks each phase on the Mac, and
prints a pass or fail summary (spec 24.1; R-27, R-28, R-30, R-35, R-48; decision 219). It is
idempotent: a rerun skips what is already in place and continues from a failure.

**When:** only after Phase 0a (hardware acceptance) passes and its result is recorded in
`docs/INFRASTRUCTURE.md`. The mini works alone: 64GB, Wi-Fi, no external drive (decision 210).
With no working drive, `work/` and `cache/` live at `/var/aiplatform/data` (decision 215).

## Who runs what

| Step | Account | Why |
| --- | --- | --- |
| 1. `brew install` the tools | **deskadmin**, no sudo | Homebrew belongs to deskadmin |
| 2. Log `owner` in (Fast User Switching) and leave the session open | owner | Colima runs in owner's session (Phase 3) |
| 3. Dry run | **deskadmin** or owner, no sudo | Reads only |
| 4. Install | **deskadmin**, with `sudo` | Root-owned code, LaunchDaemons, keychain |
| 5. First passkey | **deskadmin** for `sudo aigate desk-code`, then the phone | OI-10 |

Claude Code runs as `owner`, which cannot use sudo. Claude prepares and reads the output; Danny
runs steps 1, 4 and 5 in a deskadmin Terminal (or over Screen Sharing). Every **deskadmin** step is
marked as such below.

## 1. Tools (deskadmin, once)

```sh
brew install uv python@3.13 colima docker node pnpm
```

Tailscale is already installed by Phase 0. Record the versions in `INFRASTRUCTURE.md`
(`brew list --versions uv python@3.13 colima docker node pnpm`).

## 2. Get the code (owner)

The checkout on the mini is `/Users/owner/home-ai/repo` (the spec sits beside it in `~/home-ai`).

```sh
sudo -u owner /bin/sh -ec 'cd /Users/owner/home-ai/repo; test "$(git branch --show-current)" = main; changes=$(git status --porcelain); test -z "$changes"; test "$(git remote get-url origin)" = https://github.com/danielnuon/home-ai.git; git fetch origin main; git merge --ff-only FETCH_HEAD; test "$(git rev-parse HEAD)" = "$(git rev-parse FETCH_HEAD)"; git log -1 --oneline'
```

If the update stops, keep your local work. Inspect git status as owner and resolve any differences before retrying.

## 3. Dry run (any account, no sudo)

```sh
/Users/owner/home-ai/repo/scripts/install/install.sh --dry-run      # or: make install-dry-run
```

It prints every command it would run (`would ...`) and ends with `Phase N: planned` for 1 to 5.

## 3. Dry run (any account, no sudo)

```sh
/Users/owner/home-ai/repo/scripts/install/install.sh --dry-run      # or: make install-dry-run
```

It prints every command it would run (`would ...`) and ends with `Phase N: planned` for 1 to 5.

## 4. Install (deskadmin)

The combined command updates the checkout as owner then starts the installer from deskadmin.

```sh
sudo -H -u owner /bin/sh -ec 'cd /Users/owner/home-ai/repo; test "$(git branch --show-current)" = main; changes=$(git status --porcelain); test -z "$changes"; test "$(git remote get-url origin)" = https://github.com/danielnuon/home-ai.git; git fetch origin main; target=$(git rev-parse FETCH_HEAD); git merge-base --is-ancestor "$target" FETCH_HEAD; git merge --ff-only "$target"; test "$(git rev-parse HEAD)" = "$target"; git log -1 --oneline' && sudo /Users/owner/home-ai/repo/scripts/install/install.sh
```

Copy commands in Brain > Updates pins the offered commit. The generic fallback in section 4 follows the latest main and is only for when that commit matches the reviewed release. Check the first 12 Git characters printed by the installer before typing yes.

If the update stops, keep your local work. Inspect git status as owner and resolve any differences before retrying.

Type `yes` at the prompt. The full log is kept in `/var/log/aiplatform/install/`.

What it does, in order:

| Phase | Install | Checks |
| --- | --- | --- |
| Release | Builds `/opt/aiplatform/releases/<commit>`: the code from `git archive HEAD`, a venv with the hashed dependencies from `uv.lock` (Homebrew Python 3.13), and Brain's web build (built as `owner`, never as root). Links `/opt/aiplatform/{venv,web,current}` to it and keeps the old target as `previous` | |
| 1 (R-27, R-16) | Folders under `/etc`, `/var/aiplatform`, `/var/lib/aiplatform`, `/var/log/aiplatform`; `watchdog.json`; the starter backup with SQLite online copies; the audit logger, secrets broker and watchdog LaunchDaemons | Each service running, both sockets present, the Phase 1 tests as root (covers R-27's three [CHECK]s) |
| 2 (R-28) | The MLX worker (decision 224): any model in `config/models.plan.json` | The worker starts and the health check returns 200 |
| 3 (R-29) | The `gate` service, the `tailscale` serve config, the `aiportal` web build, the `aiapply` config applier | `gate.sock` and `portal.sock` are reachable; `aiapply status` shows the last run |
| 4 (R-30) | The `watchdog` LaunchDaemon, the `audit` LaunchDaemon, the `secrets-broker` LaunchDaemon | All three are `state = running` in `launchctl` |
| 5 (R-35) | The `colima` VM with the right CPU/memory, the `docker` daemon, the `pnpm` global store | `colima status` reports running; `docker info` shows the expected storage driver |
| 6 (optional) | The `discord` bot, the `bench` runner | Only if the policy enables them |
| 7 (optional) | The `phase0` scripts for hardware acceptance | Only if Phase 0a is enabled |
| 8 (R-48) | The `tailscale` serve config for HTTPS | `tailscale status` shows the HTTPS endpoint |

## Rollback

The install keeps the previous release at `/opt/aiplatform/releases/<previous-commit>`. To roll back:

```sh
sudo ln -sfn /opt/aiplatform/releases/<previous-commit> /opt/aiplatform/current
sudo launchctl kickstart -k system/com.aiplatform.gate
sudo launchctl kickstart -k system/com.aiplatform.portal
```

The old release stays at `/opt/aiplatform/removed/<time>/`. Neither deletes data: `gate.db`, `tasks.db`,
the audit log, keychain items and `/etc/aiplatform` stay. Edited files in `/etc/aiplatform` are
never overwritten by an install; it warns instead.

## Updates after this (decision 225)

After this install, merged work is installed from Brain: Updates, Install, then the passkey. The
config applier builds the release, restarts only the services it changes, runs their checks and
rolls back on a failure; `aiapply status` shows the last one. Two things stay at the desk:

- **A passkey added later** approves installs only once pinned: `sudo aiapply pin-passkeys --rp-id <mini>.ts.net`
  (every desk run of this script pins them too).
- **Releases that change** `config/policy.yaml`, `config/colima.yaml`, `org/profiles/`, `launchd/`,
  `scripts/phase0/` or `scripts/phase3/`: Brain shows them with this script's command instead of Install.

## Not part of this install

| Item | Why | When |
| --- | --- | --- |
| R-28 engine adapter, bench, first plan | Needs the engine Phase 0a picks | After Phase 0a, builder work |
| R-31 [CHECK]s beyond the suite, R-33 image digest | Recorded from the containment run | With the Phase 3 install |
| R-36 Gatekeeper bot, R-39 `discord_detail_max` | Discord is deferred (decision 214) | With R-29 |
| R-37 config applier (C18) | Not built yet | Before Phase 5 becomes a service |
| R-38 recovery codes, secret form, sessions | Phase 6 | With Phase 6 |
| R-40 Phase 5 as a service | Not built yet | After this install |
| OI-14 heartbeat check, R-49 to R-53 | Phase 8 items left for later (spec 27.3) | See the spec |

## [CHECK] on the first run

- `tailscale serve --bg --https=443 http://127.0.0.1:8406` and `tailscale serve --https=443 off`
  match the installed Tailscale's syntax.
- `launchctl print` shows `state = running` for a running daemon on macOS 27 (also R-27).
- Brain as `aiportal` can read `/opt/aiplatform/web` and reach `gate.sock`.
