---
id: fd7-release-card-items
kind: fix
risk: R1
priority: 30
steps: 60
minutes: 40
data_class: public
replaces: [fd3t-release-card]
depends_on: [fd2-release-card]
allowed_paths:
  - src/control_center/web/src/pages/Updates.tsx
  - src/control_center/web/src/pages/Updates.test.tsx
checks:
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/pages/Updates.tsx').read_text(); assert 'audit:' not in s; assert s.count('items.map(') == 1; assert s.count('Merged by the local factory.') == 2"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/pages/Updates.test.tsx').read_text(); assert s.count('factory_items') >= 4; assert s.count('within(') >= 2"
---
# Updates page: each factory item says how it was reviewed

## Why
`FactoryReviews` in src/control_center/web/src/pages/Updates.tsx lists the items and then prints the review sentences as separate paragraphs below the list. With two items the Owner can't tell which sentence belongs to which item, and two commits of one item give two paragraphs the same React key.

## Do
1. In `FactoryReviews`, delete the second `{items.map((item) => (` block, the one that returns `<p key={`audit:${item.item}`} ...>`. Then replace the whole `<ul className="list">...</ul>` with exactly this:
```tsx
      <ul className="list">
        {items.map((item) => (
          <li key={`${item.item}:${item.commit}`} className="list-row">
            <span className="grow">
              {item.item}
              <br />
              <span className="small muted">
                {item.audited
                  ? "Merged by the local factory. Also audited by Claude."
                  : "Merged by the local factory. Reviewed by the local reviewer only."}
              </span>
            </span>
            <span className="small muted">
              {item.risk} {item.commit.slice(0, 7)}
            </span>
          </li>
        ))}
      </ul>
```
2. In src/control_center/web/src/pages/Updates.test.tsx add `factory_items: [],` right above `...overrides,` in both `deskUpdate` and `nonDeskUpdate`, and import `within` from "@testing-library/react" next to `screen`.
3. Add these three tests at the end of that file, exactly:
```tsx
test("each factory item shows its own risk, commit and review", async () => {
  fakeServer({
    "GET /api/v1/updates": () =>
      overview({
        available: deskUpdate({
          factory_items: [
            { item: "alpha-module", risk: "R0", audited: false, commit: "1".repeat(40) },
            { item: "beta-module", risk: "R1", audited: true, commit: "2".repeat(40) },
          ],
        }),
      }),
  });
  renderPage(<Updates />);

  expect(await screen.findByText("Local factory changes")).toBeInTheDocument();
  const row = (name: string) => screen.getByText(name).closest("li") ?? document.body;
  const alpha = row("alpha-module");
  const beta = row("beta-module");
  expect(within(alpha).getByText("R0 1111111")).toBeInTheDocument();
  expect(within(alpha).getByText(/Reviewed by the local reviewer only\./)).toBeInTheDocument();
  expect(within(alpha).queryByText(/audited by Claude/)).not.toBeInTheDocument();
  expect(within(beta).getByText("R1 2222222")).toBeInTheDocument();
  expect(within(beta).getByText(/Also audited by Claude\./)).toBeInTheDocument();
  expect(within(beta).queryByText(/local reviewer only/)).not.toBeInTheDocument();
});

test("no factory items means no factory heading", async () => {
  fakeServer({ "GET /api/v1/updates": () => overview({ available: deskUpdate() }) });
  renderPage(<Updates />);

  expect(await screen.findByRole("button", { name: "Copy commands" })).toBeInTheDocument();
  expect(screen.queryByText("Local factory changes")).not.toBeInTheDocument();
});

test("a release Brain can install shows its factory items too", async () => {
  fakeServer({
    "GET /api/v1/updates": () =>
      overview({
        available: nonDeskUpdate({
          factory_items: [
            { item: "gamma-module", risk: "R2", audited: false, commit: "3".repeat(40) },
          ],
        }),
      }),
  });
  renderPage(<Updates />);

  expect(await screen.findByText("R2 3333333")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Install" })).toBeInTheDocument();
});
```

## Read only these
- `grep -n "function FactoryReviews" -A28 src/control_center/web/src/pages/Updates.tsx`
- `sed -n 1,55p src/control_center/web/src/pages/Updates.test.tsx`

## Boundaries
The sandbox has no Node, so vitest and tsc can't run here; the review runs them. Copy the blocks above exactly. Edit in place; never rewrite a file you have only partly read. Only the listed paths: don't edit src/control_center/web/src/api/schema.d.ts, it is generated. No network, no new packages, only made-up values.

## Done when
Both checks pass.
