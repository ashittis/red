// TS mirrors of the API response shapes (see backend/api/routers/*). Kept deliberately
// close to each dataclass's to_dict() so the frontend reshapes nothing it doesn't have to.

export interface IdeologyVerdict {
  verdict?: "aligned" | "partially_aligned" | "misaligned";
  confidence?: number;
  conflicting_position_id?: string | null;
  explanation?: string;
  core_position_violated?: boolean;
  retrieved_positions?: RetrievedPosition[];
  judge_model?: string;
  error?: string;
}

export interface RetrievedPosition {
  id: string;
  topic?: string;
  position?: string;
  strength?: string;
  source_title?: string;
  distance?: number | null;
}

export interface Brief {
  id: string;
  primary_topic: string;
  topics: string[];
  article_ids: string[];
  source_names: string[];
  n_articles: number;
  window_start: string | null;
  window_end: string | null;
  salience: "high" | "general";
  agg_relevance: number;
  opposition_beneficiary: string[];
  policy_areas: string[];
  constituency_tags: string[];
  significance: string;
  recommended_frame: { ta?: string; en?: string };
  opposition_risk: string;
  ideology: IdeologyVerdict;
  status: "validated" | "flagged";
  generation_model: string | null;
  created_at: string | null;
}

export interface LeaderRosterItem {
  id: string;
  name: string;
  role: string;
  photo_url: string | null;
  brief_count_30d: number;
}

export interface RecentLeaderBrief {
  leader_brief_id: string;
  brief_id: string;
  date: string | null;
  topic: string;
  status: "validated" | "flagged";
}

export interface LeaderDetail {
  id: string;
  leader_id: string;
  name: string;
  role: string;
  constituency?: string | null;
  assembly_segment?: string | null;
  communication_style?: Record<string, unknown>;
  policy_areas: string[];
  topics?: string[];
  photo_url: string | null;
  validated_count: number;
  flagged_count: number;
  recent_briefs: RecentLeaderBrief[];
}

export interface LeaderBrief {
  id: string;
  brief_id: string;
  leader_id: string;
  leader_name: string;
  primary_topic: string;
  topics: string[];
  salience: string;
  policy_areas: string[];
  positioning: string;
  speech_ta: string;
  speech_en_gloss: string;
  talking_points: { ta?: string; en?: string }[];
  what_not_to_say: string[];
  ideology: IdeologyVerdict;
  status: "validated" | "flagged";
  created_at: string | null;
}

export interface IngestionItem {
  id: string;
  title: string;
  source_name: string;
  published_at: string | null;
  dmk_relevance_score: number;
  status: string;
}

// News relevant to a leader (GET /api/leaders/{id}/news) — scored by profile overlap.
export interface LeaderNewsItem {
  id: string;
  title: string;
  source_name: string;
  url: string | null;
  published_at: string | null;
  dmk_stance: DmkStance;
  dmk_framing: string | null;
  topic_tags: string[];
  relevance: number;
  why: string[];
}

export interface PipelineRun {
  layer: string;
  last_run_at: string | null;
  item_count: number;
  status: "ok" | "never_run";
}

export type DmkStance = "opportunity" | "neutral" | "risk";

export interface SentimentSnapshot {
  id: string;
  topic: string;
  window_start: string;
  window_end: string;
  n_posts: number;
  sentiment_distribution: Partial<Record<"positive" | "negative" | "neutral" | "mixed", number>>;
  dmk_stance: DmkStance;
  dominant_themes: string[];
  sample_post_ids: string[];
  classification_model: string | null;
  generated_at: string | null;
}

export interface SocialSnapshots {
  layer4_status: "not_built" | "empty" | "ready";
  snapshots: SentimentSnapshot[];
}

export interface EmergingNarrative {
  id: string;
  topic: string;
  detected_at: string;
  description: string;
  volume_multiplier: number;
  baseline_volume: number;
  current_volume: number;
  related_brief_id: string | null;
}

export interface SocialNarratives {
  narratives: EmergingNarrative[];
}

// ---- Layer 5: drafting copilot + review workflow (backend/layer5_copilot) ----

export type DraftState =
  | "Generated" | "InReview" | "Revised" | "Approved" | "Rejected" | "Archived";

export interface DraftBody {
  positioning?: string;
  speech_ta?: string;
  speech_en_gloss?: string;
  talking_points?: { ta?: string; en?: string }[];
  what_not_to_say?: string[];
  ideology?: IdeologyVerdict;
  last_action?: string;
  last_action_model?: string;
}

export interface Draft {
  id: string;
  leader_id: string;
  primary_topic: string;
  root_id: string;
  version: number;
  parent_version_id: string | null;
  issue_id: string | null;
  projection_id: string | null;
  type: string;
  source_brief_id: string | null;
  body: DraftBody;
  state: DraftState;
  ai_assisted: boolean;
  created_by: string | null;
  created_at: string | null;
}

export interface Citation {
  id: string;
  draft_id: string;
  claim_span: string;
  source_type: "corpus" | "news";
  source_ref: string | null;
  resolved: boolean;
  flagged: boolean;
}

export interface ReviewEvent {
  id: string;
  draft_id: string;
  from_state: string | null;
  to_state: string;
  actor: string;
  reason: string | null;
  at: string | null;
}

export interface DraftDetail extends Draft {
  versions: Draft[];
  citations: Citation[];
  audit_trail: ReviewEvent[];
}

// The Context Object the copilot panel reads (PRD II.5) — "where the user is".
export interface CopilotContext {
  screen: string;
  leader_id?: string | null;
  issue_id?: string | null;
  news_item_id?: string | null;
  draft_id?: string | null;
  selection?: string | null;
  projection_id?: string | null;
}

export interface CopilotResult {
  action: string;
  kind: "version" | "text" | "citations";
  version?: Draft;
  text?: string;
  summary?: { claims: number; resolved: number; unresolved: number };
  citations?: Citation[];
}

// News workflow (PRD I.5.3) — Issues, Developments, Projections.
export interface IssueSummary {
  id: string;
  title: string;      // canonical topic id; prettify with topicLabel()
  summary: string;
  status: string;
  created_at: string | null;
  development_count: number;
  projection_count: number;
}

export interface Development {
  id: string;
  title: string;
  issue_ids: string[];
  source_url: string | null;
  publisher: string | null;
  published_at: string | null;
  body: string;
}

export interface Projection {
  id: string;
  issue_id: string;
  leader_id: string;
  stance: string;
  tone: string;
  framing: string;
  humor_level: number;
}

export interface IssueDetail extends IssueSummary {
  developments: Development[];
  projections: Projection[];
}

// Issue Intelligence timeline (Narrative Tracking #5 + Intelligence Timeline #6).
export type TimelineKind = "development" | "brief" | "draft" | "social_signal";

export interface TimelineEntry {
  ts: string;
  kind: TimelineKind;
  title: string;
  summary: string;
  ref_id: string;
  meta: Record<string, unknown>;
}

export interface IssueTimeline {
  issue: IssueSummary;
  topic: string;
  entries: TimelineEntry[];
  counts: Partial<Record<TimelineKind, number>>;
}

// Analytics (PRD I.8 success metrics).
export interface Analytics {
  total_drafts: number;
  by_state: Record<string, number>;
  approved_rate: number | null;
  median_research_to_approved_hours: number | null;
  claims_flagged: number;
  claims_resolved: number;
  sourcing_rate: number | null;
}
