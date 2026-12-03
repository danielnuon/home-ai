# Day 1 quick start: hand the Phase 0 setup to Claude

You do about 15 minutes of clicking, then paste one prompt into Claude Code on the Mac mini.
Claude runs the Phase 0 scripts (`scripts/phase0/`, spec 24.3) in order, checks each result, and
stops when it needs you. It needs you for an administrator password dialog, a sign-in link, a few
switches in the Tailscale website, and one step whose password only you may see. The full manual
version is `owner_privileged_steps.md`.

Have ready: paper and a pen, the phone with Tailscale signed in and an SSH app (for example
Termius), and the mini on power, on Wi-Fi or Ethernet (Ethernet is optional, decision 210;
pre-boot SSH unlock is most reliable over the cable). The build starts with the Mac mini alone
(decision 210): the phone does every manual check, and no second computer or external working
drive is needed. Both are optional future additions. A UPS
is strongly recommended (4.2, decision 207). Plug the mini into it now if you have one. In your
router, give the mini a fixed (reserved) LAN address. Pre-boot SSH unlock after a power cut
uses that address, because Tailscale is not running yet (12.2).

**Three secrets go on paper and nowhere else:** the FileVault recovery key, the working drive's
password, and the backup (restic) password. Never type them into Claude, a file or a photo.

## What you do by hand (about 15 minutes)

1. **Setup Assistant.** Create the first account with the account name **`deskadmin`**. Skip the
   Apple Account for it. When FileVault is offered, turn it on and choose **create a recovery key
   and do not use my iCloud account** [CHECK wording on macOS 27]. **Write the key on paper.**
2. **Updates.** System Settings > General > Software Update: install everything, then restart.
3. **`owner` account.** System Settings > Users & Groups > Add User: **Standard**, account name
   **`owner`**. Being created by `deskadmin` lets it unlock FileVault. You sign it in to your Apple
   Account later, in Phase 9.
4. **Sharing.** System Settings > General > Sharing: turn on **Screen Sharing** and **Remote
   Login**, each for **Only these users: deskadmin, owner**.
5. **Claude Code.** As `deskadmin`, open Terminal and run:

   ```sh
   curl -fsSL https://claude.ai/install.sh | bash
   ```

   Open a new Terminal window, run `claude`, and sign in with your account.

## The prompt

Paste this into Claude Code as your first message:

