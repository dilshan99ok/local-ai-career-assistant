export type Measure = {
  label: string;
  value: number | null;
  numerator: number | null;
  denominator: number | null;
  available: boolean;
  note: string;
};

export type SectionItem = {
  type: "Detail" | "Bullet" | "Entry";
  text: string;
  edit_state?: "source" | "pending" | "accepted";
};

export type CvSection = { name: string; items: SectionItem[] };

export type KeywordTerm = {
  label: string;
  state: "matched" | "missing";
};

export type TailoringSuggestion = {
  id: string;
  criterion_id: string | null;
  section_name: string;
  item_index: number;
  original_text: string;
  proposed_text: string;
  current_text: string;
  job_target: string;
  reason: string;
  evidence_text: string;
  evidence_location: string;
  clarification: string | null;
  support_state: "supported" | "needs_input" | "ambiguous";
  action_state: "pending" | "accepted" | "rejected";
  export_state: "ready" | "unavailable" | "unsupported";
  export_reason: string;
  review_required: boolean;
  review_note: string | null;
};

export type Alignment = {
  score: number | null; matched: number; total: number; exact: number;
  priority?: Record<string, string>; present: string[]; related: string[]; missing: string[];
};
export type TailoringDraft = {
  layout_check?: boolean;
  verified_pages?: number | null;
  optimisation?: { reserve_usd?: number; ai_available?: boolean; training?: string[]; before: Alignment; after: Alignment; answers: Record<string, string> } | null;
  id: number;
  job_id: number;
  source_profile_id: number;
  source_text_sha256: string;
  suggestions: TailoringSuggestion[];
  preview_sections: CvSection[];
  download_available: boolean;
  download_message: string;
  created_at: string;
  updated_at: string;
};

export type StudioSnapshot = {
  state: "ready" | "stale";
  job: {
    id: number;
    title: string;
    company: string;
    location: string | null;
    application_status: string | null;
  };
  recommended_cv: {
    id: number;
    name: string;
    target_domain: string | null;
    source_type: string | null;
    source_filename: string | null;
    explanation: string;
  };
  evidence_measure: Measure;
  keyword_measure: Measure;
  keyword_terms: KeywordTerm[];
  sections: CvSection[];
  warnings: string[];
  review_saved_at: string | null;
};

export type ApiError = { code: string; message: string };

export type Advertiser = {
  kind:"direct"|"agency"|"unknown"; client:string|null; reason:string; confirmed:boolean; review:boolean;
};
export type JobListItem = {
  advertiser?:Advertiser;
  id: number;
  title: string;
  company: string;
  location: string | null;
  application_status: string | null;
  state_territory?: string | null;
  work_mode?: string | null;
  field?: string | null;
  state_conflict?: boolean;
  date_added?: string | null;
  follow_up_date?: string | null;
  contact_name?: string | null;
  contact_role?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  fit?: string | null;
  field_source?: "auto" | "user" | null;
  arrangement_source?: "auto" | "user" | null;
  state_source?: "auto" | "user" | null;
  arrangement_note?: string | null;
  has_application?: boolean;
  application_id?: number | null;
};

export type JobListResponse = { items: JobListItem[]; total: number };

export type CvLibraryItem = { id: number; name: string; label?: string; category?: string | null; target_domain: string | null; source_type: string | null; source_filename: string | null; original_file_name?: string | null; updated_at: string | null; created_at?: string | null; has_source_document: boolean; is_primary?: boolean; status?: string; version?: number; size_bytes?: number; best_match_job_count?: number; parse_status?: string };
export type CvPoolItem = { category: string; primary_cv: { id: number; label: string } | null; active_cv_count: number; job_count: number };
export type CvDetail = CvLibraryItem & { versions: { version: number; created_at: string; size_bytes: number }[]; jobs: { id: number; title: string; company: string; score?: number | null }[]; section_counts?: Record<string, number> };
export type ResearchFinding = { id: number; category: string; status: string; proposed_use: string; approved_use: string | null; source_url: string | null; page_title: string | null; source_passage: string; retrieved_at: string | null };
export type ResearchWorkspace = { job_id: number; official_url: string | null; confirmed_at: string | null; findings: ResearchFinding[] };

export type Application = {
  id: number;
  source_application_id: number | null;
  job_id: number;
  company: string;
  job_title: string;
  current_status: string;
  date_applied: string | null;
  follow_up_date: string | null;
  reminder_state?: "active" | "removed" | "stopped" | null;
  contact_name: string | null;
  contact_role: string | null;
  contact_email: string | null;
  contact_phone: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
};

