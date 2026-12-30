import {cleanup,fireEvent,render,screen} from "@testing-library/react";
import {afterEach,expect,it,vi} from "vitest";
import App from "./App";

afterEach(()=>{cleanup();vi.unstubAllGlobals();});
function open(blocked=""){
  window.history.replaceState({},"","/jobs/1/letter");
  const writes:object[]=[];
  const data={context:"abc",versions:[],greeting:"Dear team,",hold:0.04,blocked,model:"test",
    inputs:{role:"Support",audience:"unknown",priorities:["Monitor alerts"],topics:["Linux"],
      examples:[{section:"Projects",text:"Lab work"}],notes:{},research:[]},
    audience:{recipient:"Agency",guidance:"Address the recruiter."}};
  vi.stubGlobal("fetch",vi.fn(async(input:RequestInfo|URL,init?:RequestInit)=>{
    const url=String(input);
    if(init?.body){
      const payload=JSON.parse(String(init.body));
      writes.push(payload);
      return Response.json(url.endsWith("/generate")?{body:"My draft",has_name:true}:{...payload,id:3,created_at:"2026-01-01"});
    }
    return Response.json(url.endsWith("/letter")?data:{title:"Support",company:"Agency",id:1});
  }));
  render(<App/>);
  return writes;
}
it("keeps generation separate from version saving and exports only saved text",async()=>{
  const writes=open();
  expect(await screen.findByText("Via Agency")).toBeVisible();
  expect(writes).toHaveLength(0);
  fireEvent.click(screen.getByText("Generate draft with AI"));
  const editor=await screen.findByDisplayValue("My draft");
  expect(screen.getByText(/Check the details and your name/)).toBeVisible();
  expect(screen.queryByText("Download DOCX")).toBeNull();
  fireEvent.change(editor,{target:{value:"Reviewed letter"}});
  fireEvent.click(screen.getByText("Save version"));
  expect(await screen.findByText("Download DOCX")).toHaveAttribute("href","/api/jobs/1/letter/3/docx");
  expect(writes).toEqual([{context:"abc"},{context:"abc",latest:null,body:"Reviewed letter"}]);
  fireEvent.change(screen.getByLabelText("Letter versions"),{target:{value:""}});
  expect(editor).toHaveValue("");
  fireEvent.change(screen.getByLabelText("Letter versions"),{target:{value:"3"}});
  expect(editor).toHaveValue("Reviewed letter");
});
it("allows a manual letter without AI and protects unsaved edits",async()=>{
  open("AI disabled.");
  const editor=await screen.findByRole("textbox",{name:"Cover letter"});
  expect(screen.queryByText("Generate draft with AI")).toBeNull();
  fireEvent.change(editor,{target:{value:"Manual letter"}});
  vi.stubGlobal("confirm",vi.fn(()=>false));
  fireEvent.click(screen.getByText("Edit notes and research"));
  expect(editor).toHaveValue("Manual letter");
  expect(screen.getByText("Save version")).toBeEnabled();
});
