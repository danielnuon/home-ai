---
id: ui4-pull-to-refresh
kind: fix
priority: 4
max_attempts: 2
depends_on: [ui1-keyboard-watch]
allowed_paths:
  - src/control_center/web/src/shell/PullToRefresh.tsx
  - src/control_center/web/src/shell/PullToAsk.tsx
  - src/control_center/web/src/shell/AppShell.tsx
  - src/control_center/web/src/components/patterns.css
  - ARCHITECTURE.md
checks:
  - python -c "import pathlib as p; assert not p.Path('src/control_center/web/src/shell/PullToAsk.tsx').exists(); s=p.Path('src/control_center/web/src/shell/PullToRefresh.tsx').read_text(); [s.index(n) for n in ('export function PullToRefresh','invalidateQueries','Release to refresh','Refreshing')]; assert 'useGuide' not in s; s.index('function listenTouches'); s.index('function mayPull'); s.index('role=\"status\"')"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/shell/AppShell.tsx').read_text(); s.index('<PullToRefresh />'); s.index('from \"./PullToRefresh\"'); assert 'PullToAsk' not in s and 'pull-down to ask' not in s"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/components/patterns.css').read_text(); s.index('.pull-hint .spin'); s.index('@keyframes pull-spin'); assert s.count('{') == s.count('}'); assert 'ull down to ask' not in s"
  - python -c "import pathlib as p; assert 'pull down to ask' not in p.Path('ARCHITECTURE.md').read_text()"
---
# Make pulling down at the top of a page refresh it, as on iOS

## Goal
On a phone, pulling down from the top of a page opens Wayfinder. Danny wants it to refresh the
page, as pull-down does in iOS apps (2026-12-10). Wayfinder keeps its button and the "." key.
An installed web app on iOS has no browser pull-to-refresh, so Brain draws its own: the same
gesture, the hint now reads "Pull to refresh" / "Release to refresh", and letting go refetches
every query on screen, showing "Refreshing…" with a turning arrow until it finishes. The sandbox
has no Node, so write the code exactly as given; Claude runs tsc, eslint and vitest in review.

Read only `src/control_center/web/src/shell/AppShell.tsx` and the lines named below. Do not read
other files.

## Do
1. Delete `src/control_center/web/src/shell/PullToAsk.tsx` (`git rm`).
2. Create `src/control_center/web/src/shell/PullToRefresh.tsx` with exactly this content:

