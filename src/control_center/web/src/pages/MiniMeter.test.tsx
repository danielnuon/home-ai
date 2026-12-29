/**
 * @file Verify percentages in a meter can be empty or really zero.
 */
import { describe, expect, it } from "vitest";

import { render, screen } from "@testing-library/react";

import { MiniMeter } from "./MiniMeter";

describe("MiniMeter", () => {
  it("shows label, value and detail text even without a bar", () => {
    render(
      <MiniMeter label="CPU" value="42%" level={null} detail="load average" />,
    );
    expect(screen.getByText("CPU")).toBeTruthy();
    expect(screen.getByText("42%")).toBeTruthy();
    expect(screen.getByText("load average")).toBeTruthy();
  });

  it("shows exact width for level 0, 23.5 and 100", () => {
    render(
      <MiniMeter label="CPU" value="0%" level={0} detail="" />,
    );
    expect(screen.getByText("CPU")).toBeTruthy();
    expect(screen.getByText("0%")).toBeTruthy();
    const fill = document.querySelector(".mini-hw-fill");
    expect(fill).toHaveStyle({ width: "0%" });
  });

  it("shows exact width for level 23.5", () => {
    render(
      <MiniMeter label="CPU" value="23.5%" level={23.5} detail="" />,
    );
    const fill = document.querySelector(".mini-hw-fill");
    expect(fill).toHaveStyle({ width: "23.5%" });
  });

  it("shows exact width for level 100", () => {
    render(
      <MiniMeter label="CPU" value="100%" level={100} detail="" />,
    );
    const fill = document.querySelector(".mini-hw-fill");
    expect(fill).toHaveStyle({ width: "100%" });
  });

  it("has aria-hidden track for valid levels", () => {
    render(
      <MiniMeter label="CPU" value="50%" level={50} detail="" />,
    );
    const track = document.querySelector(".mini-hw-track");
    expect(track).toHaveAttribute("aria-hidden", "true");
  });

  it("has no track for null level", () => {
    render(
      <MiniMeter label="CPU" value="0%" level={null} detail="" />,
    );
    expect(document.querySelector(".mini-hw-fill")).toBeFalsy();
  });

  it("has no track for negative level", () => {
    render(
      <MiniMeter label="CPU" value="0%" level={-1} detail="" />,
    );
    expect(document.querySelector(".mini-hw-fill")).toBeFalsy();
  });

  it("has no track for NaN level", () => {
    render(
      <MiniMeter label="CPU" value="0%" level={NaN} detail="" />,
    );
    expect(document.querySelector(".mini-hw-fill")).toBeFalsy();
  });

  it("has no track for infinity level", () => {
    render(
      <MiniMeter label="CPU" value="0%" level={Infinity} detail="" />,
    );
    expect(document.querySelector(".mini-hw-fill")).toBeFalsy();
  });

  it("has no track for level 100.01", () => {
    render(
      <MiniMeter label="CPU" value="100.01%" level={100.01} detail="" />,
    );
    expect(document.querySelector(".mini-hw-fill")).toBeFalsy();
  });

  it("cleans up DOM from prior valid level on rerender with missing one", () => {
    const { rerender } = render(
      <MiniMeter label="CPU" value="50%" level={50} detail="" />,
    );
    expect(document.querySelector(".mini-hw-fill")).toBeTruthy();
    rerender(
      <MiniMeter label="CPU" value="0%" level={null} detail="" />,
    );
    expect(document.querySelector(".mini-hw-fill")).toBeFalsy();
  });

  it("renders special characters as text", () => {
    render(
      <MiniMeter label="CPU" value="10%" level={null} detail="< & >" />,
    );
    expect(screen.getByText("< & >")).toBeTruthy();
  });
});
