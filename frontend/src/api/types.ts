export type KB = {
  kb_id: string;
  space_id: string;
  name: string;
  description: string;
  is_default: boolean;
  created_at: string;
  updated_at: string;
};

export type PdfParserId = "naive" | "book" | "paper";

export type Space = {
  space_id: string;
  name: string;
  description: string;
  created_at: string;
  updated_at: string;
  default_kb?: KB | null;
};

export type Source = {
  source_id: string;
  space_id: string;
  kb_id: string;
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
  kb_id: string;
  space_id: string;
  text: string;
  title: string;
  section_path: string[];
  block_ids: string[];
  page_no: number | null;
  tags: string[];
  citation_anchor: string;
  metadata: Record<string, unknown>;
};

export type RetrieveHit = {
  chunk_id?: string;
  source_id?: string;
  kb_id?: string;
  space_id?: string;
  title?: string;
  text?: string;
  snippet?: string;
  score?: number;
  sparse_score?: number;
  dense_score?: number;
  rerank_score?: number;
  citation_anchor?: string;
  section_path?: string[];
  explanation?: string;
  [key: string]: unknown;
};

export type RetrievePreviewResponse = {
  hits: RetrieveHit[];
  retrieval?: Record<string, unknown>;
  reranked_hits?: RetrieveHit[];
  hybrid_hits?: RetrieveHit[];
  sparse_hits?: RetrieveHit[];
  dense_hits?: RetrieveHit[];
  index?: Record<string, unknown>;
  [key: string]: unknown;
};

export type ChatResponse = {
  space_id?: string;
  answer?: string;
  content?: string;
  message?: string;
  session_id?: string;
  citations?: RetrieveHit[];
  retrieval?: Record<string, unknown>;
  [key: string]: unknown;
};

export type DirectChatHistoryItem = {
  role: "user" | "assistant";
  content: string;
};

export type ChatStreamMeta = {
  session_id?: string;
  grounded?: boolean;
  citations?: RetrieveHit[];
  retrieval?: Record<string, unknown>;
};

export type ChatMessageItem = {
  role: string;
  content: string;
  created_at: string;
  metadata?: Record<string, string>;
};

export type ChatSession = {
  session_id: string;
  space_id: string;
  title: string;
  summary: string;
  created_at: string;
  updated_at: string;
};

export type ChatSessionDetail = ChatSession & {
  messages: ChatMessageItem[];
};

export type WorkspaceOverview = {
  space: Space;
  sources: Source[];
  sessions: ChatSession[];
};

export type WorkspacePdfUploadItem = {
  filename: string;
  title: string;
  source_id?: string | null;
  error?: string | null;
};

export type WorkspacePdfUploadResponse = WorkspaceOverview & {
  parser_id: PdfParserId;
  uploaded: WorkspacePdfUploadItem[];
  failed: WorkspacePdfUploadItem[];
};
