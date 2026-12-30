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
  const disclosure = screen.getByText("What goes to OpenAI and what it costs");
  expect(disclosure.parentElement).not.toHaveAttribute("open");
  fireEvent.click(disclosure);
  expect(screen.getByText(/Filtering may miss/)).toBeVisible();
  expect(screen.getByText("Test connection")).toBeDisabled();
  fireEvent.change(key,{target:{value:"synthetic-key"}});
  fireEvent.change(screen.getByRole("combobox"),{target:{value:"two"}});
  fireEvent.click(screen.getByText("Test connection"));
  expect(await screen.findByText(/Connection successful/)).toBeVisible();
  expect(screen.getByText(/Click Save settings/)).toBeVisible();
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

const usage = {month:"2026-01",cents:500,rates:{one:[2,10],two:[8,40]},rows:[
  {task:"profile",job:7,model:"one",input:100,output:10,cost:0.0003,held:0,calls:1}
]};
it("shows cost per job and token counts and pauses requests at zero",async()=>{
  const data = {...config,usage};
  setup(response(data),response({...data,usage:{...usage,cents:0}}));
  expect(await screen.findByText("<$0.01 of $5.00")).toBeVisible();
  expect(screen.getByText("$5.00 available")).toBeVisible();
  fireEvent.click(screen.getByText(/CV optimisation ·/,{selector:"summary"}));
  expect(screen.getByText(/100 in/)).toBeVisible();
  fireEvent.click(screen.getByText("Tailoring cost per job"));
  expect(screen.getByText("Job #7")).toHaveAttribute("href","/jobs/7");
  fireEvent.change(screen.getByLabelText("Monthly limit (USD)"),{target:{value:"0"}});
  fireEvent.click(screen.getByText("Update limit"));
  expect(await screen.findByText("Paid requests paused")).toBeVisible();
});
it("saves separate models while leaving field detection local",async()=>{
  const routes={analysis:"one",field:""};
  const calls=setup(response({...saved,usage}),response({...saved,usage,routes}));
  fireEvent.change(await screen.findByLabelText("Job requirements"),{target:{value:"one"}});
  fireEvent.click(screen.getByText("Save settings"));
  expect(await screen.findByText("Settings saved.")).toBeVisible();
  expect(calls).toHaveBeenLastCalledWith("/api/ai-settings/save",expect.objectContaining({body:JSON.stringify({model:"two",key:"",routes})}));
});
it("enables a separate company research model without changing other tasks",async()=>{
  const routes={analysis:"",field:"",research:"one"};
  const calls=setup(response({...saved,usage}),response({...saved,usage,routes}));
  fireEvent.change(await screen.findByLabelText("Company research"),{target:{value:"one"}});
  fireEvent.click(screen.getByText("Save settings"));
  expect(await screen.findByText("Settings saved.")).toBeVisible();
  expect(calls).toHaveBeenLastCalledWith("/api/ai-settings/save",expect.objectContaining({body:JSON.stringify({model:"two",key:"",routes})}));
});