```tsx
/**
 * @file Pull down from the top of any screen to refresh it, as in an iPhone app (decision 238;
 * it used to open Wayfinder, which keeps its button and the "." key).
 *
 * Only on a touch screen, only when the page is already at its top, and never while typing or
 * inside an open sheet, so it never fights a scroll. A hint follows the finger down and says
 * "Release to refresh" once the pull is far enough; letting go there refetches everything on
 * screen, and the hint stays, turning, until the fresh data is in. Screen readers hear
 * "Refreshing…" from a status line; the hint itself is hidden from them.
 */
import { useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { m, useMotionValue, useTransform } from "../design/motion";
import { scroller } from "./scroll";

const PULL_PX = 72;

type TouchHandler = (event: TouchEvent) => void;

/** Listens for the pull on the window; returns the function that stops listening. */
function listenTouches(
  start: TouchHandler,
  move: TouchHandler,
  end: () => void,
  cancel: () => void,
) {
  window.addEventListener("touchstart", start, { passive: true });
  window.addEventListener("touchmove", move, { passive: true });
  window.addEventListener("touchend", end);
  window.addEventListener("touchcancel", cancel);
  return () => {
    window.removeEventListener("touchstart", start);
    window.removeEventListener("touchmove", move);
    window.removeEventListener("touchend", end);
    window.removeEventListener("touchcancel", cancel);
  };
}

/** Whether a touch starting here may begin a pull: not while typing, not inside a sheet. */
function mayPull(event: TouchEvent): boolean {
  if (document.documentElement.hasAttribute("data-keyboard")) return false;
  const target = event.target;
  return !(target instanceof Element && target.closest('[role="dialog"]'));
}

/** The hint at the top edge, and the touch listeners that drive it. */
export function PullToRefresh() {
  const client = useQueryClient();
  const pull = useMotionValue(0);
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const from = useRef<number | null>(null);
  const y = useTransform(pull, [0, PULL_PX], [-40, 12]);
  const opacity = useTransform(pull, [0, PULL_PX / 2, PULL_PX], [0, 0.6, 1]);

  useEffect(() => {
    let refreshing = false;
    const reset = () => {
      from.current = null;
      setReady(false);
      if (!refreshing) pull.set(0);
    };
    const refresh = async () => {
      refreshing = true;
      setBusy(true);
      pull.set(PULL_PX);
      try {
        await client.invalidateQueries();
      } finally {
        refreshing = false;
        setBusy(false);
        pull.set(0);
      }
    };
    const onStart = (event: TouchEvent) => {
      const touch = event.touches[0];
      const atTop = scroller().scrollTop <= 0 && event.touches.length === 1;
      from.current = touch && !refreshing && atTop && mayPull(event) ? touch.clientY : null;
    };
    const onMove = (event: TouchEvent) => {
      const touch = event.touches[0];
      if (from.current === null || !touch) return;
      const distance = Math.max(0, (touch.clientY - from.current) * 0.5);
      if (scroller().scrollTop > 0) return reset();
      pull.set(Math.min(distance, PULL_PX * 1.4));
      setReady(distance >= PULL_PX);
    };
    const onEnd = () => {
      const go = from.current !== null && pull.get() >= PULL_PX;
      reset();
      if (go) void refresh();
    };
    // A cancelled touch only resets; it never refreshes.
    return listenTouches(onStart, onMove, onEnd, reset);
  }, [client, pull]);

  // The status line sits inside the fixed hint: as a child of the page column it would take the
  // column's width and widen the page.
  return (
    <m.div className="pull-hint" style={{ y, opacity }}>
      <RefreshCw size={16} className={busy ? "spin" : undefined} aria-hidden="true" />
      <span aria-hidden="true">
        {busy ? "Refreshing…" : ready ? "Release to refresh" : "Pull to refresh"}
      </span>
      <span className="visually-hidden" role="status">
        {busy ? "Refreshing…" : ""}
      </span>
    </m.div>
  );
}
```

3. In `src/control_center/web/src/shell/AppShell.tsx`:
   - replace `import { PullToAsk } from "./PullToAsk";` with
     `import { PullToRefresh } from "./PullToRefresh";`
   - replace `<PullToAsk />` with `<PullToRefresh />`
   - in the `@file` comment, replace `the pull-down to ask` with `the pull-down to refresh`.

4. In `src/control_center/web/src/components/patterns.css`, directly after the `.pull-hint`
   rule (find it with `grep -n "pull-hint" src/control_center/web/src/components/patterns.css`;
   read only that rule), add:
   ```css
   .pull-hint .spin {
     animation: pull-spin 0.9s linear infinite;
   }

   @keyframes pull-spin {
     to {
       transform: rotate(360deg);
     }
   }

   @media (prefers-reduced-motion: reduce) {
     .pull-hint .spin {
       animation: none;
     }
   }
   ```

5. Update the words that still describe the old gesture:
   - `src/control_center/web/src/components/patterns.css` line 3: `pull down to ask` ->
     `pull down to refresh`; and the comment `/* Pull down to ask */` above `.pull-hint` ->
     `/* Pull down to refresh */`.
   - `ARCHITECTURE.md` (it is at the repository root, next to `src/`; find the line with
     `grep -n "pull down to ask" ARCHITECTURE.md`): `pull down to ask` -> `pull down to refresh`.

## Do not
Change any other line or file. Keep two-space indent, double quotes, semicolons.

## Done when
Every command under `checks` passes.
