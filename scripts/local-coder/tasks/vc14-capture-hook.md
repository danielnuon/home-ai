---
id: vc14-capture-hook
kind: fix
risk: R1
priority: 11
steps: 50
minutes: 30
data_class: public
depends_on: [vc12-capture-class-picker]
allowed_paths:
  - src/control_center/web/src/pages/Capture.tsx
  - src/control_center/web/src/pages/Capture.test.tsx
checks:
  - grep -q "function useDestination" src/control_center/web/src/pages/Capture.tsx
  - grep -q "a public destination alone offers only Public" src/control_center/web/src/pages/Capture.test.tsx
  - "! grep -q classSelect2 src/control_center/web/src/pages/Capture.test.tsx"
---
# Capture page: move the area choice into a hook, and split one test

## Findings
- ESLint refuses `CaptureForm`: 63 lines, the limit is 60.
- `"only classes with a destination are offered"` fails: it renders the page twice, so the second lookup still finds the first page.

## Goal
1. **Capture.tsx:** above `CaptureForm` add `function useDestination(areas: NonNullable<AreasOverview["destinations"]>)` with a one-line `/** ... */` comment. Move into it, unchanged: `classes`, the `cls` and `area` state, `options`, `handleClassChange` and `valid`. It returns `{ classes, cls, area, options, valid, setArea, changeClass }`, where `changeClass` is the old `handleClassChange`. `CaptureForm` starts with `const { classes, cls, area, options, valid, setArea, changeClass } = useDestination(areas);`. The page behaves as before.
2. **Capture.test.tsx:** end `"only classes with a destination are offered"` after its internal half. Make the public half a new test, `"a public destination alone offers only Public"`, with its own `fakeServer` and `renderPage`: the Class options are exactly `["public"]` and the Area picker has the value `side-projects`.
3. Format as Prettier would at a width of 100: what fits on one line stays on one line.
Change no words on screen. Node is not installed in your sandbox; the reviewer runs the web checks.

## Read only these
- `sed -n '/^function CaptureForm/,$p' src/control_center/web/src/pages/Capture.tsx`
- `sed -n 1,25p src/control_center/web/src/pages/Capture.tsx`
- `sed -n '/only classes with a destination/,$p' src/control_center/web/src/pages/Capture.test.tsx`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