```text
Set up Phase 0 of my home AI platform on this Mac mini, end to end, using the scripts in
https://github.com/danielnuon/home-ai (scripts/phase0/ and scripts/QUICKSTART.md).

Rules:
- Never ask me for, print, or store a password, recovery key or other secret. For every sudo
  step, set SUDO_ASKPASS to scripts/phase0/askpass.sh and use `sudo -A`, so I type the
  deskadmin password into a macOS dialog, not into this chat.
- Do not run 60-starter-backup.sh yourself. When you reach it, ask me to run it in my own
  Terminal window, because it shows the backup password once for my paper copy.
- Stay in Claude Code's default permission mode, where I approve each command. Before I type a
  password into a sudo dialog, show me the exact `sudo -A` command it is for.
- Do not erase, format or partition any disk. Do not turn FileVault off or change it.
- Change nothing outside what the scripts do. If a script prints FAIL or exits with an error,
  stop, show me the output, explain what you think went wrong, and wait for me.
- Use 600-second timeouts for steps that wait on me (the Tailscale sign-in).

Steps:
1. Download the repository without git:
   mkdir -p ~/home-ai-phase0 && curl -fsSL https://github.com/danielnuon/home-ai/archive/5a6ea3e92eeeee45b789b1bd92c4caa39481ac11.tar.gz | tar xz -C ~/home-ai-phase0 --strip-components 1
   This is pinned to one reviewed commit, so a later push to main cannot change what runs
   under sudo. Then cd ~/home-ai-phase0/scripts/phase0 and run `xattr -cr .` there.
2. Run ./00-preflight.sh and summarize it in five lines: macOS build, chip and memory,
   whether FileVault is on, whether deskadmin and owner exist with the right roles, and whether
   /Volumes/Data is mounted.
3. Check that `sudo fdesetup list` (through askpass) shows both deskadmin and owner. If owner
   is missing, stop and tell me to add it in System Settings > Privacy & Security > FileVault.
4. SSH key: skip it (optional, decision 210). Note in the summary that 10-os-settings.sh will
   WARN and keep password login on (reachable only over the tailnet once pf is in place), and
   that 90-verify.sh reports it as DEFER.
5. Run with sudo -A: 10-os-settings.sh, 30-users-groups.sh, then 40-directories.sh.
6. Install Homebrew non-interactively, using the askpass helper:
   NONINTERACTIVE=1 SUDO_ASKPASS=<askpass path> /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
   Then add /opt/homebrew/bin to PATH for this session.
7. Run ./50-tailscale.sh as deskadmin (no sudo; the script uses askpass itself). Show me the
   sign-in link it prints and wait. After sign-in, ask me to do three things in
   https://login.tailscale.com/admin and reply "done": turn on MagicDNS, turn on HTTPS
   Certificates, and choose Disable key expiry for this Mac only. Phones and other devices keep
   their default expiry (decisions 102 and 104). Then run ./50-tailscale.sh --serve-check.
8. Run 20-pf-anchor.sh with sudo -A.
9. If /Volumes/Data is not mounted, tell me the working drive is skipped (optional, decision 210).
   If a new external drive is attached but not set up, do not touch it. Tell me to follow step 11
   of owner_privileged_steps.md, which erases the drive, and wait.
10. Ask me to run this in my own Terminal window and reply "done":
    cd ~/home-ai-phase0/scripts/phase0 && sudo ./60-starter-backup.sh
11. Run 70-restore-test.sh with sudo -A. It must end with "restore test: pass".
12. Run 90-verify.sh with sudo -A. Then walk me through its four MANUAL checks one at a time.
    I do them from my phone (Tailscale app and an SSH app such as Termius). First the LAN block
    test: phone on the home Wi-Fi with Tailscale OFF, connect to <mini LAN IP> port 22; it must
    hang with no prompt. Then the UPS check, if I have one. The last two restart the Mac, so
    before them tell me this session will end and that I should reopen Claude Code afterwards
    and say "continue Phase 0 from step 13". I run both restarts myself in my own Terminal,
    because each asks for a password: (a) `sudo fdesetup authrestart`, then from the phone over
    Tailscale, while the mini shows the login window, `ssh deskadmin@<mini MagicDNS name>`;
    (b) `sudo shutdown -r now`, then without touching the mini, after two minutes, from the
    phone on the home Wi-Fi with Tailscale OFF, `ssh deskadmin@<mini LAN IP>` with the
    deskadmin password, which must unlock FileVault and finish booting (pre-boot SSH unlock,
    spec 12.2). It counts only if the mini's MagicDNS name stayed unreachable until then.
13. Write ~/phase0-summary.md: the commit the scripts came from (step 1), each step with ok,
    changed, skipped or FAIL, the four MANUAL results I reported, the versions of
    macOS, tailscale and restic, the `powermode` line from `pmset -g` (or that there is none),
    every [CHECK] line the scripts printed, and the paths of the
    newest verify-*.txt and restore-test-*.txt in /var/log/aiplatform/phase0/. It must not
    contain any secret. Tell me to share that file in my project thread, then to log out of
    deskadmin and log in as owner with the screen locked (spec 5.1 and 5.3: deskadmin is never
    left logged in).
```

## While it runs

- **A "sudo" password dialog** is Claude asking to run one administrator step. Type the
  `deskadmin` password into the dialog. Never type it into the chat. Expect about ten of them,
  because sudo can't remember the password without a terminal.
- **Claude Code also asks before each command.** Keep it in its default permission mode (no
  auto-accept or bypass). The password dialog doesn't say what it's for, so read the `sudo -A`
  command Claude Code shows you before typing the password.
- **The backup password** (step 10) appears only in your own Terminal window. Write it on paper,
  then type `written`.

## When it ends

Share `~/phase0-summary.md` in the project thread. The results then go into
`docs/INFRASTRUCTURE.md`, Phase 0 closes (with any deferrals listed there), and Phase 0a (hardware acceptance, `scripts/hardware-acceptance/`) starts the same
day. It includes a 3-hour sustained run and a full-budget memory run (25.4). There is no return
deadline, because you are keeping the Mac (decision 208). Its numbers set the first model plan. If you ever
add a working drive (optional, decision 210), follow step 11 of `owner_privileged_steps.md`, then ask Claude to rerun
`40-directories.sh`, `70-restore-test.sh` and `90-verify.sh`. The backup switches to two-drive
mode by itself.

## The pinned commit

Step 1 pins the newest commit that changed `scripts/phase0/`. This file always sits in a later
commit, because a commit cannot contain its own hash, so the tarball's own copy of this file
names an older pin. That is expected. What matters is that the scripts match: `git diff <pin>
main -- scripts/phase0` must be empty, and the pin moves whenever a script changes.

Run on 2026-12-03 (decision 209) from c300576, whose `scripts/phase0/` is identical to the
reviewed 85e0433: `askpass.sh`, High Power mode (`powermode 2`), the LAN block and remote login
after `authrestart` all worked. The restore test needed the `com.apple.rootless` fix now in
the pin. Still untested: the Homebrew install through askpass (Homebrew was already there),
pre-boot SSH unlock (inconclusive), `tailscale serve` with HTTPS (no certificate issued) and
the optional working-drive steps. `docs/INFRASTRUCTURE.md` has the full record.
