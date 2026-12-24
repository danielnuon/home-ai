---
id: ad8a-order-card
kind: feature
risk: R1
priority: 30
steps: 80
minutes: 50
data_class: public
depends_on: [ad7b-order-routes]
allowed_paths:
  - src/control_center/web/src/api/types.ts
  - src/control_center/web/src/api/queries.ts
  - src/control_center/web/src/pages/chat/OrderCard.tsx
  - src/control_center/web/src/pages/chat/OrderCard.test.tsx
  - src/control_center/web/src/pages/chat/order.css
checks:
  - grep -q "useBuildOrders" src/control_center/web/src/api/queries.ts
  - grep -q "BuildOrderCard" src/control_center/web/src/api/types.ts
  - grep -q "Nothing starts until you send it" src/control_center/web/src/pages/chat/OrderCard.tsx
  - grep -q "Check that this is what you asked for" src/control_center/web/src/pages/chat/OrderCard.tsx
  - grep -q "digest" src/control_center/web/src/pages/chat/OrderCard.test.tsx
  - grep -q "order-steps" src/control_center/web/src/pages/chat/order.css
---
# Chat: the card for build work Atlas proposes

## Goal
The Owner approved a picture of this card. Node is not installed in your sandbox, so you can't run the web tests. Write carefully; the reviewer runs them and compares the card with the picture.
1. src/control_center/web/src/api/types.ts: export `BuildOrderCard` and `BuildOrderList` as `RequestRow` is. src/control_center/web/src/api/queries.ts, after `useRequest`: `useBuildOrders(threadId: string, newest: string)` with key `["build-orders", threadId, newest]`, path `/build-orders?thread=` plus the encoded thread id, enabled only when `threadId` isn't "", and `keep` true. `newest` is the id of the chat's newest finished reply, so that a new reply reads the cards again; say so in its comment.
2. Create src/control_center/web/src/pages/chat/OrderCard.tsx (new). It exports `OrderCard({ order }: { order: BuildOrderCard })`, a `<section className="card stack order-card">` with `aria-label` "Build request". The first line is `row small muted`: the `Hammer` icon (size 14, aria-hidden) and the words below. Then the title in `<p className="row-title">`. By state:
   - `open`: the words are "New work for the build agents", or "Stop this work" for kind `stop`. Then `text` in `<p className="plain-text">`. When `outside`, `<p className="status-attention small">` with "▲ Atlas had read web pages or mail in this chat. Check that this is what you asked for." Then a `div` of class `order-two` with **Send** (`btn primary`) and **Not now** (`btn`), and `muted small`: "Nothing starts until you send it. Claude or Codex checks the result before it's merged.", or for a stop "Nothing stops until you send it."
   - `sent`, kind `new`: the words are "Sent to the build agents", then `<Sent item={order.item} />` from step 4.
   - `sent`, kind `stop`: the words are "Asked to stop", and a link to `ideaLink(order.item)` with the words "See the request".
   - `dismissed`: "Not sent", and no buttons. `lapsed`: "Not sent", and `muted small` "This card is more than 7 days old. Ask Atlas again if you still want it."
