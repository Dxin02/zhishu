export type Topic = {
  topic_id: string;
  name: string;
  description: string;
  tags: string[];
  created_at: string;
  updated_at: string;
};

export type Source = {
  source_id: string;
  topic_id: string;
  source_type: "markdown" | "web" | "pdf" | string;
  title: string;
  uri: string;
  status: string;
  tags: string[];
  metadata: Record<string, string>;
  created_at: string;
  updated_at: string;
};

export type Chunk = {
  chunk_id: string;
  source_id: string;
  topic_id: string;
  text: string;
  title: string;
  section_path: string[];
  block_ids: string[];
  page_no: number | null;
  tags: string[];
  citation_anchor: string;
  metadata: Record<string, string>;
};

export type RetrieveHit = {
  chunk_id?: string;
  source_id?: string;
  title?: string;
  text?: string;
  score?: number;
  sparse_score?: number;
  dense_score?: number;
  rerank_score?: number;
  citation_anchor?: string;
  section_path?: string[];
  [key: string]: unknown;
};

export type RetrievePreview = {
  query?: string;
  dense_hits?: RetrieveHit[];
  sparse_hits?: RetrieveHit[];
  reranked_hits?: RetrieveHit[];
  filters?: {
    topic_id?: string;
    tags?: string[];
    source_ids?: string[];
  };
  index?: Record<string, unknown>;
  hits?: RetrieveHit[];
  warnings?: string[];
  [key: string]: unknown;
};

export type ChatResponse = {
  topic_id?: string;
  answer?: string;
  content?: string;
  message?: string;
  session_id?: string;
  citations?: RetrieveHit[];
  retrieval?: Record<string, unknown>;
  [key: string]: unknown;
};

export type ChatMessageItem = {
  role: string;
  content: string;
  created_at: string;
  metadata?: Record<string, string>;
};

export type ChatSession = {
  session_id: string;
  topic_id: string;
  title: string;
  summary: string;
  created_at: string;
  updated_at: string;
};

export type ChatSessionDetail = ChatSession & {
  messages: ChatMessageItem[];
};

export type TopicMemory = {
  topic_id: string;
  core_concepts?: string[];
  reading_progress?: string[];
  open_questions?: string[];
  stage_summaries?: string[];
  misconceptions?: string[];
  user_preferences?: string[];
  last_updated_at?: string;
  [key: string]: unknown;
};

export type Report = {
  report_id?: string;
  topic_id?: string;
  title?: string;
  summary?: string;
  content?: string;
  key_points?: string[];
  open_questions?: string[];
  created_at?: string;
  generated_at?: string;
  [key: string]: unknown;
};
