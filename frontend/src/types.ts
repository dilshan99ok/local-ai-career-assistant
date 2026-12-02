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
  sections: Array<{ name: string; items: SectionItem[] }>;
  warnings: string[];
  review_saved_at: string | null;
};

export type ApiError = { code: string; message: string };
