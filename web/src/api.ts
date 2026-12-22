export type Example = { id: string; name: string; requests_text: string };
export type Health = {
  assisted: boolean;
  gemini: boolean;
  semantic: boolean;
  gemini_model: string | null;
  max_pages: number;
  max_bytes: number;
};
export type Drafts = [File | null, File | null];
export type Summary = {
  total: number;
  implemented: number;
  partial: number;
  not_implemented: number;
  needs_review: number;
  unexpected: number;
  differences: number;
};
export type Recent = {
  names: string[];
  id: string;
  created_at: string;
  mode_used: string;
  summary: Summary;
};
export type Source = {
  id: string;
  section: string | null;
  page: number;
  heading: string;
  quote: string;
  version: string;
};
export type Finding = {
  topic: string;
  status: string;
  reason: string;
  v1: Source[];
  v2: Source[];
  source_matched: boolean;
  changed_fields: string[];
};
export type Edit = {
  id: number;
  topic: string;
  text: string;
  outcome: string;
  reason: string;
};
export type Review = {
  target_kind: string;
  target_id: string | number;
  decision: string;
  note: string;
  created_at: string;
};
export type Report = Recent & {
  semantic: boolean;
  ai_passages: number;
  ai_readings?: number;
  tokens: number | null;
  insights: { topic: string; text: string; source_ids: string[] }[];
  discoveries: {
    topic: string;
    source_id: string;
    method: string;
    signal: string;
  }[];
  documents: {
    pages: number;
    passages: number;
    candidates: number;
    unmatched: Source[];
    reliable: boolean;
  }[];
  elapsed_ms: number;
  mode_requested: string;
  model: string | null;
  model_checks: { source_id: string; topic: string; result: string }[];
  warnings: string[];
  findings: Finding[];
  requests: Edit[];
  unexpected_topics: string[];
  unexpected_changes: { topic: string; field: string; reason: string }[];
  reviews: Review[];
};

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch("/api/" + path, init);
  if (!response.ok) {
    const { message, action } = await response.json().catch(() => ({}));
    throw Error(
      message
        ? [message, action].join(" ")
        : "Could not complete this action. Check the local server and try again.",
    );
  }
  return response.status === 204 ? (undefined as T) : response.json();
}
export function sentence(s: Summary) {
  if (!s.total)
    return (
      "Comparison only · " +
      s.differences +
      " changed topic" +
      (s.differences === 1 ? "" : "s")
    );
  return (
    s.implemented +
    " of " +
    s.total +
    " requests met. " +
    s.unexpected +
    " other " +
    (s.unexpected === 1 ? "change" : "changes") +
    " found."
  );
}
export const date = (v: string) =>
  new Date(v).toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
    year: "numeric",
  });
export function title(v: string) {
  if (v === "semantic") return "MiniLM";
  if (v === "assisted") return "OpenAI";
  return v.charAt(0).toUpperCase() + v.slice(1).replaceAll("_", " ");
}
