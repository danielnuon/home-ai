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
/bin/sh -ec 'cd /Users/owner/home-ai/repo; test "$(git branch --show-current)" = main; changes=$(git status --porcelain); test -z "$changes"; test "$(git remote get-url origin)" = https://github.com/danielnuon/home-ai.git; git fetch origin main; target=$(git rev-parse FETCH_HEAD); git merge-base --is-ancestor "$target" FETCH_HEAD; git merge --ff-only "$target"; test "$(git rev-parse HEAD)" = "$target"; git log -1 --oneline'
```

If the update stops, keep your local work. Inspect git status as owner and resolve any differences before retrying.

Keep owner logged in.

## 3. Dry run (any account, no sudo)

```sh
/Users/owner/home-ai/repo/scripts/install/install.sh --dry-run      # or: make install-dry-run
```

It prints every command it would run (`would ...`) and ends with `Phase N: planned` for 1 to 8.

## 4. Install (deskadmin)

```sh
sudo -H -u owner /bin/sh -ec 'cd /Users/owner/home-ai/repo; test "$(git branch --show-current)" = main; changes=$(git status --porcelain); test -z "$changes"; test "$(git remote get-url origin)" = https://github.com/danielnuon/home-ai.git; git fetch origin main; target=$(git rev-parse FETCH_HEAD); git merge-base --is-ancestor "$target" FETCH_HEAD; git merge --ff-only "$target"; test "$(git rev-parse HEAD)" = "$target"; git log -1 --oneline' && sudo /Users/owner/home-ai/repo/scripts/install/install.sh
```

Recommend using Copy commands in Brain > Updates when available because that pins the reviewed release. This fallback follows latest main, updating the owner checkout then starting the installer from deskadmin. Type `yes` only if the installer shows the first 12 commit characters of the expected release without `-dirty`. The full log is kept in `/var/log/aiplatform/install/`.

What it does, in order:

| Phase | Install | Checks |
| --- | --- | --- |
| Release | Builds `/opt/aiplatform/releases/<commit>`: the code from `git archive HEAD`, a venv with the hashed dependencies from `uv.lock` (Homebrew Python 3.13), and Brain's web build (built as `owner`, never as root). Links `/opt/aiplatform/{venv,web,current}` to it and keeps the old target as `previous` | |
| 1 (R-27, R-16) | Folders under `/etc`, `/var/aiplatform`, `/var/lib/aiplatform`, `/var/log/aiplatform`; `watchdog.json`; the starter backup with SQLite online copies; the audit logger, secrets broker and watchdog LaunchDaemons | Each service running, both sockets present, the Phase 1 tests as root (covers R-27's three [CHECK]s) |
| 2 (R-28) | The MLX worker (decision 224): any model in `config/models.plan.json` missing from `/Users/owner/hf` is downloaded as the Owner (the embedding and fallback models, about 3GB, on first run); `/etc/aiplatform/models.lock` is written from that plan and the downloaded files (CDR-0002); a worker token goes to the Owner's `~/Library/Application Support/aiplatform/` and Brain's `/var/lib/aiplatform/portal/`; the `com.aiplatform.mlx-worker` LaunchAgent is loaded in the Owner's session (it needs the Owner logged in) | The Phase 2 tests, the agent running, and `python -m aiplatform.pipeline_engine.smoke`: one plain answer and one parsed tool call from the real model |
| 3 (R-30, R-31) | `scripts/phase3/install-isolation.sh` (folders, `policy.yaml`, Colima config, five services) | Five services running, the Phase 3 tests, then the containment suite (`make containment`), evidence in `/var/log/aiplatform/phase3` |
| 4 (R-35) | Only if the release has the approval gate (PR 63). Gate folders, `settings.defaults.yaml`, `/usr/local/bin/aigate`, the signing key (`aigate keys-init`, once only), the gate and Brain LaunchDaemons (`RP_ID` and the Owner login from `tailscale status`), and `tailscale serve` to Brain over HTTPS unless serve already points elsewhere | Gate and Brain running, Brain's `/health`, the Phase 4 tests |
| 5 | Runs `scripts/phase5/install.sh` and `check.sh` if they exist. Phase 5 (PR 64) runs inside Brain, on the real model through the MLX worker since R-28 (`BRAIN_ENGINE=local` in Brain's property list; chats are kept in `/var/lib/aiplatform/portal/tasks.db`), until R-40 makes it a service, so today there is nothing more to install | |

| 6, 7 | Nothing: optional cloud and voice are not built and stay off (24.1) | |
| 8 (decision 223) | `schedule.yaml`, the Phase 3-8 services in `watchdog.json`, the scheduler LaunchDaemon (root), a watchdog restart for the operations monitor, then the Phase 0 starter-backup LaunchDaemon is unloaded because the scheduler runs the nightly backup now (its plist is kept in `/opt/aiplatform/removed/`, and `--uninstall 8` puts it back). Brain's property list has `BRAIN_OPS=socket` | Scheduler running, `ops.sock`, the watchdog's `operations` section, the starter-backup daemon unloaded, the Phase 8 tests |

A failed phase stops the run, because later phases build on it.

If `test_vm_cannot_see_the_owners_home` fails, keep the install stopped. As the Owner, inspect
the mounts and the directory inside the Colima VM. A Docker bind can leave empty directories
inside the VM even without a home mount. Verify the filesystem and every entry before drawing
that conclusion. Investigate any mount, link, file or uncertainty. Never remove anything on the
Mac to clear this error. Keep the containment check intact. After a verified fix, rerun the
same installer from deskadmin.

After Phase 8, the heartbeat stays "not set up" until you create the free Healthchecks.io check
and store its ping URL as the secret `root.heartbeat_url` (OI-14). Degraded-mode drills run at
the desk: `sudo /opt/aiplatform/venv/bin/python -m aiplatform.operations drill <mode> on|off`.

Options: `--phases 3` or `--phases 1-3`; `--checks-only` (rerun the checks, install nothing);
`--no-checks`; `AIP_POOL_FULL=1` adds the memory part of the containment suite (R-32, after R-28).
`BRAIN_OWNER_LOGIN=you@example.com` overrides the login read from Tailscale.

## 5. First passkey (R-35, OI-10)

```sh
sudo aigate desk-code          # deskadmin: one-time code, 15 minutes
```

On the phone, open `https://<mini>.<tailnet>.ts.net`, go to Security, Add a passkey, and enter the
code. Skip `sudo aigate totp-enroll`: TOTP is only for Discord, which is deferred (R-29).