export type ApplicationUpdate = Partial<Pick<Application, "current_status" | "follow_up_date" | "contact_name" | "contact_role" | "contact_email" | "contact_phone" | "notes">>;

export type DashboardAttention = { job_id: number; application_id: number; job_title: string; company: string; status: string; follow_up_date: string; due_state: "overdue" | "today" | "upcoming"; contact_name: string | null; contact_email: string | null; contact_phone: string | null };
export type DashboardSummary = { counts: { saved_jobs: number; active_applications: number; interviews: number; followups_due: number }; pipeline: Record<string, number>; by_field: Record<string, number>; needs_attention: DashboardAttention[]; needs_attention_total: number };

export type JobDetail = JobListItem & {
  tailored_versions?: {id:number; created_at:string}[];
  work_mode: string | null;
  source_url: string | null;
  raw_description: string | null;
  source?: string | null;
  follow_up_date?: string | null;
  contact_name?: string | null;
  contact_role?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
};

export type JobDetailsOptions = { work_arrangements: string[]; fields: string[]; states: string[] };
export type DetectedJobDetail = { current: string | null; current_source: "auto" | "user" | null; proposed: string | null; reason: string; method: "rules" | "model"; confidence: "high" | "medium" | "low"; will_change: boolean; would_overwrite_user_value: boolean; evidence?: string | null; state_storage?: "available" | "unavailable" | null; status?: "change" | "same" | "none" };

export type Criterion = {
  id: string;
  text: string;
  summary?: string | null;
  summary_state?: "ready" | "review";
  strength: "required" | "preferred" | "expected" | "unclear";
  source_quote: string;
  passages?: string[];
  details?: string[];
  basis?: string;
  source_match?: "matched" | "review";
};

export type JobLocation = {
  city: string | null;
  state_territory: string;
  country: string;
  arrangement: "On-site" | "Hybrid" | "Remote" | "Unclear";
  source_quote: string;
};

export type WorkRightsFinding = {
  category: "citizenship" | "permanent_residency" | "citizenship_or_permanent_residency" | "general_work_rights" | "sponsorship" | "security_clearance" | "no_requirement_stated";
  status: "required" | "preferred" | "ambiguous" | "not_stated";
  source_quote: string;
};

export type JobAnalysis = {
  job_id: number;
  state: "not_assessed" | "ready";
  source_hash: string;
  criteria: Criterion[];
  locations: JobLocation[];
  work_arrangement: "On-site" | "Hybrid" | "Remote" | "Unclear";
  work_rights: WorkRightsFinding[];
  user_confirmed: boolean;
  analysed_at: string | null;
  summary_refresh_required?: boolean;
};

export type JobAnalysisUpdate = Partial<Pick<JobAnalysis, "criteria" | "locations" | "work_arrangement" | "work_rights">>;

export type JobIntake = {
  id: number;
  input_method: "url" | "text";
  source_url: string | null;
  source_text: string | null;
  fetch_state: "pending" | "succeeded" | "failed" | "not_needed" | "fallback";
  analysis_state: "pending" | "ready" | "failed";
  failure_code: string | null;
  failure_message: string | null;
  title: string;
  company: string;
  company_source?: "label" | "about" | "at" | "none";
  title_source?: "header" | "label" | "none";
  location_source?: "header" | "label" | "none";
  location: string;
  raw_location?: string;
  work_mode: string;
  work_mode_source?: string;
  work_mode_evidence?: string;
  field?: string | null;
  state_territory?: string;
  raw_description: string;
  description_quality: "clean" | "needs_review" | "raw";
  description_reviewed: boolean;
  eligibility: WorkRightsFinding[];
  contact_name: string;
  contact_role: string;
  contact_email: string;
  contact_phone: string;
  confirmed_job_id: number | null;
  created_at: string;
  updated_at: string;
};

export type DescriptionCorrection = { job_id: number; original_text: string; candidate_text: string; accepted: boolean };

export type JobIntakeUpdate = Partial<Pick<JobIntake,
  "input_method" | "source_url" | "source_text" | "title" | "company" |
  "location" | "state_territory" | "work_mode" | "field" | "raw_description" | "description_reviewed"
  | "contact_name" | "contact_role" | "contact_email" | "contact_phone"
>>;
