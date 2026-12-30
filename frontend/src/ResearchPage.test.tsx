import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, it, expect, vi } from "vitest";
import App from "./App";

const company={id:1,name:"Example",kind:"direct",site:"https://example.org",refreshed:null,stale:false};
const fact={id:1,category:"Services",summary:"Supports regional networks.",passage:"Networks for schools and libraries.",
  url:"https://example.org/about",retrieved:"2026-02-01",origin:"Web",selected:0};
const brief={notes:{interest:"",contribution:""},topics:[],sources:[]};
const saved={listed:"Example",company,facts:[fact],reserve:0.31,brief};
afterEach(()=>{cleanup();vi.unstubAllGlobals();});

function open(initial:object=saved,next:object=saved,fail=false){
  window.history.replaceState({},"","/jobs/1/research");
  const writes:object[]=[];
  vi.stubGlobal("fetch",vi.fn(async (input:RequestInfo|URL,init?:RequestInit)=>{
    const url=String(input);
    if(init?.body){
      writes.push(JSON.parse(String(init.body)));
      return Response.json(fail?{message:"Research unavailable"}:next,{status:fail?409:200});
    }
    if(url.endsWith("/company"))return Response.json(initial);
    if(url.endsWith("/research"))return Response.json({findings:[]});
    return Response.json({title:"Technician",company:"Example",id:1});
  }));
  render(<App/>);
  return writes;
}

const unlinked={...saved,company:null,facts:[],lookup_hold:0.03};
it("suggests a client without borrowing the advertiser website and updates the header after correction",async()=>{
  const advertiser={kind:"agency",client:"West Health",reason:"Named in ad",confirmed:false};
  const writes=open({...unlinked,advertiser,suggestion:{site:company.site,reason:"Contact email"}},
    {...saved,advertiser:{kind:"unknown",confirmed:true},company:{id:null,kind:"unknown"},facts:[],
      brief:{...brief,audience:{guidance:"Focus on the role."}}});
  expect(await screen.findByLabelText("Client name")).toHaveValue("West Health");
  expect(screen.getByLabelText("Official website")).toHaveValue("");
  expect(writes).toHaveLength(0);
  fireEvent.change(screen.getByLabelText("Listing type"),{target:{value:"unknown"}});
  fireEvent.click(screen.getByText("Skip research"));
  expect(await screen.findByText("Focus on the role.")).toBeVisible();
  fireEvent.click(await screen.findByRole("button",{name:/Recruiter · Client undisclosed/}));
  expect(await screen.findByLabelText("Listing type")).toHaveValue("unknown");
  expect(writes).toEqual([{kind:"unknown",name:"",site:""}]);
});

it("holds back conflicting research until the listing is reviewed",async()=>{
  open({...saved,advertiser:{kind:"unknown",review:true,reason:"Agency services"}});
  fireEvent.click(await screen.findByText("Review advertiser"));
  expect(screen.getByLabelText("Listing type")).toHaveValue("unknown");
  expect(screen.queryByText("Include in cover letter")).toBeNull();
  fireEvent.change(screen.getByLabelText("Listing type"),{target:{value:"direct"}});
  expect(screen.getByLabelText("Official website")).toHaveValue(company.site);
});
it("shows the contact domain with a recruiter warning even with paid lookup off",async()=>{
  const writes=open({...unlinked,lookup_hold:null,suggestion:{site:company.site,reason:"Contact email"}});
  expect(await screen.findByLabelText("Official website")).toHaveValue(company.site);
  expect(screen.getByText(/employer or a recruiter/)).toBeVisible();
  expect(screen.queryByText("Find website")).toBeNull();
  expect(writes).toEqual([]);
});

it("continues to notes without a site or paid search",async()=>{
  const writes=open({...unlinked,lookup_hold:null},{...saved,company:{...company,site:""},reserve:null,facts:[]});
  fireEvent.click(await screen.findByText("Continue without website"));
  expect(await screen.findByText("Add website or change employer")).toBeVisible();
  expect(screen.getByLabelText("What drew you to this role?")).toBeVisible();
  expect(screen.queryByText("Research company")).toBeNull();
  expect(writes).toEqual([{kind:"direct",name:"Example",site:""}]);
});
it("keeps the same banner and tab links mounted across all job views",async()=>{
  open();
  const title=await screen.findByRole("heading",{name:"Technician"});
  const nav=screen.getByRole("navigation",{name:"Job navigation"});
  expect(nav.closest(".role-banner")).toContainElement(title);
  for(const label of ["Tailor CV","Overview","Company research"]){
    const link=nav.querySelectorAll("a")[["Overview","Company research","Tailor CV"].indexOf(label)];
    fireEvent.click(link);
    expect(nav).toBeInTheDocument();
    expect(link).toHaveAttribute("aria-current","page");
    expect(window.location.pathname).toBe(link.pathname);
    expect(title).toBeInTheDocument();
  }
  expect(await screen.findByText("Research company")).toBeVisible();
});

