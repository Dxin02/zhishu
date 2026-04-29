import type {
  ChatResponse,
  ChatSession,
  ChatSessionDetail,
  Chunk,
  Report,
  RetrievePreview,
  Source,
  Topic,
  TopicMemory
} from "./types";

type Fetcher = typeof fetch;

type ClientOptions = {
  baseUrl?: string;
  fetcher?: Fetcher;
};

type RequestOptions = {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
};

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(status: number, message: string, detail: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export class ZhishuApiClient {
  private readonly baseUrl: string;
  private readonly fetcher: Fetcher;

  constructor(options: ClientOptions = {}) {
    this.baseUrl = (options.baseUrl ?? import.meta.env.VITE_ZHISHU_API_BASE ?? "/api").replace(
      /\/$/,
      ""
    );
    this.fetcher = options.fetcher ?? fetch;
  }

  health() {
    return this.request<{ status: string; service?: string }>("/health");
  }

  listTopics() {
    return this.request<Topic[]>("/topics");
  }

  createTopic(payload: { name: string; description?: string; tags?: string[] }) {
    return this.request<Topic>("/topics", { method: "POST", body: payload });
  }

  listSources(topicId: string) {
    return this.request<Source[]>(`/topics/${encodeURIComponent(topicId)}/sources`);
  }

  importSource(payload: {
    topic_id: string;
    source_type: "markdown" | "web";
    title: string;
    uri?: string | null;
    content: string;
    tags?: string[];
    metadata?: Record<string, string>;
  }) {
    return this.request<Source>("/sources/import", { method: "POST", body: payload });
  }

  deleteSource(sourceId: string) {
    return this.request<void>(`/sources/${encodeURIComponent(sourceId)}`, { method: "DELETE" });
  }

  indexSource(sourceId: string) {
    return this.request<{ indexed_chunk_count: number; collection_name: string }>(
      `/sources/${encodeURIComponent(sourceId)}/index`,
      { method: "POST", body: {} }
    );
  }

  getChunks(sourceId: string) {
    return this.request<Chunk[]>(`/sources/${encodeURIComponent(sourceId)}/chunks`);
  }

  retrievePreview(topicId: string, payload: {
    query: string;
    top_k: number;
    source_ids?: string[];
    retrieval_mode?: "lexical" | "milvus" | "auto";
  }) {
    return this.request<RetrievePreview>(
      `/topics/${encodeURIComponent(topicId)}/retrieve-preview`,
      { method: "POST", body: payload }
    );
  }

  chat(topicId: string, payload: { query: string; session_id?: string; top_k?: number }) {
    return this.request<ChatResponse>(`/topics/${encodeURIComponent(topicId)}/chat`, {
      method: "POST",
      body: payload
    });
  }

  listChatSessions(topicId: string) {
    return this.request<ChatSession[]>(`/topics/${encodeURIComponent(topicId)}/chat/sessions`);
  }

  getChatSession(topicId: string, sessionId: string) {
    return this.request<ChatSessionDetail>(
      `/topics/${encodeURIComponent(topicId)}/chat/sessions/${encodeURIComponent(sessionId)}`
    );
  }

  memory(topicId: string) {
    return this.request<TopicMemory>(`/topics/${encodeURIComponent(topicId)}/memory`);
  }

  refreshMemory(topicId: string) {
    return this.request<TopicMemory>(`/topics/${encodeURIComponent(topicId)}/memory/refresh`, {
      method: "POST",
      body: {}
    });
  }

  reports(topicId: string) {
    return this.request<Report[]>(`/topics/${encodeURIComponent(topicId)}/reports`);
  }

  generateReport(topicId: string) {
    return this.request<Report>(`/topics/${encodeURIComponent(topicId)}/reports/generate`, {
      method: "POST",
      body: {}
    });
  }

  async streamChat(
    topicId: string,
    payload: { query: string; session_id?: string; top_k?: number },
    onToken: (token: string) => void
  ): Promise<ChatResponse> {
    const response = await this.fetcher(this.url(`/topics/${encodeURIComponent(topicId)}/chat/stream`), {
      method: "POST",
      headers: { Accept: "text/event-stream", "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    if (!response.ok || !response.body) {
      throw await this.toApiError(response);
    }

    const decoder = new TextDecoder();
    const reader = response.body.getReader();
    let buffer = "";
    let answer = "";
    let sessionId = payload.session_id;
    let citations: ChatResponse["citations"] = [];

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const events = buffer.split("\n\n");
      buffer = events.pop() ?? "";
      for (const event of events) {
        let eventName = "message";
        for (const line of event.split("\n")) {
          if (line.startsWith("event:")) {
            eventName = line.slice(6).trim();
            continue;
          }
          if (!line.startsWith("data:")) continue;
          const raw = line.slice(5).trim();
          if (!raw || raw === "[DONE]") continue;
          try {
            const data = JSON.parse(raw) as Record<string, unknown>;
            const token = String(data.token ?? data.text ?? data.delta ?? data.content ?? "");
            if (typeof data.session_id === "string") sessionId = data.session_id;
            if (eventName === "citations" && Array.isArray(data.citations)) {
              citations = data.citations as ChatResponse["citations"];
            }
            if (eventName === "done") {
              answer = String(data.answer ?? answer);
              if (typeof data.session_id === "string") sessionId = data.session_id;
              if (Array.isArray(data.citations)) citations = data.citations as ChatResponse["citations"];
            } else if (token) {
              answer += token;
              onToken(token);
            }
          } catch {
            answer += raw;
            onToken(raw);
          }
        }
      }
    }

    return { answer, session_id: sessionId, citations };
  }

  private async request<T>(path: string, options: RequestOptions = {}): Promise<T> {
    const init: RequestInit = {
      method: options.method ?? "GET",
      headers: { Accept: "application/json" },
      signal: options.signal
    };
    if (options.body !== undefined) {
      init.headers = { ...init.headers, "Content-Type": "application/json" };
      init.body = JSON.stringify(options.body);
    }

    const response = await this.fetcher(this.url(path), init);
    if (!response.ok) {
      throw await this.toApiError(response);
    }
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  }

  private url(path: string) {
    return `${this.baseUrl}${path.startsWith("/") ? path : `/${path}`}`;
  }

  private async toApiError(response: Response) {
    let detail: unknown = response.statusText;
    try {
      detail = await response.json();
    } catch {
      detail = response.statusText;
    }
    const message =
      typeof detail === "object" && detail !== null && "detail" in detail
        ? String((detail as { detail: unknown }).detail)
        : String(detail || `HTTP ${response.status}`);
    return new ApiError(response.status, message, detail);
  }
}

export const api = new ZhishuApiClient();
