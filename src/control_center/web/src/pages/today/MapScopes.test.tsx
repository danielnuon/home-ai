/**
 * @file MapScopes: BuildMap scope toggle between full and first version.
 */
import { screen, fireEvent, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";

import type { BuildProgress } from "../../api/types";
import { renderPage } from "../../test/render";
import { BuildMap } from "./BuildMap";

const common = { group: "Core", detail: "Detail", evidence: "Evidence", activity: "" };

const roadmap: NonNullable<BuildProgress["roadmap"]> = {
  version: 1,
  reported: null,
  milestones: [
    { id: "m1", title: "First milestone", scope: "first", state: "done", ...common },
    { id: "m2", title: "Second milestone", scope: "full", state: "waiting", ...common },
  ],
};

test("BuildMap First version switches scope and updates 50% to 100%", async () => {
  renderPage(<BuildMap roadmap={roadmap} />);
  expect(screen.getByText(/Plan only/)).toBeInTheDocument();
  expect(screen.getByText(/50%/)).toBeInTheDocument();
  fireEvent.click(screen.getByText("First version"));
  await screen.findByText("100%");
  await waitFor(() => {
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuemax", "1");
  });
});
