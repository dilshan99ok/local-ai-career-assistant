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

export type TailoringDraft = {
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
