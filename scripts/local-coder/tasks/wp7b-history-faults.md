---
id: wp7b-history-faults
kind: fix
risk: R2
priority: 1
steps: 25
minutes: 20
data_class: public
depends_on: [wp7-failed-jobs]
allowed_paths:
  - scripts/local-coder/github_client.py
  - tests/aiplatform/test_wp5_main_history.py
  - tests/aiplatform/test_wp7_failed_jobs.py
checks:
  - python -m pytest -q tests/aiplatform/test_wp5_main_history.py tests/aiplatform/test_wp7_failed_jobs.py tests/aiplatform/test_factory_github_pr.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/github_client.py tests/aiplatform/test_wp5_main_history.py tests/aiplatform/test_wp7_failed_jobs.py
  - ruff format --check scripts/local-coder/github_client.py tests/aiplatform/test_wp5_main_history.py tests/aiplatform/test_wp7_failed_jobs.py
  - mypy --follow-imports=silent scripts/local-coder/github_client.py
---
# Main's history and the failed jobs: three faults from review

## Goal
In scripts/local-coder/github_client.py:
- `_main_history` leaves out the entry at which the parent line breaks. When that entry is main's own commit, the list is empty and a red main is never seen.
- `_first_parent` refuses a merge commit, although only its first parent counts.
- `failed_jobs` skips an entry of `check_runs` that is not an object, so a broken reply reads as "nothing failed".

Run this script:
```python
from pathlib import Path

path = Path("scripts/local-coder/github_client.py")
text = path.read_text()
old = """            first_parent = self._first_parent(entry)
            if i < len(data) - 1 and first_parent != _sha(data[i + 1].get("sha")):
                return result
            state = self._map_state(self.check_state(sha))
            result.append((sha, first_parent, state))
            if state == "green":
                break
"""
new = """            first_parent = self._first_parent(entry)
            state = self._map_state(self.check_state(sha))
            result.append((sha, first_parent, state))
            if state == "green":
                break
            if i < len(data) - 1 and first_parent != _sha(data[i + 1].get("sha")):
                break
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        if len(parents) == 1 and isinstance(parents[0], dict):
"""
new = """        if isinstance(parents[0], dict):
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        if not isinstance(check_runs, list):
            raise GitHubError(200, "incomplete check runs")
        total_count = data.get("total_count")
        if type(total_count) is not int or total_count is True:
"""
new = """        if not isinstance(check_runs, list) or not all(isinstance(r, dict) for r in check_runs):
            raise GitHubError(200, "incomplete check runs")
        total_count = data.get("total_count")
        if type(total_count) is not int:
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    if not isinstance(run, dict):
        return False
    app = run.get("app")
"""
new = """    app = run.get("app")
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Two tests had the wrong expectation and two could not fail. Run these two scripts:
```python
from pathlib import Path

path = Path("tests/aiplatform/test_wp5_main_history.py")
text = path.read_text()
old = """    # s1's parent = s2 matches data[1].sha, but s2's parent = e != data[2].sha = s3
    # So we stop after s1 (that entry included)
    assert result == [(s1, s2, "red")]
"""
new = """    assert result == [(s1, s2, "red"), (s2, "e" * 40, "red")]


def test_a_break_right_after_main_still_lists_main() -> None:
    \"\"\"Main's own commit is listed even when the next entry is not its parent.\"\"\"
    remote = Remote()
    remote.commits = [_make_commit(BASE, [_make_commit("e" * 40)]), _make_commit(HEAD, [])]
    remote.check_runs[BASE] = _make_run("completed", "failure", BASE)
    assert client(remote)._main_history() == [(BASE, "e" * 40, "red")]


def test_a_merge_commit_follows_its_first_parent() -> None:
    \"\"\"A commit with two parents is read by its first one.\"\"\"
    remote = Remote()
    parents = [_make_commit(HEAD), _make_commit("e" * 40)]
    remote.commits = [_make_commit(BASE, parents), _make_commit(HEAD, [])]
    remote.check_runs[BASE] = _make_run("completed", "failure", BASE)
    remote.check_runs[HEAD] = _make_run("completed", "success", HEAD)
    assert client(remote)._main_history() == [(BASE, HEAD, "red"), (HEAD, "", "green")]
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        _make_commit(s3, [_make_commit(s4)]),
    ]
    remote.check_runs[s1] = _make_run("completed", "failure", s1)
    remote.check_runs[s2] = _make_run("completed", "failure", s2)
    remote.check_runs[s3] = _make_run("completed", "success", s3)
    gh = client(remote)
    result = gh._main_history()
    assert len(result) == 3
"""
new = """        _make_commit(s3, [_make_commit(s4)]),
        _make_commit(s4, []),
    ]
    remote.check_runs[s1] = _make_run("completed", "failure", s1)
    remote.check_runs[s2] = _make_run("completed", "failure", s2)
    remote.check_runs[s3] = _make_run("completed", "success", s3)
    remote.check_runs[s4] = _make_run("completed", "success", s4)
    gh = client(remote)
    result = gh._main_history()
    assert len(result) == 3
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    factory = {s4}
    result = mw.response(history, s1, factory)
    # Two reds, head is red -> window non-empty -> revert_plan called
    assert result == ("pause", ())
"""
new = """    assert mw.response(history, s1, {s1, s2}) == ("propose", (s1, s2))
    assert mw.response(history, s1, {s4}) == ("pause", ())
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

```python
from pathlib import Path

path = Path("tests/aiplatform/test_wp7_failed_jobs.py")
text = path.read_text()
old = """def test_check_runs_holding_string_raises() -> None:
    \"\"\"check_runs holding a string raises.\"\"\"
"""
new = """def test_check_runs_holding_string_raises() -> None:
    \"\"\"One entry that is not an object raises, so it never reads as no failure.\"\"\"
    gh, _transport = _make_github([(200, {"check_runs": ["test"], "total_count": 1})])
    with pytest.raises(GitHubError, match="incomplete check runs"):
        gh.failed_jobs("a" * 40)


def test_check_runs_being_a_string_raises() -> None:
    \"\"\"check_runs being a string raises.\"\"\"
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## Read only these
- `sed -n '/    def _main_history(/,/    def _map_state(/p' scripts/local-coder/github_client.py`

## Boundaries
Only the listed paths. This file is protected: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
