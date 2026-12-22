---
id: vc12-capture-class-picker
kind: fix
risk: R1
priority: 11
steps: 70
minutes: 40
data_class: public
depends_on: [vc10-valid-selection]
allowed_paths:
  - src/control_center/web/src/pages/Capture.tsx
  - src/control_center/web/src/pages/Capture.test.tsx
checks:
  - grep -q "The vault has no areas yet" src/control_center/web/src/pages/Capture.tsx
  - grep -q "only classes with a destination are offered" src/control_center/web/src/pages/Capture.test.tsx
  - "! grep -q 'No areas match' src/control_center/web/src/pages/Capture.tsx"
---
# Capture: offer only classes that have a destination, and fix the page's tests

## Findings
- In `CaptureForm` both pickers disappear when no destination has the chosen class. The Owner who picks "Public" on a vault with only internal destinations can't switch back without losing the text. The real vault has no public captures folder, so this would happen every time.
- Six tests in Capture.test.tsx fail. The shared `overview` has no `destinations`, one test looks for `Class` before the page has loaded, and another does the same with `Text`.
- TypeScript refuses `.value` on `HTMLElement`, and Prettier refuses the format of Capture.tsx.

## Goal
1. **Capture.tsx, `AreaAndClass`:** take a `classes: CaptureClass[]` prop and render one `<option>` per entry, in that order, labelled "Internal" or "Public".
2. **Capture.tsx, `CaptureForm`:**
   - `const classes = (["internal", "public"] as const).filter((c) => areas.some((a) => a.cls === c));`
   - The first class shown is `classes[0] ?? "internal"`, and the first area is the first one of that class.
   - When `areas.length === 0`, show `<p className="list empty">The vault has no areas yet.</p>` in place of the pickers. Otherwise always show `AreaAndClass`. Remove the "No areas match the selected class." paragraph.
   - Keep `valid`, the early return in `submit` and the disabled Save button as they are.
3. **Format:** as Prettier would at a width of 100. A JSX tag or call that fits on one line stays on one line. A longer JSX tag has one prop per line. The last line of `Capture` is too long today: break it.
4. **Capture.test.tsx, shared data:** give `overview` the destinations home-yard (Home and yard, internal), vehicles (Vehicles, internal) and side-projects (Side projects, public). In the later tests, replace each repeated copy of those same destinations with `{ ...overview, areas: [] }`.
5. **Capture.test.tsx, existing tests:**
   - `"submitting sends the exact JSON body"`: drop the line that chooses "public", and expect `cls: "internal"`.
   - `"destinations home-yard internal, ..."`: rename it `"a public capture goes to a public area"`. Its first lookup is `await screen.findByLabelText("Class")`.
   - `"a fresh vault with areas empty ..."`: its first lookup is `await screen.findByLabelText("Text")`.
   - `"changing class switches to an eligible area ..."`: use `await screen.findByLabelText<HTMLSelectElement>("Area")` and check it with `toHaveValue(...)`.
   - Delete `"vehicles/internal exact body"`: the fixed JSON body test covers it.
6. **Capture.test.tsx, new test** `"only classes with a destination are offered"`: with home-yard (internal) as the only destination, the Class options are exactly `["internal"]` and Save is enabled once there is text. With side-projects (public) as the only one, they are exactly `["public"]` and the Area picker has the value `side-projects`.

Node is not installed in your sandbox, so you cannot run the web tests. Write carefully; the reviewer runs them.

## Read only these
- `cat src/control_center/web/src/pages/Capture.tsx`
- `cat src/control_center/web/src/pages/Capture.test.tsx`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
