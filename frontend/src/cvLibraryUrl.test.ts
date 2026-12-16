import { describe, expect, it } from "vitest";
import { readCvLibraryUrl as readUrl, writeCvLibraryUrl as writeUrl } from "./cvLibraryUrl";

const names = ["Cloud", "Networking", "Infrastructure and Systems"];
const readCvLibraryUrl = (search: string) => readUrl(search, names);
const writeCvLibraryUrl = (state: Parameters<typeof writeUrl>[0]) => writeUrl(state, names);

describe("CV Library URL state", () => {
  it("reads a valid category", () => expect(readCvLibraryUrl("?category=Cloud")).toEqual({ category: "Cloud", archived: false }));
  it("reads the uncategorised category", () => expect(readCvLibraryUrl("?category=none").category).toBe("none"));
  it("reads archived", () => expect(readCvLibraryUrl("?archived=1").archived).toBe(true));
  it("ignores an unknown category", () => expect(readCvLibraryUrl("?category=Unknown").category).toBe(""));
  it("ignores an invalid archived value", () => expect(readCvLibraryUrl("?archived=yes").archived).toBe(false));
  it("writes category and archived", () => expect(writeCvLibraryUrl({ category: "Cloud", archived: true })).toBe("/cv-library?category=Cloud&archived=1"));
  it("writes none", () => expect(writeCvLibraryUrl({ category: "none", archived: false })).toBe("/cv-library?category=none"));
  it("writes the clean default path", () => expect(writeCvLibraryUrl({ category: "", archived: false })).toBe("/cv-library"));
  it("does not write unknown values", () => expect(readCvLibraryUrl(new URL(writeCvLibraryUrl({ category: "", archived: true }), "http://test").search).archived).toBe(true));
  it("preserves a valid category on reload", () => expect(readCvLibraryUrl(new URL(writeCvLibraryUrl({ category: "Networking", archived: true }), "http://test").search)).toEqual({ category: "Networking", archived: true }));
  it("preserves none on reload", () => expect(readCvLibraryUrl(new URL(writeCvLibraryUrl({ category: "none", archived: true }), "http://test").search).category).toBe("none"));
  it("handles an empty query", () => expect(readCvLibraryUrl("")).toEqual({ category: "", archived: false }));
  it("handles unrelated query parameters", () => expect(readCvLibraryUrl("?page=2")).toEqual({ category: "", archived: false }));
  it("encodes category values through URLSearchParams", () => expect(writeCvLibraryUrl({ category: "Infrastructure and Systems", archived: false })).toContain("Infrastructure+and+Systems"));
});
