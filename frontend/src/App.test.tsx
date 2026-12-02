import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const snapshot = {
  state: "ready",
  job: {
    id: 1,
    title: "Support Engineer",
    company: "Example Health",
    location: "Melbourne, VIC",
    application_status: "Applied",
  },
  recommended_cv: {
    id: 7,
    name: "Support CV",
    target_domain: "IT Support",
    source_type: "DOCX",
    source_filename: "support.docx",
    explanation: "This CV contains the strongest verified support evidence.",
  },
  evidence_measure: {
    label: "Required criteria demonstrated",
    value: 50,
    numerator: 1,
    denominator: 2,
    available: true,
    note: "Saved criterion evidence; this is not a hiring prediction.",
  },
  keyword_measure: {
    label: "Skill coverage · term detection",
    value: 50,
    numerator: 1,
    denominator: 2,
    available: true,
    note: "Deterministic term coverage; it does not demonstrate experience.",
  },
  sections: [
    { name: "Profile", items: [{ type: "Detail", text: "Support-focused engineer." }] },
  ],
  warnings: [],
  review_saved_at: "2026-01-02 09:00:00",
};

afterEach(() => vi.restoreAllMocks());

describe("read-only studio", () => {
  it("shows a loading state and then the saved job, separate measures, and CV sections", async () => {
    let resolveRequest: (value: Response) => void = () => undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn(
        () =>
          new Promise<Response>((resolve) => {
            resolveRequest = resolve;
          }),
      ),
    );

    render(<App />);
    expect(screen.getByText("Loading saved review")).toBeInTheDocument();

    resolveRequest(new Response(JSON.stringify(snapshot), { status: 200 }));

    expect(await screen.findByRole("heading", { name: "Support Engineer" })).toBeInTheDocument();
    expect(screen.getByText("Required criteria demonstrated")).toBeInTheDocument();
    expect(screen.getByText("Skill coverage · term detection")).toBeInTheDocument();
    expect(screen.getByText("Support-focused engineer.")).toBeInTheDocument();
    expect(screen.getByText("No edits are available in this foundation release.")).toBeInTheDocument();
  });
});
