import {cleanup,fireEvent,render,screen,waitFor} from "@testing-library/react";
import {afterEach,expect,it,vi} from "vitest";
import {FinalReview} from "./FinalReview";
afterEach(()=>{cleanup();vi.unstubAllGlobals();vi.restoreAllMocks();});
it("checks saved versions and requires confirmation to switch the job source",async()=>{
  const data={selected:1,suggested:2,working:{terms:{present:["Linux"],missing:[],related:[]},required:[]},candidates:[{profile_id:2,label:"Network",available:true,keywords:{numerator:1,denominator:2},missing:["DNS"]}],
    versions:[{id:5,created_at:"2026-01-01"}],document:5,provenance:2,letters:[],research:[],audience:{},role:"Support"};
  const fetcher=vi.fn(async()=>Response.json(data));
  vi.stubGlobal("fetch",fetcher);
  vi.spyOn(window,"confirm").mockReturnValueOnce(false).mockReturnValue(true);
  render(<FinalReview jobId={7}/>);
  expect(await screen.findByText("Download tailored CV")).toHaveAttribute("href","/api/jobs/7/documents/5");
  expect(screen.getByText(/different source/)).toBeVisible();
  fireEvent.click(screen.getByLabelText(/Check accepted edits/));
  expect(screen.getByText("Linux")).toBeVisible();
  fireEvent.click(screen.getByText("Use this CV"));
  expect(fetcher).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByText("Use this CV"));
  await waitFor(()=>expect(fetcher).toHaveBeenCalledWith("/api/jobs/7/review/source/2",expect.objectContaining({method:"POST"})));
});
