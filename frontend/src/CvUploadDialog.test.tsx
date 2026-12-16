import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { CvUploadDialog } from "./CvUploadDialog";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const file = new File(["synthetic"], "sample.docx");
function open() {
  const saved = vi.fn();
  render(<CvUploadDialog category="Cloud" onClose={vi.fn()} onSaved={saved}/>);
  return saved;
}
function drop(...files: File[]) {
  fireEvent.drop(screen.getByLabelText("CV file"), { dataTransfer: { files } });
}

it("submits the dropped file and the selected category as multipart data", async () => {
  const fetch = vi.fn(async (_url: string, _init: RequestInit) => new Response("{}"));
  vi.stubGlobal("fetch", fetch);
  const saved = open();
  await screen.findByRole('option', { name: 'Cloud' });
  drop(file);
  expect(screen.getByText("Choose another file")).toBeVisible();
  const submit = screen.getByRole("button", {name:"Add CV"});
  expect(submit).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Label"), {target:{value:"Example"}});
  fireEvent.click(submit);
  await waitFor(() => expect(saved).toHaveBeenCalledOnce());
  const [url, init] = fetch.mock.calls[0];
  expect(url).toBe("/api/cvs");
  expect(init.method).toBe("POST");
  const body = init.body as FormData;
  expect(body.get("file")).toBe(file);
  expect(body.get("category")).toBe("Cloud");
});

it("keeps a browsed file and label for retry after an upload error", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(new Response(JSON.stringify({message:"Already in use"}), {status:409})).mockResolvedValueOnce(new Response("{}")));
  const saved = open();
  fireEvent.change(screen.getByLabelText("CV file"), {target:{files:[file]}});
  const input = screen.getByLabelText("Label");
  fireEvent.change(input, {target:{value:"Example"}});
  const submit = screen.getByRole("button", {name:"Add CV"});
  fireEvent.click(submit);
  expect(await screen.findByRole("alert")).toHaveTextContent("Already in use");
  expect(input).toHaveValue("Example");
  fireEvent.change(input, {target:{value:"Updated"}});
  fireEvent.click(submit);
  await waitFor(() => expect(saved).toHaveBeenCalledOnce());
});

it("rejects multiple, wrong-type and oversized drops before upload", async () => {
  open();
  drop(file, file);
  expect(screen.getByRole("alert")).toHaveTextContent("one CV");
  drop(new File(["test"], "sample.pdf"));
  expect(screen.getByRole("alert")).toHaveTextContent("Word document");
  drop(new File([new Uint8Array(5242881)], "large.docx"));
  expect(screen.getByRole("alert")).toHaveTextContent("5 MB");
  drop(file);
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.getByText("Choose another file")).toBeVisible();
});
