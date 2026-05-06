import type {
  ChatResponse,
  ChatStreamMeta,
  ChatSession,
  ChatSessionDetail,
  Chunk,
  DirectChatHistoryItem,
  PdfParserId,
  RetrieveHit,
  RetrievePreviewResponse,
  Source,
  Space,
  WorkspacePdfUploadResponse,
  WorkspaceOverview,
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

type DirectChatPayload = {
  query: string;
  history?: DirectChatHistoryItem[];
};

type SpaceChatPayload = {
  query: string;
  session_id?: string;
  kb_ids?: string[];
  top_k?: number;
};

type StreamHandlers = {
  onContent?: (content: string) => void;
  onMeta?: (meta: ChatStreamMeta) => void;
};

export function resolveApiBaseUrl(explicitBaseUrl?: string) {
  const configured = explicitBaseUrl ?? import.meta.env.VITE_ZHISHU_API_BASE;
  if (configured) {
    return configured.replace(/\/$/, "");
  }

  if (typeof window !== "undefined") {
    const { protocol, hostname, port } = window.location;
    if (hostname === "127.0.0.1" || hostname === "localhost") {
      if (port === "8000") {
        return "/api";
      }
      return `${protocol}//${hostname}:8000/api`;
    }
  }

  return "/api";
}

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
    this.baseUrl = resolveApiBaseUrl(options.baseUrl);
    this.fetcher = options.fetcher ?? fetch.bind(globalThis);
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

  updateSpace(spaceId: string, payload: { name?: string; description?: string }) {
    return this.request<Space>(`/spaces/${encodeURIComponent(spaceId)}`, {
      method: "PATCH",
      body: payload,
    });
  }

  deleteSpace(spaceId: string) {
    return this.request<void>(`/spaces/${encodeURIComponent(spaceId)}`, { method: "DELETE" });
  }

  listSourcesBySpace(spaceId: string) {
    return this.request<Source[]>(`/spaces/${encodeURIComponent(spaceId)}/sources`);
  }

  getWorkspace(spaceId: string) {
    return this.request<WorkspaceOverview>(`/workspaces/${encodeURIComponent(spaceId)}`);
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
      parser_id?: PdfParserId;
      tags?: string[];
      metadata?: Record<string, string>;
    },
  ) {
    return this.request<Source>(`/kbs/${encodeURIComponent(kbId)}/sources/import`, {
      method: "POST",
      body: payload,
    });
  }

  async uploadPdfSource(
    kbId: string,
    payload: {
      title: string;
      parser_id: PdfParserId;
      file: File;
    },
  ) {
    const body = new FormData();
    body.set("title", payload.title);
    body.set("parser_id", payload.parser_id);
    body.set("file", payload.file);

    const response = await this.fetcher(
      this.url(`/kbs/${encodeURIComponent(kbId)}/sources/upload-pdf`),
      {
        method: "POST",
        body,
      },
    );
    if (!response.ok) {
      throw await this.toApiError(response);
    }
    return (await response.json()) as Source;
  }

  async uploadWorkspacePdfSource(
    spaceId: string,
    payload: {
      parser_id: PdfParserId;
      files: Array<{
        file: File;
        title: string;
      }>;
    },
  ) {
    const body = new FormData();
    body.set(
      "upload_manifest",
      JSON.stringify({
        parser_id: payload.parser_id,
        titles: payload.files.map((entry) => entry.title),
      }),
    );
    payload.files.forEach((entry) => {
      body.append("files", entry.file);
    });

    const response = await this.fetcher(
      this.url(`/workspaces/${encodeURIComponent(spaceId)}/sources/upload-pdf`),
      {
        method: "POST",
        body,
      },
    );
    if (!response.ok) {
      throw await this.toApiError(response);
    }
    return (await response.json()) as WorkspacePdfUploadResponse;
  }

  chat(
    spaceId: string,
    payload: SpaceChatPayload,
  ) {
    return this.request<ChatResponse>(`/spaces/${encodeURIComponent(spaceId)}/chat`, {
      method: "POST",
      body: payload,
    });
  }

  directChat(payload: DirectChatPayload) {
    return this.request<ChatResponse>("/chat", {
      method: "POST",
      body: payload,
    });
  }

  async streamDirectChat(
    payload: DirectChatPayload,
    handlers: StreamHandlers,
    signal?: AbortSignal,
  ) {
    await this.stream("/chat/stream", payload, handlers, signal);
  }

  async streamSpaceChat(
    spaceId: string,
    payload: SpaceChatPayload,
    handlers: StreamHandlers,
    signal?: AbortSignal,
  ) {
    await this.stream(`/spaces/${encodeURIComponent(spaceId)}/chat/stream`, payload, handlers, signal);
  }

  async streamWorkspaceChat(
    spaceId: string,
    payload: {
      query: string;
      session_id?: string;
      top_k?: number;
    },
    handlers: StreamHandlers,
    signal?: AbortSignal,
  ) {
    await this.stream(`/workspaces/${encodeURIComponent(spaceId)}/chat/stream`, payload, handlers, signal);
  }

  listChatSessions(spaceId: string) {
    return this.request<ChatSession[]>(`/spaces/${encodeURIComponent(spaceId)}/chat/sessions`);
  }

  getChatSession(spaceId: string, sessionId: string) {
    return this.request<ChatSessionDetail>(
      `/spaces/${encodeURIComponent(spaceId)}/chat/sessions/${encodeURIComponent(sessionId)}`,
    );
  }

  getWorkspaceChatSession(spaceId: string, sessionId: string) {
    return this.request<ChatSessionDetail>(
      `/workspaces/${encodeURIComponent(spaceId)}/chat/sessions/${encodeURIComponent(sessionId)}`,
    );
  }

  deleteWorkspaceChatSession(spaceId: string, sessionId: string) {
    return this.request<void>(
      `/workspaces/${encodeURIComponent(spaceId)}/chat/sessions/${encodeURIComponent(sessionId)}`,
      { method: "DELETE" },
    );
  }

  updateWorkspaceChatSession(spaceId: string, sessionId: string, payload: { title?: string }) {
    return this.request<ChatSession>(
      `/workspaces/${encodeURIComponent(spaceId)}/chat/sessions/${encodeURIComponent(sessionId)}`,
      { method: "PATCH", body: payload },
    );
  }

  listSourceChunks(sourceId: string) {
    return this.request<Chunk[]>(`/sources/${encodeURIComponent(sourceId)}/chunks`);
  }

  listWorkspaceSourceChunks(spaceId: string, sourceId: string) {
    return this.request<Chunk[]>(
      `/workspaces/${encodeURIComponent(spaceId)}/sources/${encodeURIComponent(sourceId)}/chunks`,
    );
  }

  updateWorkspaceSource(spaceId: string, sourceId: string, payload: { title?: string }) {
    return this.request<Source>(
      `/workspaces/${encodeURIComponent(spaceId)}/sources/${encodeURIComponent(sourceId)}`,
      { method: "PATCH", body: payload },
    );
  }

  getWorkspaceSource(spaceId: string, sourceId: string) {
    return this.request<{
      space: Space;
      source: Source;
      chunks: Chunk[];
    }>(`/workspaces/${encodeURIComponent(spaceId)}/sources/${encodeURIComponent(sourceId)}`);
  }

  deleteWorkspaceSource(spaceId: string, sourceId: string) {
    return this.request<void>(
      `/workspaces/${encodeURIComponent(spaceId)}/sources/${encodeURIComponent(sourceId)}`,
      { method: "DELETE" },
    );
  }

  sourceAssetUrl(sourceId: string, assetRef: string) {
    return this.url(
      `/sources/${encodeURIComponent(sourceId)}/assets/${encodeURIComponent(assetRef)}`,
    );
  }

  workspaceSourceAssetUrl(spaceId: string, sourceId: string, assetRef: string) {
    return this.url(
      `/workspaces/${encodeURIComponent(spaceId)}/sources/${encodeURIComponent(sourceId)}/assets/${encodeURIComponent(assetRef)}`,
    );
  }

  retrievePreview(
    spaceId: string,
    payload: {
      query: string;
      top_k?: number;
      kb_ids?: string[];
    },
    ) {
    return this.request<RetrievePreviewResponse>(
      `/spaces/${encodeURIComponent(spaceId)}/retrieve-preview`,
      {
        method: "POST",
        body: payload,
      },
    ).then(normalizeRetrievePreviewResponse);
  }

  retrieveWorkspacePreview(
    spaceId: string,
    payload: {
      query: string;
      top_k?: number;
    },
  ) {
    return this.request<RetrievePreviewResponse>(
      `/workspaces/${encodeURIComponent(spaceId)}/retrieve-preview`,
      {
        method: "POST",
        body: payload,
      },
    ).then(normalizeRetrievePreviewResponse);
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

  private async stream(
    path: string,
    payload: unknown,
    handlers: StreamHandlers,
    signal?: AbortSignal,
  ) {
    const response = await this.fetcher(this.url(path), {
      method: "POST",
      headers: {
        Accept: "text/event-stream",
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
      signal,
    });
    if (!response.ok) {
      throw await this.toApiError(response);
    }
    if (!response.body) {
      throw new ApiError(500, "Streaming response body is missing", null);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let boundary = buffer.indexOf("\n\n");
      while (boundary !== -1) {
        const event = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        boundary = buffer.indexOf("\n\n");
        const line = event
          .split("\n")
          .find((item) => item.startsWith("data: "));
        if (!line) continue;
        const payloadText = line.slice(6);
        const parsed = JSON.parse(payloadText) as {
          type?: string;
          content?: string;
          session_id?: string;
          grounded?: boolean;
          citations?: RetrieveHit[];
          retrieval?: Record<string, unknown>;
        };
        if (parsed.type === "content" && parsed.content) {
          handlers.onContent?.(parsed.content);
          continue;
        }
        if (parsed.type === "meta") {
          handlers.onMeta?.({
            session_id: parsed.session_id,
            grounded: parsed.grounded,
            citations: parsed.citations,
            retrieval: parsed.retrieval,
          });
        }
      }
    }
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

function normalizeRetrievePreviewResponse(payload: RetrievePreviewResponse): RetrievePreviewResponse {
  const hits =
    payload.hits ??
    payload.reranked_hits ??
    payload.hybrid_hits ??
    payload.sparse_hits ??
    payload.dense_hits ??
    [];
  const retrieval =
    payload.retrieval ??
    payload.index ??
    undefined;
  return {
    ...payload,
    hits,
    retrieval,
  };
}

export const api = new ZhishuApiClient();
