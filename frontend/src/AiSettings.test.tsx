import {cleanup, fireEvent, render, screen} from "@testing-library/react";
import {afterEach, expect, it, vi} from "vitest";
import {AiSettings} from "./AiSettings";

afterEach(()=>{cleanup();vi.unstubAllGlobals();});
const config = {has_key:false, enabled:false, model:"one", models:{one:"First",two:"Second"}};
const saved = {...config, source:"Windows",has_key:true,enabled:true,model:"two"};
function setup(...results:Response[]) {
  const fetch = vi.fn(async () => results.shift());
  vi.stubGlobal("fetch",fetch);
  render(<AiSettings/>);
  return fetch;
}
function response(data:object,status=200) { return new Response(JSON.stringify(data),{status}); }

it("tests a selected model before saving and clears the password on save",async()=>{
  const calls = setup(response(config),response({ok:true}),response(saved));
  const key = await screen.findByLabelText("API key");
  expect(screen.getByText("Test connection")).toBeDisabled();
  fireEvent.change(key,{target:{value:"synthetic-key"}});
  fireEvent.change(screen.getByRole("combobox"),{target:{value:"two"}});
  fireEvent.click(screen.getByText("Test connection"));
  expect(await screen.findByText(/Connection successful/)).toBeVisible();
  expect(calls).toHaveBeenNthCalledWith(2,"/api/ai-settings/test",expect.objectContaining({body:JSON.stringify({model:"two",key:"synthetic-key"})}));
  fireEvent.click(screen.getByText("Save settings"));
  expect(await screen.findByText("Configured")).toBeVisible();
  expect(key).toHaveValue("");
});

it("keeps the saved model usable after a rejected connection test",async()=>{
  setup(response(saved),response({detail:"Key rejected."},400));
  fireEvent.click(await screen.findByText("Test connection"));
  expect(await screen.findByRole("alert")).toHaveTextContent("Key rejected.");
  expect(screen.getByRole("combobox")).toHaveValue("two");
  expect(screen.getByText("Test connection")).toBeEnabled();
});

it("requires confirmation before removing a saved key",async()=>{
  const calls = setup(response(saved),response(config));
  fireEvent.click(await screen.findByText("Remove saved settings"));
  fireEvent.click(screen.getByText("Cancel"));
  expect(calls).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByText("Remove saved settings"));
  fireEvent.click(screen.getByText("Confirm removal"));
  expect(await screen.findByText("Local only")).toBeVisible();
});
