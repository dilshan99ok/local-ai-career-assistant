import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { VersionBanner } from "./VersionBanner";

vi.mock("./api", () => ({ loadHealth: vi.fn().mockResolvedValue({ status: "ok", version: "test" }) }));

describe("VersionBanner", () => {
  it("stays quiet when the running version has not changed", async () => {
    render(<VersionBanner />);
    await Promise.resolve();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("does not render the stale banner during Vite development", () => {
    render(<VersionBanner />);
    expect(screen.queryByRole("button", { name: "Reload" })).toBeNull();
  });
});
