---
id: mv2-video-length
kind: fix
risk: R1
priority: 62
steps: 50
minutes: 35
data_class: public
depends_on: [mv1-select-video-probe]
allowed_paths:
  - scripts/hardware-acceptance/video_probe.py
  - tests/aiplatform/test_mv2_video_length.py
checks:
  - python -m pytest -q tests/aiplatform/test_mv2_video_length.py tests/aiplatform/test_mv0_video_qualification.py tests/aiplatform/test_mv1_select_video_probe.py
  - ruff check scripts/hardware-acceptance/video_probe.py tests/aiplatform/test_mv2_video_length.py
  - ruff format --check scripts/hardware-acceptance/video_probe.py tests/aiplatform/test_mv2_video_length.py
  - mypy --follow-imports=silent scripts/hardware-acceptance/video_probe.py
  - pydoclint scripts/hardware-acceptance/video_probe.py
---
# Video check: hold clips to the agreed length

## Why
A model qualifies with a 5-second clip at 720p, or a 3-second clip at 480p as the fallback. `qualifies` in scripts/hardware-acceptance/video_probe.py accepts any whole number of seconds, even 0 and -1. A 1-second 720p clip renders faster, so `choose` picks it over a real 5-second one. `choose` also accepts a model name of only spaces.

## Do
1. In `qualifies`, replace the two lines of the `height` check with these three. Add no other `return`: ruff allows six.
```
    shortest = {720: 5, 480: 3}.get(height)
    if shortest is None or not shortest <= seconds <= 5:
        return False
```
2. In its docstring replace the line `- exact int duration (seconds)` with `- an int duration: exactly 5 seconds at 720, 3 to 5 seconds at 480`, and the text of the `seconds` argument with `Clip length in seconds; an int, 5 at height 720 or 3 to 5 at height 480.`
3. In `choose`, skip the sample when `model.strip()` is empty.
Change nothing else.

## Tests
Create tests/aiplatform/test_mv2_video_length.py. Import the module as tests/aiplatform/test_mv1_select_video_probe.py does.
- Parametrized over (seconds, height, expected), everything else good: 720 with 5 is True; 720 with -1, 0, 1, 4 and 6 is False; 480 with 3, 4 and 5 is True; 480 with 0, 2 and 6 is False.
- `choose` with a 1-second 720p clip of 1.0 s wall time and a 5-second 720p clip of 9000.0 s returns the 5-second one.
- `choose` with only a sample of model "  " returns None.
- `choose` with a slower and then a faster 480p sample, and in the other order, returns the faster one both times.

## Read only these
- `cat scripts/hardware-acceptance/video_probe.py`
- `sed -n 1,35p tests/aiplatform/test_mv1_select_video_probe.py`

## Boundaries
Edit the source file in place; never rewrite a file you have only partly read. Only the listed paths. Do not change the existing tests: they must still pass. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
