import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { AddJobDialog, requestAddJob } from "./AddJobDialog";

describe("AddJobDialog", () => {
  afterEach(cleanup);
  it("opens as a dialog and returns focus to its opener", () => {
    render(<><button onClick={requestAddJob}>Add job</button><AddJobDialog><input aria-label="Job URL" /></AddJobDialog></>);
    const opener = screen.getByRole("button", { name: "Add job" });
    opener.focus();
    fireEvent.click(opener);
    expect(screen.getByRole("dialog", { name: "Add a job" })).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toHaveFocus();
    fireEvent.click(screen.getByRole("button", { name: "Close add job" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
  });

  it("closes from the backdrop and keeps the page body locked while open", () => {
    render(<AddJobDialog initiallyOpen><p>Input step</p></AddJobDialog>);
    const dialog = screen.getByRole("dialog", { name: "Add a job" });
    expect(document.body.style.overflow).toBe("hidden");
    fireEvent.mouseDown(dialog.parentElement!, { target: dialog.parentElement });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("has exactly one accessible dialog heading", () => {
    render(<AddJobDialog initiallyOpen><p>Input step</p></AddJobDialog>);
    const dialog = screen.getByRole("dialog", { name: "Add a job" });
    expect(dialog.querySelectorAll("h1,h2,h3,h4,h5,h6")).toHaveLength(1);
    expect(screen.getAllByRole("heading")).toHaveLength(1);
  });
});
