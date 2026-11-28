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
import { GuideProvider, useGuideContext, WayfinderButton } from "./Guide";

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
  await userEvent.click(within(panel).getByRole("button", { name: "What is this page for?" }));

  expect(await within(panel).findByText("About Rental: here.")).toBeInTheDocument();
  expect(sent.find((r) => r.path === "/api/v1/guide/ask")?.body).toEqual({
    question: "What is this page for?",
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
