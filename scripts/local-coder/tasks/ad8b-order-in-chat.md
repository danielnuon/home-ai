---
id: ad8b-order-in-chat
kind: feature
risk: R1
priority: 30
steps: 60
minutes: 40
data_class: public
depends_on: [ad8a-order-card]
allowed_paths:
  - src/control_center/web/src/pages/chat/Orders.tsx
  - src/control_center/web/src/pages/chat/Orders.test.tsx
  - src/control_center/web/src/pages/chat/Message.tsx
  - src/control_center/web/src/preview/orders.ts
  - src/control_center/web/src/preview/server.ts
  - src/control_center/build.py
  - tests/control_center/test_page_sources.py
checks:
  - python -m pytest -q tests/control_center/test_page_sources.py
  - ruff check src/control_center/build.py tests/control_center/test_page_sources.py
  - ruff format --check src/control_center/build.py tests/control_center/test_page_sources.py
  - grep -q "<Orders " src/control_center/web/src/pages/chat/Message.tsx
  - grep -q "/build-orders" src/control_center/web/src/preview/server.ts
  - grep -q "useBuildOrders" src/control_center/web/src/pages/chat/Orders.tsx
---
# Chat: show Atlas's build cards under the reply that proposed them

## Goal
Node is not installed in your sandbox, so you can't run the web tests. Write carefully; the reviewer runs them.
1. Create src/control_center/web/src/pages/chat/Orders.tsx (new) exporting `Orders({ chat, message }: { chat: ChatThread; message: ChatMessage })`. It calls `useBuildOrders(threadId, newest)`: `threadId` is `chat.thread?.id` when `chat.lead.id` is "atlas", else ""; `newest` is the id of the last message in `chat.messages` with author "lead" that isn't streaming, else "". It shows one `<OrderCard key={order.id} order={order} />` for each order whose `message_id` is `message.id`, in the order given. While loading, on an error (an installed Brain may answer 404 `not_built`) or with none it renders nothing.
2. src/control_center/web/src/pages/chat/Message.tsx: in `Message`, directly before `{settled && (`, add `{!mine && settled && <Orders chat={chat} message={message} />}` and the import. Change nothing else there.
3. The preview: create src/control_center/web/src/preview/orders.ts (new) exporting `buildOrders(thread: ChatThread): S["BuildOrderList"]`, with `S` as src/control_center/web/src/preview/ideas.ts gets it. For a thread whose last message is from the lead and not streaming it gives one `open` card of kind `new` under that message, with made-up text about a page that lists plants to water; otherwise an empty list. In server.ts: GET `/build-orders` looks the thread up with `chat.chatThread(w, "atlas", c.query.get("thread"))`, and POST `/build-orders/:id/send` and `/build-orders/:id/dismiss` answer `NO_CONTENT`. After either one, `buildOrders` gives that card as `sent` or `dismissed` (a Map in orders.ts from order id to state).
4. src/control_center/build.py: remove the hidden entry that owns "/build-orders", and add "/build-orders" to the owned routes of the "/chat" entry. In the page-state test remove its line from `EXPECTED`.

## Tests
Create src/control_center/web/src/pages/chat/Orders.test.tsx with `fakeServer` and `renderPage`:
- Two orders for two replies: each shows only under its own message.
- An order whose `message_id` is another message shows nowhere.
- With the lead "spark" no request for `/build-orders` is made.
- A 404 `not_built` answer shows nothing, and no error text.
- When a newer finished reply is added to `chat.messages`, the cards are fetched again.

## Read only these
- `sed -n '/^export function Message(/,$p' src/control_center/web/src/pages/chat/Message.tsx`
- `sed -n 14,28p src/control_center/web/src/pages/chat/Message.tsx`
- `grep -n 'export' src/control_center/web/src/pages/chat/OrderCard.tsx`
- `grep -n 'useBuildOrders' -A8 src/control_center/web/src/api/queries.ts`
- `sed -n 1,20p src/control_center/web/src/preview/ideas.ts`
- `grep -n '"/chat/:id"\|"/requests\|NO_CONTENT\|from "./ideas"' -A2 src/control_center/web/src/preview/server.ts`
- `grep -n 'build-orders' -B3 -A8 src/control_center/build.py`
- `sed -n '/^        "\/chat"/,/^    ),/p' src/control_center/build.py`
- `sed -n 28,75p tests/control_center/test_page_sources.py`
- `sed -n 1,90p src/control_center/web/src/pages/Chat.test.tsx`

## Boundaries
Only the listed paths. Never edit components.css. Change an existing file only with a short python3 script that inserts, removes or replaces the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
