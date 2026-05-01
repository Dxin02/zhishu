import type {
  ChatResponse,
  ChatSession,
  ChatSessionDetail,
  RetrievePreview,
  Source,
  Space,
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
      "",
    );
    this.fetcher = options.fetcher ?? fetch;
  }

  health() {
    return this.request<{ status: string; service?: string }>("/health");
  }

  listSpaces() {
    return this.request<Space[]>("/spaces");
  }

  createSpace(payload: { name: string; description?: string }) {
    return this.request<Space>("/spaces", { method: "POST", body: payload });
  }

  listSourcesBySpace(spaceId: string) {
    return this.request<Source[]>(`/spaces/${encodeURIComponent(spaceId)}/sources`);
  }

  listSourcesByKb(kbId: string) {
    return this.request<Source[]>(`/kbs/${encodeURIComponent(kbId)}/sources`);
  }

  importSource(
    kbId: string,
    payload: {
      source_type: "markdown" | "web" | "pdf";
      title: string;
      uri?: string | null;
      content?: string | null;
      parser_id?: "naive" | "book" | "paper";
      tags?: string[];
      metadata?: Record<string, string>;
    },
  ) {
    return this.request<Source>(`/kbs/${encodeURIComponent(kbId)}/sources/import`, {
      method: "POST",
      body: payload,
    });
  }

  deleteSource(sourceId: string) {
    return this.request<void>(`/sources/${encodeURIComponent(sourceId)}`, { method: "DELETE" });
  }

  retrievePreview(
    spaceId: string,
    payload: {
      query: string;
      top_k: number;
      kb_ids?: string[];
      source_ids?: string[];
      retrieval_mode?: "lexical" | "milvus" | "auto";
    },
  ) {
    return this.request<RetrievePreview>(
      `/spaces/${encodeURIComponent(spaceId)}/retrieve-preview`,
      { method: "POST", body: payload },
    );
  }

  chat(
    spaceId: string,
    payload: {
      query: string;
      session_id?: string;
      kb_ids?: string[];
      top_k?: number;
    },
  ) {
    return this.request<ChatResponse>(`/spaces/${encodeURIComponent(spaceId)}/chat`, {
      method: "POST",
      body: payload,
    });
  }

  listChatSessions(spaceId: string) {
    return this.request<ChatSession[]>(`/spaces/${encodeURIComponent(spaceId)}/chat/sessions`);
  }

  getChatSession(spaceId: string, sessionId: string) {
    return this.request<ChatSessionDetail>(
      `/spaces/${encodeURIComponent(spaceId)}/chat/sessions/${encodeURIComponent(sessionId)}`,
    );
  }

  private async request<T>(path: string, options: RequestOptions = {}): Promise<T> {
    const init: RequestInit = {
      method: options.method ?? "GET",
      headers: { Accept: "application/json" },
      signal: options.signal,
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