it("keeps unsaved research notes when leaving the tab is cancelled",async()=>{
  open();
  const input=await screen.findByLabelText("What drew you to this role?");
  fireEvent.change(input,{target:{value:"The school project"}});
  vi.stubGlobal("confirm",vi.fn(()=>false));
  fireEvent.click(screen.getByRole("link",{name:"Tailor CV"}));
  expect(input).toHaveValue("The school project");
  expect(window.location.pathname).toBe("/jobs/1/research");
});

it("prefills a suggested site for confirmation without writes and clears it for a client",async()=>{
  const writes=open({...unlinked,suggestion:{site:company.site,reason:"Job description"}});
  expect(await screen.findByLabelText("Official website")).toHaveValue(company.site);
  expect(screen.getByText(/Job description ·/)).toBeVisible();
  fireEvent.change(screen.getByLabelText("Listing type"),{target:{value:"agency"}});
  expect(screen.getByLabelText("Official website")).toHaveValue("");
  expect(writes).toEqual([]);
});

it("looks up only on click and leaves the suggested site editable",async()=>{
  const writes=open(unlinked,{site:company.site,reason:"Web search"});
  fireEvent.click(await screen.findByText("Find website"));
  expect(await screen.findByText(/Web search ·/)).toBeVisible();
  expect(screen.getByLabelText("Official website")).toHaveValue(company.site);
  expect(writes).toEqual([{kind:"direct",name:"Example"}]);
  fireEvent.change(screen.getByLabelText("Employer name"),{target:{value:"Other"}});
  expect(screen.getByLabelText("Official website")).toHaveValue("");
});

it("preserves the typed site if lookup fails",async()=>{
  open(unlinked,saved,true);
  fireEvent.change(await screen.findByLabelText("Official website"),{target:{value:company.site}});
  fireEvent.click(screen.getByText("Find website"));
  expect(await screen.findByRole("alert")).toHaveTextContent("Research unavailable");
  expect(screen.getByLabelText("Official website")).toHaveValue(company.site);
});

it("confirms a known agency client without starting a paid search",async()=>{
  const writes=open({...saved,company:null,facts:[]});
  fireEvent.change(await screen.findByLabelText("Listing type"),{target:{value:"agency"}});
  expect(screen.getByLabelText("Client name")).toHaveValue("");
  fireEvent.change(screen.getByLabelText("Client name"),{target:{value:"Example"}});
  fireEvent.change(screen.getByLabelText("Official website"),{target:{value:company.site}});
  fireEvent.click(screen.getByText("Confirm employer"));
  expect(await screen.findByText("Research company")).toBeVisible();
  expect(writes).toEqual([{name:"Example",kind:"agency",site:company.site}]);
});

it("shows role priorities and labelled lab evidence for an undisclosed client",async()=>{
  const writes=open({...saved,company:{kind:"unknown",id:null},advertiser:{kind:"unknown"},facts:[],
    brief:{...brief,insights:{priorities:["Monitor alerts"],examples:[{section:"Projects & Labs",term:"Linux",text:"Tested Linux in a lab."}],prompt:"What did you test?"}}});
  expect(await screen.findByText("Role insights")).toBeVisible();
  expect(screen.getByText("Monitor alerts")).toBeVisible();
  expect(screen.getByText(/Linux · Projects/)).toBeVisible();
  expect(screen.queryByText("Research company")).toBeNull();
  expect(writes).toEqual([]);
});

it("allows skipping an undisclosed client",async()=>{
  open({...saved,company:null},{...saved,company:{kind:"unknown",id:null},facts:[]});
  fireEvent.change(await screen.findByLabelText("Listing type"),{target:{value:"unknown"}});
  fireEvent.click(screen.getByText("Skip research"));
  expect(await screen.findByText("Change employer")).toBeVisible();
  expect(screen.queryByText("Research company")).toBeNull();
});

it("searches only after a click and exposes the source passage",async()=>{
  const writes=open({...saved,facts:[]});
  const start=await screen.findByText("Research company");
  expect(writes).toHaveLength(0);
  fireEvent.click(start);
  fireEvent.click(await screen.findByText("Why this fact?"));
  expect(screen.getByText(fact.passage)).toBeVisible();
  expect(writes).toEqual([{employer:1,refresh:false}]);
});

