/**
 * @file The floating Wayfinder button asks about the page, and a sheet's own Wayfinder button asks
 * about that sheet for that one question (decision 189).
 */
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, test } from "vitest";
import { Sheet } from "../components/Sheet";
import { fakeServer, renderPage } from "../test/render";
import { ChatWayfinder, GuideProvider, useGuideContext, WayfinderButton } from "./Guide";

function answer(question: string, context: string | null) {
  return {
    id: `GA-${question.length}`,
    question,
    page: "/rental",
    answer: context ? `About ${context}: here.` : "Here.",
    sources: [],
  };
}

function Page() {
  const [open, setOpen] = useState(false);
  useGuideContext("Rental");
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>
        Open lease
      </button>
      <Sheet open={open} title="Unit B lease" onClose={() => setOpen(false)}>
        <p>Ends in March.</p>
      </Sheet>
      <WayfinderButton />
    </>
  );
}

function setup() {
  const sent = fakeServer({
    "POST /api/v1/guide/ask": (request) => {
      const body = request.body as { question: string; context: string | null };
      return answer(body.question, body.context);
    },
  });
  renderPage(
    <GuideProvider>
      <Page />
    </GuideProvider>,
    "/rental",
  );
  return sent;
}

test("the floating button asks Wayfinder about the page on screen", async () => {
  const sent = setup();

  await userEvent.click(screen.getByRole("button", { name: "Ask Wayfinder" }));
  const panel = await screen.findByRole("dialog", { name: "Ask Wayfinder" });
  expect(within(panel).getByText(/About Rental\./)).toBeInTheDocument();
  await userEvent.click(within(panel).getByRole("button", { name: "How do I use this page?" }));

  expect(await within(panel).findByText("About Rental: here.")).toBeInTheDocument();
  expect(sent.find((r) => r.path === "/api/v1/guide/ask")?.body).toEqual({
    question: "How do I use this page?",
    page: "/rental",
    context: "Rental",
  });
});

test("a sheet's Wayfinder button asks about that sheet, and only for that opening", async () => {
  const sent = setup();

  await userEvent.click(screen.getByRole("button", { name: "Open lease" }));
  const sheet = await screen.findByRole("dialog", { name: "Unit B lease" });
  await userEvent.click(
    within(sheet).getByRole("button", { name: "Ask Wayfinder about Unit B lease" }),
  );
  const panel = await screen.findByRole("dialog", { name: "Ask Wayfinder" });
  expect(within(panel).getByText(/About Unit B lease\./)).toBeInTheDocument();
  expect(
    within(panel).queryByRole("button", { name: /Ask Wayfinder about/ }),
  ).not.toBeInTheDocument();
  await userEvent.click(within(panel).getByRole("button", { name: "Who handles this?" }));
  expect(await within(panel).findByText("About Unit B lease: here.")).toBeInTheDocument();
  expect(sent.find((r) => r.path === "/api/v1/guide/ask")?.body).toMatchObject({
    context: "Unit B lease",
  });

  await userEvent.click(within(panel).getByRole("button", { name: "Close" }));
  await userEvent.keyboard("{Escape}");
  await userEvent.click(screen.getByRole("button", { name: "Ask Wayfinder" }));
  const again = await screen.findByRole("dialog", { name: "Ask Wayfinder" });
  expect(within(again).getByText(/About Rental\./)).toBeInTheDocument();
});

const FACTS = {
  page: "/rental",
  name: "Rental",
  status: "partial",
  about: "Leases and rent.",
  missing: "Not built yet: the rent roll.",
  can: ["Open a lease to read it."],
  waits: "2 leases wait for you.",
  can_ask: false,
};

test("the panel opens with what is true about the page, also when no question can be asked", async () => {
  const sent = fakeServer({ "GET /api/v1/guide/page": () => FACTS });
  renderPage(
    <GuideProvider>
      <Page />
    </GuideProvider>,
    "/rental",
  );
  expect(sent.some((r) => r.path === "/api/v1/guide/page")).toBe(false);

  await userEvent.click(screen.getByRole("button", { name: "Ask Wayfinder" }));
  const facts = await screen.findByRole("region", { name: "About Rental" });
  for (const words of [
    "Partly built",
    FACTS.about,
    FACTS.missing,
    FACTS.waits,
    "Open a lease to read it.",
  ])
    expect(within(facts).getByText(words)).toBeInTheDocument();
  expect(sent.find((r) => r.path === "/api/v1/guide/page")?.query.get("path")).toBe("/rental");
  expect(screen.queryByRole("textbox", { name: "Your question" })).not.toBeInTheDocument();
});

test("the button in an open chat's header opens the same panel", async () => {
  fakeServer({});
  renderPage(
    <GuideProvider>
      <ChatWayfinder />
    </GuideProvider>,
    "/chat",
  );
  await userEvent.click(screen.getByRole("button", { name: "Ask Wayfinder" }));
  expect(await screen.findByRole("dialog", { name: "Ask Wayfinder" })).toBeInTheDocument();
});
