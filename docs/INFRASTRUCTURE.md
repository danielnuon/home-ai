---
id: RUNBOOK-0001
title: "Infrastructure record"
type: runbook
status: approved
owner_role: ENG-2
approver: owner
created: 2026-12-03
last_reviewed: 2026-12-03
review_cadence_days: 90
risk_class: R1
work_item: null      # built before the work-item system exists
supersedes: []
covers: [scripts/phase0/**, scripts/QUICKSTART.md, scripts/owner_privileged_steps.md, scripts/bootstrap.md]
data_class: internal
---

# Infrastructure record

The runbook record that spec 24.2 asks for: every [CHECK] result, restore-drill results, the
backup mode in use, and how the Mac was set up. Secrets never go here. This first version holds
Phase 0; later phases add their sections.

## Phase 0: complete with deferrals (2026-12-03, decision 209)

Run on 2026-12-03 by Claude Code on the Mac mini, from `scripts/phase0/` at commit
`c300576de0c4a39930dee204552225eee2d22167` (downloaded as a tarball, no git). That commit's
`scripts/phase0/` is identical to the reviewed `85e043378a8dcb20ec79855312a04228812335f6`, so the
scripts that ran were the reviewed ones. One local edit was made, to `70-restore-test.sh`; it is
now in the repository (see Restore test).

Phase 0's exit criteria (spec 24.1) are met for what is connected today: remote login over
Tailscale works from the login window after `fdesetup authrestart`; a restore from the backup in
use (the same-disk repository, decision 96) passes; the permissions in 5.5 pass `90-verify.sh`.
No UPS is used, so its criterion does not apply. The items below are deferred, each with its next
step. Phase 0a (hardware acceptance, 25.4) can start; its scripts are in `scripts/hardware-acceptance/`.

### Phase 0a (hardware acceptance)

Phase 0a passed on 2026-12-03, with its two manual checks deferred (spec decisions 220 and 221,
CDR-0002). Results and the script fixes are in `docs/work/phase-0a/` (PR 67). Deferred, not failed:

| Check (spec 25.4) | Next step |
| --- | --- |
| `sudo fdesetup authrestart`, log in over Screen Sharing through Tailscale, the MLX worker answers over the tailnet | At the next planned restart |
| Turn Wi-Fi off and on; Tailscale reconnects unaided | Any convenient moment |

A failure of either reopens Phase 0a for that row only. The Phases 1 to 5 install
(`scripts/install/RUNBOOK.md`, decision 219) may proceed.

### Machine and versions

| Item | Value |
| --- | --- |
| Hardware | Apple M5 Pro, Mac17,16, 18 cores, **64GB** (matches spec 4.1 and decision 95) |
| macOS | 27.2.1 (build 26B131) |
| tailscale | 1.106.3, Homebrew formula, pinned; open-source `tailscaled` as a system daemon |
| restic | 0.19.1, darwin/arm64, checksum-pinned |
| Homebrew | 7.0.19, already installed and working, so its installer was not run |
| Power mode | `pmset -g` lists `powermode`; set to 2 (High) by `10-os-settings.sh` |
| Network | Wi-Fi (Ethernet is optional, decision 210); MagicDNS resolver set on the Wi-Fi service |

### Steps

| Step | Result |
| --- | --- |
| Preflight | ok: FileVault on; `deskadmin` administrator, `owner` standard; `/Volumes/Data` not mounted |
| `fdesetup list` | ok: both `deskadmin` and `owner` |
| SSH key | skipped: optional (decision 210) |
| `10-os-settings.sh` | changed: power, High Power mode, firewall. SSH key-only skipped with WARN (no key) |
| `30-users-groups.sh` | changed: six service users (461–466), four shared groups (471–474) |
| `40-directories.sh` | changed: internal SSD folders. Working drive skipped (none; optional, decision 210) |
| `50-tailscale.sh` | changed: installed, daemon, signed in, MagicDNS resolver on Wi-Fi |
| Admin console | ok: MagicDNS on, HTTPS certificates on, key expiry off for this Mac (verify confirms) |
| `50-tailscale.sh --serve-check` | FAIL three times: no HTTPS certificate issued. Later the same day, after the machine was renamed `mini`: **pass** (decision 211) |
| `20-pf-anchor.sh` | changed: anchor, guard and LaunchDaemon installed; pf enabled |
| `60-starter-backup.sh` | ok, run by the Owner in their own Terminal: restic, keychain entry, LaunchDaemon |
| `70-restore-test.sh` | first run FAIL (restic exit 1, see below); after the fix: **pass**, same-disk |
| `90-verify.sh` | one FAIL, "SSH public keys only", because no key was added; working drive DEFER; all else ok. The repository version reports a missing key as DEFER too (decision 210) |

### Manual checks (from the phone: Tailscale and Termius)

| Check | Result |
| --- | --- |
| pf blocks the LAN (port 22, Tailscale off, phone on home Wi-Fi) | pass: the connection hung with no prompt. Port 5900 was not tried from the LAN; `90-verify.sh` confirmed the anchor covers 22 and 5900 |
| UPS pull-the-plug | not applicable: no UPS |
| Remote login after `sudo fdesetup authrestart` (phone over Tailscale) | pass |
| Pre-boot SSH unlock after `sudo shutdown -r now` (phone on the LAN) | inconclusive, deferred. Attempt 1 never tried the LAN address before a desk login. Attempt 2 got "connection could not be established", but the mini's keyboard and mouse had been touched, so it does not count. Not known whether it works over Wi-Fi |

### [CHECK] results (spec 27.2)

| Item | Result |
| --- | --- |
| 27.2 #1: macOS version and build; `pmset` flags | 27.2.1 (26B131); flags set by `10-os-settings.sh` and checked by `90-verify.sh`. UPS: none |
| 27.2 #22: `tailscale serve` with HTTPS on the open-source `tailscaled` | yes: works, after renaming the machine to `mini` (see Tailscale HTTPS) |
| 27.2 #22: pf rules load and are enforced | yes; the LAN block passed. Survival across an OS update is still open |
| 27.2 #33: High Power Mode on the M5 Pro mini under macOS 27 | yes: `pmset -g` lists `powermode`, and 2 (High) was accepted |
| 27.2 #33: pre-boot SSH unlock | open: inconclusive, see above |
| `60-starter-backup.sh` [CHECK] lines | not recorded: it ran in the Owner's Terminal, whose output Claude did not see |

### Restore test

The first run failed. `restic restore` exited 1 because the snapshot's parent folders (`/var`)
carry the `com.apple.rootless` extended attribute, which System Integrity Protection lets no
process set, and `set -e` stopped the script before the comparison. The fix, now in the
repository: `restic restore ... --exclude-xattr com.apple.rootless`. The script also reports a
failed restore as FAIL and cleans its scratch folder instead of exiting, and removes scratch
folders left by an earlier stopped run when it starts. With the fix, the test passed in
same-disk mode.

The failed run left `/var/backups/aiplatform/restore-test-20261203T203344Z` (root-only); the
next run of `70-restore-test.sh` removes it. Its incomplete evidence file
`restore-test-20261203T203344Z.txt` stays as the record of the failure.

### Evidence on the Mac

- Newest verify: `/var/log/aiplatform/phase0/verify-20261203T203838Z.txt`
- Newest restore test: `/var/log/aiplatform/phase0/restore-test-20261203T203604Z.txt`

### Deviations from the runbook

1. Commit c300576 was used while its own `QUICKSTART.md` pinned 85e0433. Expected: a commit
   cannot name its own hash. The scripts are identical, so nothing unreviewed ran. The pin rule
   is now written in `scripts/QUICKSTART.md` (The pinned commit).
2. The SSH key step was skipped; SSH password login stays on, reachable only over the tailnet,
   because pf drops the LAN. Key-only SSH is now optional (decision 210).
3. The Homebrew installer was not run; Homebrew was already installed.
4. The Mac stays on Wi-Fi, not Ethernet; Ethernet is now an optional later step (decision 210).
5. Extra read-only diagnostics for the Tailscale certificate: status JSON, a request to Let's
   Encrypt, and root reads of the `tailscaled` property list, `/Library/Tailscale` and its `certs`
   folder.
6. The local restore-test edit described above (edited file sha256
   `6f89e6235197ee9100037422dd405b368a58c86f85354919fcd4ba02e7248f7f`; the repository version adds
   the clean-failure handling, so its hash differs).
7. Manual checks were done from the phone instead of the MacBook. The runbooks now say so.

### Deferred items

The build starts with the Mac mini alone, on Wi-Fi (decision 210): no second computer, no
external working drive and no Ethernet cable yet. These are the open items for that setup.

| Item | Next step | Needed by |
| --- | --- | --- |
| Router DNS | The router hands out DNS server `192.152.0.1`, which is outside the LAN subnet `192.168.88.x` and is not a private address. Probably a typo for a router address; check the router's DHCP DNS setting | Before Phase 0a downloads models |
| Pre-boot SSH unlock | Redo without touching the mini; the MagicDNS name must stay unreachable until the LAN unlock. On Wi-Fi it is unconfirmed; if it fails, unlocking after a power cut needs the desk or Ethernet | Before relying on it after a power cut |
| UPS | Optional but strongly recommended (4.2, decision 207); then the pull-the-plug check | Any time |

### Optional additions (decision 210)

| Item | What it adds | How |
| --- | --- | --- |
| SSH key | Key-only SSH instead of password SSH (password SSH is already tailnet-only) | Add the phone SSH app's public key, rerun `10-os-settings.sh` and `90-verify.sh`, then repeat the pre-boot unlock check, since key-only SSH may refuse its password |
| Ethernet | A wired link, which published tests found more reliable for pre-boot SSH unlock | Plug in the cable, rerun `50-tailscale.sh` (MagicDNS resolver on the Ethernet service) and `90-verify.sh`, check that Tailscale reconnects |
| Working drive | A second copy of the backup on another disk (today's backup is same-disk: it undoes deleted and bad files, not an SSD failure), and room for models beyond the internal SSD | `owner_privileged_steps.md` step 11, then `40-directories.sh`, `60-starter-backup.sh`, `70-restore-test.sh`, `90-verify.sh` |

### Tailscale HTTPS: what failed and what fixed it

**Resolved 2026-12-03 (decision 211).** After the machine was renamed from `deskadmins-mac-mini`
to `mini` in the admin console, the certificate was issued and `./50-tailscale.sh --serve-check`
passed at `mini.<tailnet>.ts.net`. The rename was step 1 below; which part of it cleared the
stalled order is not known. The analysis from before the fix follows.

Seen: HTTPS is on for the tailnet (the node lists its certificate domain), Let's Encrypt answers
from the Mac, and `tailscaled` created its ACME account key, but `serve` stays at "Fetching TLS
certificate via ACME" and no certificate appears in `/Library/Tailscale/certs`. So the account
step works and the order stalls at the DNS-01 challenge or its validation. Tailscale's control
plane, not the Mac, publishes that TXT record, so the router's DNS setting is unlikely to be the
cause (an inference; not confirmed).

Likely fix, in order:

1. Rename the machine first. Every certificate name is published in the public Certificate
   Transparency log, and `deskadmins-mac-mini` names the administrator account. Rename it in the
   admin console (Machines > ... > Edit machine name), for example to `mini`.
2. Ask for the certificate directly, which prints the ACME error that `serve` hides:
   `sudo tailscale cert mini.<tailnet>.ts.net`. A rate-limit error means waiting until the time
   it names; then do not retry in a loop.
3. If it still hangs, check status.tailscale.com for a Certificates incident. The same symptom
   was a Tailscale-side outage on 2026-02-09, 2026-02-10 and 2026-06-01. Then retry
   `./50-tailscale.sh --serve-check`, and if that fails, contact Tailscale support with the
   `tailscale cert` output.

## Local model throughput (R-65, decision 229)

### Prompt-cache replay, 2026-12-09 (release 4b7318b)

The c6a and c6b test specs were replayed in parallel against the same sources as on 2026-12-05. The worker was restarted by the install, so it loaded PR 88's cache copy. Both runs were submitted, and their tests and lint passed.

| Measure | 2026-12-05 (ffccfab) | 2026-12-09 (4b7318b) |
| --- | --- | --- |
| Short step (under 120 generated tokens), median | 4.94 s (28 steps) | 1.90 s (26 steps, median prompt 9.3k) |
| Writing a file, two streams at once | 24 and 26 tok/s | 36 tok/s each |
| Setup before the first model call | 39.7 s | 6.0 s |
| The pair, wall time | 244 s | 303.5 s |

The pair was slower because one c6a call thought to the 12,000-token cap with no answer. That took about 184 s, and then the no-thinking retry answered in 2.5 s. Without that call the pair would have taken about 120 s; that is an estimate, not a measurement. PR 99 lowers the CODE agent's thinking cap to 6,000. It also records the cached tokens per call in the ledger and logs a `shim: call` line in model-server.log, so the next replay can count the cache hits directly rather than infer them from timings.

Still to measure: the pair re-timed with the cached counts, Brain chat time to first token on a long thread, and the memory the cache copies hold.
