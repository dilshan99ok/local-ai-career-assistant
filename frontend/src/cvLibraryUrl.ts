export const CV_CATEGORIES = ["Networking", "Cloud", "Cybersecurity", "IT Support", "Infrastructure and Systems", "Other"] as const;
export type CvLibraryUrlState = { category: string; archived: boolean };

export function readCvLibraryUrl(search: string): CvLibraryUrlState {
  const query = new URLSearchParams(search);
  const category = query.get("category") || "";
  return { category: category === "none" || CV_CATEGORIES.includes(category as typeof CV_CATEGORIES[number]) ? category : "", archived: query.get("archived") === "1" };
}

export function writeCvLibraryUrl(state: CvLibraryUrlState): string {
  const query = new URLSearchParams();
  if (state.category) query.set("category", state.category);
  if (state.archived) query.set("archived", "1");
  return `/cv-library${query.toString() ? `?${query}` : ""}`;
}
