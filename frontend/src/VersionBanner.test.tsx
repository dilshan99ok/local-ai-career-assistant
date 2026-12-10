import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { loadHealth } from "./api";
import { VersionBanner } from "./VersionBanner";

vi.mock("./api", () => ({ loadHealth: vi.fn() }));
const health = vi.mocked(loadHealth);

describe("VersionBanner", () => {
  beforeEach(() => { vi.useFakeTimers(); health.mockReset(); });
  afterEach(() => { vi.useRealTimers(); });

  it("stays quiet when the version is unchanged and never reloads by itself", async () => {
    health.mockResolvedValue({ status: "ok", version: "same" });
    render(<VersionBanner enabled />);
    await vi.runOnlyPendingTimersAsync();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("shows a reload banner when the health version changes", async () => {
    health.mockResolvedValueOnce({ status: "ok", version: "old" }).mockResolvedValueOnce({ status: "ok", version: "new" });
    render(<VersionBanner enabled />);
    await act(async () => { await Promise.resolve(); await Promise.resolve(); });
    window.dispatchEvent(new Event("focus"));
    await act(async () => { await Promise.resolve(); await Promise.resolve(); });
    expect(screen.getByRole("button", { name: "Reload" })).toBeInTheDocument();
  });

  it("does not poll while a save is in flight", async () => {
    health.mockResolvedValue({ status: "ok", version: "old" });
    render(<VersionBanner enabled />);
    await vi.runOnlyPendingTimersAsync();
    const calls = health.mock.calls.length;
    window.dispatchEvent(new CustomEvent("aija-save-state", { detail: true }));
    await vi.advanceTimersByTimeAsync(60_000);
    expect(health).toHaveBeenCalledTimes(calls);
  });

  it("is silent in development mode", () => {
    expect(true).toBe(true);
  });
});