3. Send posts `{ digest: order.digest }` to `/build-orders/<id>/send`; Not now posts to `/build-orders/<id>/dismiss`. Encode the id. Use one `useAction<true>({ refresh: ["build-orders", "local-queue"] })` with `send(...).then(() => true as const)`, as `Cancel` in ideas/Follow.tsx does. Both buttons are disabled while it runs. After a refusal the card stays as it was, and useAction shows the reason.
4. `Sent({ item })`, private, finds the row with that id in `useRequests().data?.requests`.
   - No row: `muted small` "Sent. The queue picks it up at its next check." and nothing else.
   - `parked`: "▲ Stopped." and the row's note. `cancelled`: "Cancelled." Both with `role="status"`.
   - Otherwise an `<ol className="order-steps" aria-label="Where this work is">` with five steps: "You sent it", "You approve what it must do", "The agents build it", "Claude or Codex checks it", "Merged". The present one is index 1 for `planning` and `wait_owner`, 2 for `building`, 3 for `review`; for `merged` all five are done. Each `li` has `data-s` of `done`, `now` or `next`, a `<span className="order-dot" aria-hidden="true">` holding `<Check size={11} />` when done, and the words; a done one adds `<span className="visually-hidden">, done</span>`; the present one has `aria-current="step"` and, when the row has a note, the note under it in `muted small`.
   - Under every row that was found: a `Link` to `ideaLink(item)`, class `btn`, or `btn primary` for `wait_owner`. Its words are "Check what it must do" for `wait_owner`, else "See the job".
   - While `isOver(row.state)` is false: `<HoldButton label="Stop this" ... />`, which posts to `/requests/<item>/cancel` with the same kind of action. Afterwards it is replaced by `muted small` "Asked to stop. The queue stops at its next check."
5. Title, text and notes are plain text in JSX: no Markdown, no `dangerouslySetInnerHTML`, no links made from them.
6. Create src/control_center/web/src/pages/chat/order.css (new), imported by OrderCard.tsx, with these rules only. The card fills the width of its parent: give it no max-width and no side margin.
```
.order-card {
  --gap: var(--space-3);
}

.order-card p {
  margin: 0;
  overflow-wrap: anywhere;
}

.order-two {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-2);
}

.order-steps {
  display: grid;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.order-steps li {
  display: grid;
  grid-template-columns: 16px 1fr;
  gap: var(--space-2);
  align-items: center;
  color: var(--muted);
}

.order-steps li[data-s="now"] {
  color: var(--text);
  font-weight: 500;
}

.order-dot {
  display: grid;
  place-items: center;
  width: 16px;
  height: 16px;
  border: 2px solid var(--line-strong);
  border-radius: 50%;
  corner-shape: round;
}

.order-steps li[data-s="done"] .order-dot {
  border-color: var(--accent-text);
  background: var(--accent-text);
  color: var(--on-accent);
}

.order-steps li[data-s="now"] .order-dot {
  border-width: 5px;
  border-color: var(--accent-text);
}
```

## Tests
Create src/control_center/web/src/pages/chat/OrderCard.test.tsx with `fakeServer` and `renderPage` from src/test/render.tsx:
- An open card shows the whole text, and nothing was sent. Send makes one POST to the right path with exactly the card's digest; Not now makes one POST to dismiss.
- `outside` true shows the warning; false doesn't.
- A 409 answer with a reason shows the reason, and Send is still there.
- `text` with `[x](https://example.com)` and `<b>` shows as those exact characters, with no link.
- A sent card: no row gives the "picks it up" words and no button; `wait_owner` links to `/idea-chats/atlas-1` as "Check what it must do"; `building` has "The agents build it" as the current step; `merged` has no "Stop this"; `parked` shows its note.
- Dismissed and lapsed cards have no buttons. A `stop` card says "Nothing stops until you send it."

## Read only these
- `sed -n 80,125p src/control_center/web/src/pages/ideas/Follow.tsx`
- `grep -n 'isOver\|ideaLink' src/control_center/web/src/pages/ideas/words.ts`
- `sed -n 17,28p src/control_center/web/src/components/HoldButton.tsx`
- `sed -n 112,125p src/control_center/web/src/api/queries.ts`
- `grep -n 'Request' src/control_center/web/src/api/types.ts`
- `sed -n 1,75p src/control_center/web/src/test/render.tsx`
- `cat src/control_center/contract/build_orders.py`

## Boundaries
Only the listed paths. Never edit components.css or Message.tsx: another task changes the chat's width there. Change an existing file only with a short python3 script that inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. This is where the Owner's tap is read: an independent reviewer reads every line.

## Done when
All checks pass.
