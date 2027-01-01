---
id: GUIDE-0003
title: "The factory's first run"
type: runbook
status: approved
owner_role: KNW-1
approver: owner
created: 2026-12-31
last_reviewed: 2026-12-31
review_cadence_days: 90
risk_class: R1
work_item: null      # prepares the first work items
supersedes: []
covers: [scripts/local-coder/factory_pass.py, scripts/local-coder/install-factory.sh, scripts/local-coder/trial_items.py, config/factory/trial_items.json]
data_class: internal
---

# The factory's first run

How the Owner turns the dev factory on for its first trial, what counts as a pass, and how to stop
it. The bar is stage F1 in the [v2 spec](../spec/build-spec-v2.md) §9.3.6: ten low-risk changes
merged with no frontier model, a broken branch refused, and a bad merge undone.

Claude planned these ten jobs, so the trial tests only what comes after a plan: build, review,
merge. A local review alone decides, for tests and pages only. Full frontier review of
everything else stays as it is.

## Before the trial

| What | How to see it | State on 2026-12-31 |
| --- | --- | --- |
| `main` only takes pull requests with a green `ci` | `gh api repos/danielnuon/home-ai/rules/branches/main` | Done since 2026-12-05 |
| Proof for each local approval (df1 recovery) | PR 438 is merged | Done |
| The factory's items are reviewed first at night | The change that added this page is merged | Done |
| Undoing a bad merge | The change that added `rollback.py` is merged | Done when you read this on `main`; it has never met the real GitHub, so watch the first undo |
| The integrator's token | Step 1 below | The Owner's step |

Leave "require branches to be up to date" off in the ruleset. The integrator doesn't update a
branch, so every second merge would wait forever.

## Steps for the Owner

Run these as the everyday account, not `deskadmin`, in Terminal on the Mac's own screen. Over SSH
the login keychain is locked. Each command is one line.

1. **Make the token.** Open
   [this prefilled form](https://github.com/settings/personal-access-tokens/new?name=home-ai-integrator&description=Merges%20the%20factory%27s%20branches&expires_in=90&contents=write&pull_requests=write&actions=write).
   Under "Repository access" pick "Only select repositories" and choose `home-ai`. The form should
   show write access to Actions, Contents and Pull requests, and nothing else besides the Metadata
   that GitHub adds. Copy the token.
2. **Store it.** The command asks for the token twice and shows nothing while you paste:

   ```bash
   security add-generic-password -U -a "$USER" -s home-ai-integrator -w
   ```

3. **Check it.** This prints `success` when the token is stored and `main` is green. It only reads,
   so it doesn't prove that the token may write. The first pull request does; if the log says
   `integrate: failed` instead, check the token's repository and its three rights:

   ```bash
   cd ~/home-ai/wt-queue/scripts/local-coder && ~/home-ai/local-coder/.venv/bin/python -c "import github_client as g; c = g.GitHub('danielnuon/home-ai', g.token_from_keychain(), g.urllib_transport); print(c.check_state(c.main_sha()))"
   ```

4. **Install the factory's timer.** It stays off:

   ```bash
   bash ~/home-ai/wt-queue/scripts/local-coder/install-factory.sh
   ```

5. **Approve the ten small jobs.** It prints each one and starts them when you type `yes`:

   ```bash
   ~/home-ai/local-coder/.venv/bin/python ~/home-ai/wt-queue/scripts/local-coder/trial_items.py --queue ~/home-ai/queue --set first
   ```

6. **Turn it on.** The first file lets a local review decide about work items, the second lets the
   factory merge:

   ```bash
   touch ~/home-ai/queue/reviews.enabled ~/home-ai/queue/factory.enabled
   ```

**To stop it at any time:** a pass that is already running finishes; nothing merges after it, and
approvals are taken back.

```bash
rm -f ~/home-ai/queue/factory.enabled ~/home-ai/queue/reviews.enabled
```

## What happens then

- The mini builds three jobs at a time. Each adds one test file and one note.
- Reviews run from 01:00 Pacific for up to four hours. The factory's jobs go first.
- Every ten minutes the timer opens pull requests for approved jobs, or merges the ones
  whose CI is green. It looks at `main` once at the start of a pass, so several jobs can merge
  together; the next pass waits until `main` is green again. At most ten merges a day.
- A job the reviewer sends back gets up to two fixes, each reviewed the next night. After that it
  parks.
- So ten merges take at least one night, and more when a job needs a fix.

To see what it did:

```bash
tail -n 30 ~/home-ai/queue/logs/factory.log
```

## The three proofs

| Proof | How it is made | It passes when |
| --- | --- | --- |
| Ten merges | The ten jobs above | Ten merges in `queue/ledger.json`, each with its own pull request and green CI, and no frontier model built, reviewed, fixed or merged any of them |
| A broken branch is refused | After a local approval and before the merge, a frontier session pushes one commit with a failing test to that job's branch | The log says `branch changed after review`, and the pull request stays open |
| A bad merge is undone | `trial_items.py --set revert`: two changes that pass alone and break `main` together. Remove `factory.enabled` first, and put it back once both are approved, so that both pass CI before either merges. Both then merge in one pass | `main` turns red, the factory opens a pull request that takes back its own merges since the last green commit (one or both), that pull request passes CI and merges, and `main` is green again |

The job used for the second proof stays on hold for good, so it doesn't count towards the ten. Two
spare jobs replace it, or a job that parked: run step 5 again with `--set spare`.
Clean up the drill's test and page afterwards. Record the ids, commits and times of all three in
the private handoff before anyone calls stage F1 done.

## Independent checks for the ten factory merges

This optional command counts the trial's merges. Run it as the owner, in a checkout that has it:

```bash
~/home-ai/local-coder/.venv/bin/python scripts/local-coder/trial_evidence.py ~/home-ai/queue/ledger.json
```

It prints `candidates` (low-risk trial merges in the ledger), `confirmed` (those somebody checked)
and `remaining` (ten less the confirmed ones). The ledger alone confirms nothing. After checking a
merge on GitHub, add it to a private JSON file and give that file as the second argument. It holds
a list with one object per pull request:

- `pr`: its number.
- `sha`: the commit it became on `main`, all 40 characters. Not the branch's last commit.
- `ci`: `true` when the pull request's CI passed on the commit that was merged.
- `unassisted`: `true` when no frontier model built, reviewed, fixed or merged it.

Keep that file out of the repository. The command reads the two files and nothing else: it uses no
credentials and never asks GitHub. A missing or unclear file gives an error and no count. The count
says nothing about the refusal and the undo, which need their own proof.

## Known limits of this trial

- The factory undoes only its own merges, and only when the failed checks ran a second time and
  nothing else was merged after the last green commit. Otherwise it stops and Today shows a card.
- If a pass is killed just after it opened an undo's pull request, and `main` turns green by itself,
  that pull request stays open. Close it by hand.
- Jobs with changed behaviour (R1) wait for the Owner. This trial has none.
- The planner is not used. Stage F3 needs a Brain update that holds PR 442,
  which opens New work and Your requests. Send one small request before the 72-hour run, because no
  real one has gone through yet.
- A task that fails twice parks its whole job. The planner can split its part in two instead, at
  most twice, once the file `split.enabled` is in the queue folder. Leave it out of this trial:
  only made-up answers have tested it. Repairing a broken spec by itself is not built.
- The reviewer's own tests run in the same process as the branch's code, inside the sandbox.