it("keeps stale findings usable if a refresh fails",async()=>{
  open({...saved,company:{...company,refreshed:"2025-01-01",stale:true}},saved,true);
  expect(await screen.findByText(/Over 30 days/)).toBeVisible();
  fireEvent.click(screen.getByText("Refresh research"));
  expect(await screen.findByRole("alert")).toHaveTextContent("Research unavailable");
  expect(screen.getByText(fact.summary)).toBeVisible();
});

it("reads a page into editable fields without saving a source",async()=>{
  const writes=open(saved,{passages:[fact.passage,"A second passage from the organisation."]});
  fireEvent.click(await screen.findByText("Add source"));
  fireEvent.click(screen.getByText("Read page"));
  await screen.findByLabelText("Page passages");
  expect(screen.getByLabelText("Exact source passage")).toHaveValue(fact.passage);
  expect(screen.getByLabelText("Finding")).toHaveValue(fact.passage);
  fireEvent.change(screen.getByLabelText("Page passages"),{target:{value:"A second passage from the organisation."}});
  expect(screen.getByLabelText("Finding")).toHaveValue("A second passage from the organisation.");
  expect(writes).toEqual([{url:company.site,employer:1}]);
});

it("accepts a homepage without requiring a manual passage",async()=>{
  const writes=open({...saved,company:{...company,site:""},reserve:null});
  vi.stubGlobal("confirm",vi.fn(()=>true));
  fireEvent.click(await screen.findByText("Add source"));
  fireEvent.change(screen.getByLabelText("Source URL"),{target:{value:company.site}});
  fireEvent.click(screen.getByText("Use as official website"));
  expect(await screen.findByText("Research company")).toBeVisible();
  expect(writes).toEqual([{kind:"direct",name:"Example",site:company.site}]);
});

it("adds a manual source without a research model",async()=>{
  const writes=open({...saved,facts:[],reserve:null});
  fireEvent.click(await screen.findByText("Add source"));
  for(const [label,value] of [["Source URL",fact.url],["Exact source passage",fact.passage],["Finding",fact.summary]])
    fireEvent.change(screen.getByLabelText(label),{target:{value}});
  fireEvent.click(screen.getByText("Save source"));
  await waitFor(()=>expect(screen.queryByText("Save source")).toBeNull());
  expect(await screen.findByText(fact.summary)).toBeVisible();
  expect(writes).toHaveLength(1);
});

it("edits the summary while retaining the original evidence",async()=>{
  open(saved,{...saved,facts:[{...fact,summary:"Regional services."}]});
  fireEvent.click(await screen.findByText("Why this fact?"));
  fireEvent.click(screen.getByText("Edit finding"));
  fireEvent.change(screen.getByLabelText("Edit finding"),{target:{value:"Regional services."}});
  fireEvent.click(screen.getByText("Save changes"));
  expect(await screen.findByText("Regional services.",{selector:"p"})).toBeVisible();
  expect(screen.getByText(fact.passage)).toBeVisible();
});

it("includes a selected finding in this job's letter notes",async()=>{
  const writes=open(saved,{...saved,facts:[{...fact,selected:1}],brief:{...brief,sources:[{...fact,topics:["Networking"]}]}});
  fireEvent.click(await screen.findByLabelText("Include in cover letter"));
  await waitFor(()=>expect(screen.getByText("Cover letter notes · 1")).toBeVisible());
  expect(writes).toEqual([{employer:1,selected:true}]);
  expect(screen.getByText(/Also in the job ad/)).toHaveTextContent("Networking");
});

it("saves the applicant's words without a model or a selected finding",async()=>{
  const notes={interest:"I enjoy helping schools.",contribution:"I can explain technical fixes."};
  const writes=open({...saved,reserve:null},{...saved,brief:{...brief,notes}});
  fireEvent.change(await screen.findByLabelText("What drew you to this role?"),{target:{value:notes.interest}});
  fireEvent.change(screen.getByLabelText("How could you help the team?"),{target:{value:notes.contribution}});
  fireEvent.click(screen.getByText("Save my notes"));
  expect(await screen.findByText(/Your notes are saved/)).toBeVisible();
  expect(screen.getByText("Save my notes")).toBeDisabled();
  expect(writes).toEqual([{employer:1,...notes}]);
});

it("flags previously selected sources and keeps lab references explicit",async()=>{
  open({...saved,brief:{...brief,sources:[{...fact,previous:true,topics:[]}],
    topics:[{term:"Hardware",priority:"Required",references:["Confirmed in a lab"]}]}});
  expect(await screen.findByText(/Missing from the latest search/)).toBeVisible();
  fireEvent.click(screen.getByText("Topics from the job ad"));
  expect(screen.getByText("Confirmed in a lab")).toBeVisible();
});