## Rollback

```sh
sudo /Users/owner/home-ai/repo/scripts/install/install.sh --rollback       # previous release, services restarted
sudo /Users/owner/home-ai/repo/scripts/install/install.sh --uninstall 3    # unload phases 3-5, newest first
```

`--rollback` relinks `/opt/aiplatform` to the previous release; on the first install there is none,
so use `--uninstall 1`. `--uninstall N` unloads that phase's services and later ones and moves their
property lists to `/opt/aiplatform/removed/<time>/`. Neither deletes data: `gate.db`, `tasks.db`,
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

## Web lookups for Atlas (deskadmin, once)

Atlas can look things up only after these steps: the installed policy names neither the tool nor
its three hosts before step 3. Install the release first. Every command is one line, from
**deskadmin**, with `owner` logged in.

1. Try the planted instructions on the real model. It sends nothing to the web and takes some
   minutes. Go on only when it ends with `87/87`. With fewer, stop here, change nothing, and send
   Claude or Codex the printed lines: they name the failed items and hold no page text.

   ```sh
   sudo -H -u owner /opt/aiplatform/venv/bin/python -I -m aiplatform.web_lookup.corpus_eval --corpus /opt/aiplatform/current/src/tests/fixtures/injection/web.json --token-file "/Users/owner/Library/Application Support/aiplatform/worker.token"
   ```

2. Say which town the weather is for. It asks two questions, so the town never stands in the
   command. Answer `y` to the second only if the search company may get the town for questions about
   places near you. It must end with `Saved`.

   ```sh
   sudo /opt/aiplatform/venv/bin/python -I -c 'import json, pathlib; from aiplatform.web_lookup.service import load_config; town = input("Home town: ").strip() or input("Please type a town: ").strip(); send = input("Send your town to the search company for questions about places near you? (y/N) ").strip().lower() == "y"; p = pathlib.Path("/etc/aiplatform/web-lookup.json"); p.write_text(json.dumps({"version": 1, "home_place": town, "search": True, "town_in_searches": send}) + "\n"); p.chmod(0o644); print("Saved" if load_config()[0] else "Not accepted: run it again with a plain town name of at most 60 characters")'
   ```

3. Compare the installed policy with the release's. The install never replaces that file, so it can
   be some versions behind. Lines that start with `>` are new. Expect only these three: `web.lookup`
   in the list of tools, the `lookup` hosts, and perhaps
   `"notes.draft", "notes.list", "notes.read", "notes.search"`, which lets a role that has been
   granted them use the note tools. Stop if there is anything else, such as a line that starts with
   `<` and doesn't come back below it with one of these added.

   ```sh
   diff /etc/aiplatform/policy.yaml /opt/aiplatform/current/src/config/policy.yaml
   ```

   ```sh
   { sudo test -e /etc/aiplatform/policy.yaml.before-web || sudo cp -p /etc/aiplatform/policy.yaml /etc/aiplatform/policy.yaml.before-web; } && sudo install -o root -g wheel -m 644 /opt/aiplatform/current/src/config/policy.yaml /etc/aiplatform/policy.yaml
   ```

4. Let the watchdog see the new service. The first command should show the `web-lookup` line and
   perhaps `aivault`, which was added after the first install. Stop if there is anything else.

   ```sh
   diff /etc/aiplatform/watchdog.json /opt/aiplatform/current/src/config/watchdog.json
   ```

   ```sh
   sudo install -o root -g wheel -m 644 /opt/aiplatform/current/src/config/watchdog.json /etc/aiplatform/watchdog.json
   ```

5. Restart what reads these files.

   ```sh
   for s in egress-proxy web-lookup watchdog brain; do sudo launchctl kickstart -k system/com.aiplatform.$s; done
   ```

6. Ask Atlas for the weather, and for something in the news.

To take it all back, restore the old policy. Atlas isn't offered the tool any more:

```sh
sudo cp -p /etc/aiplatform/policy.yaml.before-web /etc/aiplatform/policy.yaml && for s in egress-proxy brain; do sudo launchctl kickstart -k system/com.aiplatform.$s; done
```

After `install.sh --rollback` to a release from before web lookups, also stop the service, which
would otherwise restart every 10 seconds: `sudo launchctl bootout system/com.aiplatform.web-lookup`.

To switch search off and keep the weather, run this:

```sh
sudo /opt/aiplatform/venv/bin/python -I -c 'import json, pathlib; p = pathlib.Path("/etc/aiplatform/web-lookup.json"); d = json.loads(p.read_text()); d["search"] = False; p.write_text(json.dumps(d) + "\n")' && sudo launchctl kickstart -k system/com.aiplatform.web-lookup
```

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
