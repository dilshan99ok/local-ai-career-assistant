export type CvLibraryUrlState = { category: string; archived: boolean };

export function readCvLibraryUrl(search: string, categories: string[] = []): CvLibraryUrlState {
  const query = new URLSearchParams(search);
  const category = query.get("category") || "";
  return { category: category === "none" || categories.includes(category) ? category : "", archived: query.get("archived") === "1" };
}

export function writeCvLibraryUrl(state: CvLibraryUrlState, categories: string[] = []): string {
  const query = new URLSearchParams();
  if (state.category === 'none' || categories.includes(state.category)) query.set("category", state.category);
  if (state.archived) query.set("archived", "1");
  return `/cv-library${query.toString() ? `?${query}` : ""}`;
}
