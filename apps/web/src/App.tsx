import { FormEvent, useEffect, useRef, useState } from "react";

import { api, ApiError } from "./api/client";
import type {
  ChatSession,
  Chunk,
  DirectChatHistoryItem,
  RetrieveHit,
  Source,
  Space,
} from "./api/types";
import { renderMessageHtml } from "./chat/renderMessage";

type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: RetrieveHit[];
  grounded?: boolean;
};

type PendingUpload = {
  file: File;
  title: string;
};

type ActivePane = "chat" | "library";
type ChunkKind = "text" | "table" | "image";

function App() {
  const [spaces, setSpaces] = useState<Space[]>([]);
  const [activeSpaceId, setActiveSpaceId] = useState("");
  const [activePane, setActivePane] = useState<ActivePane>("chat");
  const [sources, setSources] = useState<Source[]>([]);
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [health, setHealth] = useState("检测中");
  const [notice, setNotice] = useState("");
  const [spaceForm, setSpaceForm] = useState({ name: "", description: "" });
  const [showCreateSpace, setShowCreateSpace] = useState(false);
  const [directMessages, setDirectMessages] = useState<ChatMessage[]>([]);
  const [spaceMessages, setSpaceMessages] = useState<ChatMessage[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const [sessionId, setSessionId] = useState("");
  const [pendingUpload, setPendingUpload] = useState<PendingUpload | null>(null);
  const [busy, setBusy] = useState("");
  const [retrieveQuery, setRetrieveQuery] = useState("");
  const [retrieveHits, setRetrieveHits] = useState<RetrieveHit[]>([]);
  const [retrieveSummary, setRetrieveSummary] = useState("");
  const [retrieveLoading, setRetrieveLoading] = useState(false);
  const [activeSourceId, setActiveSourceId] = useState("");
  const [sourceChunks, setSourceChunks] = useState<Chunk[]>([]);
  const [sourceChunksLoading, setSourceChunksLoading] = useState(false);
  const [focusedChunkId, setFocusedChunkId] = useState("");
  const [expandedCitationMessages, setExpandedCitationMessages] = useState<Record<string, boolean>>({});

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const messagePanelRef = useRef<HTMLDivElement | null>(null);
  const streamTimerRef = useRef<number | null>(null);
  const streamBufferRef = useRef("");
  const streamDrainResolversRef = useRef<Array<() => void>>([]);
  const composingRef = useRef(false);
  const noticeTimerRef = useRef<number | null>(null);
  const chunkRefs = useRef<Record<string, HTMLElement | null>>({});
  const chunkPanelRef = useRef<HTMLDivElement | null>(null);

  const activeSpace = spaces.find((space) => space.space_id === activeSpaceId) ?? null;
  const activeKbId = activeSpace?.default_kb?.kb_id ?? "";
  const currentMessages = activeSpaceId ? spaceMessages : directMessages;

  useEffect(() => {
    void bootstrap();
  }, []);

  useEffect(() => {
    if (!activeSpaceId) {
      setSources([]);
      setActiveSourceId("");
      setSourceChunks([]);
      setSessions([]);
      setSessionId("");
      setActivePane("chat");
      setPendingUpload(null);
      return;
    }
    localStorage.setItem(activeSpaceStorageKey(), activeSpaceId);
    setSpaceMessages([]);
    setSessionId(localStorage.getItem(sessionStorageKey(activeSpaceId)) ?? "");
    void loadSpaceSources(activeSpaceId);
    void loadSpaceSessions(activeSpaceId);
  }, [activeSpaceId]);

  useEffect(() => {
    if (!activeSpaceId || !sessionId) return;
    void restoreSession(activeSpaceId, sessionId);
  }, [activeSpaceId, sessionId]);

  useEffect(() => {
    if (!activeSourceId) {
      setSourceChunks([]);
      return;
    }
    void loadSourceChunks(activeSourceId);
  }, [activeSourceId]);

  useEffect(() => {
    if (!focusedChunkId) return;
    const target = chunkRefs.current[focusedChunkId];
    const panel = chunkPanelRef.current;
    if (!target || !panel) return;
    window.requestAnimationFrame(() => {
      const panelRect = panel.getBoundingClientRect();
      const targetRect = target.getBoundingClientRect();
      const nextTop =
        panel.scrollTop + (targetRect.top - panelRect.top) - 18;
      panel.scrollTo({ top: Math.max(0, nextTop), behavior: "smooth" });
    });
  }, [focusedChunkId, sourceChunks]);

  useEffect(() => {
    const panel = messagePanelRef.current;
    if (!panel) return;
    window.requestAnimationFrame(() => {
      panel.scrollTop = panel.scrollHeight;
    });
  }, [currentMessages]);

  useEffect(() => {
    return () => {
      resetStreamBuffer();
      abortRef.current?.abort();
      if (noticeTimerRef.current !== null) {
        window.clearTimeout(noticeTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    if (!notice) return;
    if (noticeTimerRef.current !== null) {
      window.clearTimeout(noticeTimerRef.current);
    }
    noticeTimerRef.current = window.setTimeout(() => {
      setNotice("");
      noticeTimerRef.current = null;
    }, 3200);
    return () => {
      if (noticeTimerRef.current !== null) {
        window.clearTimeout(noticeTimerRef.current);
        noticeTimerRef.current = null;
      }
    };
  }, [notice]);

  async function bootstrap() {
    try {
      const [healthPayload, spaceList] = await Promise.all([api.health(), api.listSpaces()]);
      setHealth(`${healthPayload.service ?? "zhishu"} · ${healthPayload.status}`);
      setSpaces(spaceList);
      const stored = localStorage.getItem(activeSpaceStorageKey()) ?? "";
      const nextSpace =
        (stored && spaceList.some((space) => space.space_id === stored) && stored) ||
        spaceList[0]?.space_id ||
        "";
      setActiveSpaceId(nextSpace);
    } catch (error) {
      setHealth("API 未连接");
      setNotice(
        `前端没有连到后端。当前版本会自动连接同机的 127.0.0.1:8000/api；前端本地端口可以变化。详情：${errorMessage(error)}`,
      );
    }
  }

  async function loadSpaceSources(spaceId: string) {
    try {
      const nextSources = await api.listSourcesBySpace(spaceId);
      setSources(nextSources);
      setActiveSourceId((current) => {
        if (current && nextSources.some((source) => source.source_id === current)) {
          return current;
        }
        return nextSources[0]?.source_id ?? "";
      });
    } catch (error) {
      setNotice(errorMessage(error));
    }
  }

  async function loadSourceChunks(sourceId: string) {
    setSourceChunksLoading(true);
    try {
      setSourceChunks(await api.listSourceChunks(sourceId));
    } catch (error) {
      setSourceChunks([]);
      setNotice(errorMessage(error));
    } finally {
      setSourceChunksLoading(false);
    }
  }

  async function loadSpaceSessions(spaceId: string) {
    try {
      setSessions(await api.listChatSessions(spaceId));
    } catch (error) {
      setNotice(errorMessage(error));
    }
  }

  async function restoreSession(spaceId: string, nextSessionId: string) {
    try {
      const detail = await api.getChatSession(spaceId, nextSessionId);
      setSpaceMessages(
        detail.messages.map((message, index) => ({
          id: `${message.role}-${message.created_at}-${index}`,
          role: message.role === "assistant" ? "assistant" : "user",
          content: message.content,
          citations: parseStoredCitations(message.metadata),
          grounded: message.metadata?.grounded === "true",
        })),
      );
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) {
        localStorage.removeItem(sessionStorageKey(spaceId));
        setSessionId("");
        setSpaceMessages([]);
        return;
      }
      setNotice(errorMessage(error));
    }
  }

  async function createSpace(event: FormEvent) {
    event.preventDefault();
    if (!spaceForm.name.trim()) {
      setNotice("Space 名称不能为空。");
      return;
    }
    setBusy("space");
    try {
      const space = await api.createSpace({
        name: spaceForm.name.trim(),
        description: spaceForm.description.trim(),
      });
      setSpaces((current) => [space, ...current]);
      setActiveSpaceId(space.space_id);
      setActivePane("chat");
      setShowCreateSpace(false);
      setSpaceForm({ name: "", description: "" });
      setNotice("Space 已创建。现在可以在聊天输入栏旁上传 PDF。");
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  function selectDirectMode() {
    localStorage.removeItem(activeSpaceStorageKey());
    setActiveSpaceId("");
    setActivePane("chat");
  }

  function selectSpace(spaceId: string) {
    setActiveSpaceId(spaceId);
    setActivePane("chat");
  }

  function selectLibrarySource(sourceId: string) {
    setActiveSourceId(sourceId);
    setFocusedChunkId("");
  }

  function startNewSession() {
    if (!activeSpaceId) {
      setDirectMessages([]);
      setNotice("已清空当前无资料对话。");
      return;
    }
    localStorage.removeItem(sessionStorageKey(activeSpaceId));
    setSessionId("");
    setSpaceMessages([]);
    setNotice("已切换到新会话。下一次发送会创建新的 session。");
  }

  function selectSession(nextSessionId: string) {
    if (!activeSpaceId) return;
    localStorage.setItem(sessionStorageKey(activeSpaceId), nextSessionId);
    setSessionId(nextSessionId);
    setActivePane("chat");
  }

  function triggerUploadPicker() {
    if (!activeSpaceId) {
      setNotice("先创建或选择一个 Space，再上传 PDF。");
      return;
    }
    fileInputRef.current?.click();
  }

  function handlePdfSelected(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;
    if (!file) return;
    setPendingUpload({
      file,
      title: inferTitleFromFilename(file.name),
    });
    event.target.value = "";
  }

  async function importPendingPdf() {
    if (!activeKbId || !pendingUpload) {
      setNotice("当前没有可用知识库，无法导入 PDF。");
      return;
    }
    if (!pendingUpload.title.trim()) {
      setNotice("请输入资料标题。");
      return;
    }
    setBusy("upload");
    try {
      await api.uploadPdfSource(activeKbId, {
        title: pendingUpload.title.trim(),
        parser_id: "paper",
        file: pendingUpload.file,
      });
      await loadSpaceSources(activeSpaceId);
      setPendingUpload(null);
      setActivePane("library");
      setNotice("PDF 已导入并开始自动解析、切块和索引。");
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function runRetrievePreview(event: FormEvent) {
    event.preventDefault();
    if (!activeSpaceId || !activeKbId || !retrieveQuery.trim()) return;
    setRetrieveLoading(true);
    try {
      const response = await api.retrievePreview(activeSpaceId, {
        query: retrieveQuery.trim(),
        kb_ids: [activeKbId],
        top_k: 5,
      });
      setRetrieveHits(response.hits ?? []);
      setRetrieveSummary(
        response.retrieval
          ? `mode=${String(response.retrieval.mode ?? "unknown")} · chunks=${String(response.retrieval.indexed_chunk_count ?? "-")} · hits=${String(response.hits?.length ?? 0)}`
          : "",
      );
      if ((response.hits?.length ?? 0) === 0) {
        setNotice("检索预览已执行，但当前问题没有命中片段。可以换更具体的问题试试。");
      }
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setRetrieveLoading(false);
    }
  }

  function focusRetrieveHit(hit: RetrieveHit) {
    const nextSourceId = typeof hit.source_id === "string" ? hit.source_id : "";
    const nextChunkId = typeof hit.chunk_id === "string" ? hit.chunk_id : "";
    if (!nextChunkId) return;
    if (nextSourceId && nextSourceId !== activeSourceId) {
      setActiveSourceId(nextSourceId);
    }
    setFocusedChunkId(nextChunkId);
  }

  function toggleCitationMessage(messageId: string) {
    setExpandedCitationMessages((current) => ({
      ...current,
      [messageId]: !current[messageId],
    }));
  }

  async function sendChat(event: FormEvent) {
    event.preventDefault();
    const query = chatInput.trim();
    if (!query || chatLoading) return;

    const useScopedChat = Boolean(activeSpaceId && activeKbId);
    const userMessage: ChatMessage = { id: crypto.randomUUID(), role: "user", content: query };
    const assistantId = crypto.randomUUID();
    const assistantMessage: ChatMessage = {
      id: assistantId,
      role: "assistant",
      content: "",
    };
    const directHistory = serializeHistory(directMessages);
    const nextMessages = [...currentMessages, userMessage, assistantMessage];
    if (useScopedChat) {
      setSpaceMessages(nextMessages);
    } else {
      setDirectMessages(nextMessages);
    }
    setChatInput("");
    setChatLoading(true);
    abortRef.current = new AbortController();
    resetStreamBuffer();

    const updateAssistant = (updater: (message: ChatMessage) => ChatMessage) => {
      if (useScopedChat) {
        setSpaceMessages((current) =>
          current.map((message) => (message.id === assistantId ? updater(message) : message)),
        );
        return;
      }
      setDirectMessages((current) =>
        current.map((message) => (message.id === assistantId ? updater(message) : message)),
      );
    };

    try {
      if (useScopedChat && activeSpaceId) {
        await api.streamSpaceChat(
          activeSpaceId,
          {
            query,
            session_id: sessionId || undefined,
            kb_ids: [activeKbId],
            top_k: 5,
          },
          {
            onContent(content) {
              queueStreamText(content, updateAssistant);
            },
            onMeta(meta) {
              updateAssistant((message) => ({
                ...message,
                citations: meta.citations,
                grounded: meta.grounded,
              }));
              if (meta.session_id) {
                setSessionId(meta.session_id);
                localStorage.setItem(sessionStorageKey(activeSpaceId), meta.session_id);
                void loadSpaceSessions(activeSpaceId);
              }
            },
          },
          abortRef.current.signal,
        );
      } else {
        await api.streamDirectChat(
          {
            query,
            history: directHistory,
          },
          {
            onContent(content) {
              queueStreamText(content, updateAssistant);
            },
          },
          abortRef.current.signal,
        );
      }
      await waitForStreamBufferToDrain();
      updateAssistant((message) => ({
        ...message,
        content: message.content || "后端返回了空回答。",
      }));
    } catch (error) {
      flushQueuedStreamText(updateAssistant);
      const message =
        error instanceof Error && error.name === "AbortError"
          ? "回答已停止。"
          : `请求失败：${errorMessage(error)}`;
      updateAssistant(() => ({ id: assistantId, role: "assistant", content: message }));
    } finally {
      setChatLoading(false);
      abortRef.current = null;
      resetStreamBuffer();
    }
  }

  function stopChat() {
    abortRef.current?.abort();
    resetStreamBuffer();
  }

  function queueStreamText(
    nextChunk: string,
    updateAssistant: (updater: (message: ChatMessage) => ChatMessage) => void,
  ) {
    streamBufferRef.current += nextChunk;
    if (streamTimerRef.current !== null) return;

    const drain = () => {
      if (!streamBufferRef.current) {
        streamTimerRef.current = null;
        resolveStreamDrainWaiters();
        return;
      }
      const step = Math.max(1, Math.min(4, streamBufferRef.current.length));
      const emit = streamBufferRef.current.slice(0, step);
      streamBufferRef.current = streamBufferRef.current.slice(step);
      updateAssistant((message) => ({ ...message, content: `${message.content}${emit}` }));
      streamTimerRef.current = window.setTimeout(drain, 18);
    };

    streamTimerRef.current = window.setTimeout(drain, 18);
  }

  function flushQueuedStreamText(
    updateAssistant: (updater: (message: ChatMessage) => ChatMessage) => void,
  ) {
    if (!streamBufferRef.current) return;
    const remaining = streamBufferRef.current;
    streamBufferRef.current = "";
    updateAssistant((message) => ({ ...message, content: `${message.content}${remaining}` }));
    if (streamTimerRef.current !== null) {
      window.clearTimeout(streamTimerRef.current);
      streamTimerRef.current = null;
    }
  }

  function resetStreamBuffer() {
    streamBufferRef.current = "";
    if (streamTimerRef.current !== null) {
      window.clearTimeout(streamTimerRef.current);
      streamTimerRef.current = null;
    }
    resolveStreamDrainWaiters();
  }

  function waitForStreamBufferToDrain() {
    if (!streamBufferRef.current && streamTimerRef.current === null) {
      return Promise.resolve();
    }
    return new Promise<void>((resolve) => {
      streamDrainResolversRef.current.push(resolve);
    });
  }

  function resolveStreamDrainWaiters() {
    const resolvers = streamDrainResolversRef.current.splice(0);
    for (const resolve of resolvers) {
      resolve();
    }
  }

  function handleComposerKeyDown(event: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey || composingRef.current) {
      return;
    }
    event.preventDefault();
    event.currentTarget.form?.requestSubmit();
  }

  const pendingUploadSection = pendingUpload ? (
    <section className="upload-draft library-upload-draft">
      <div>
        <span className="eyebrow">PDF Draft</span>
        <h3>{pendingUpload.file.name}</h3>
        <p>默认使用 `paper` parser。你可以改标题，然后直接导入并自动索引。</p>
      </div>
      <input
        value={pendingUpload.title}
        onChange={(event) =>
          setPendingUpload((current) =>
            current ? { ...current, title: event.target.value } : current,
          )
        }
        placeholder="资料标题"
      />
      <div className="inline-actions">
        <button disabled={busy === "upload"} onClick={() => void importPendingPdf()} type="button">
          {busy === "upload" ? "导入中..." : "导入并创建索引"}
        </button>
        <button className="ghost-button" onClick={() => setPendingUpload(null)} type="button">
          取消
        </button>
      </div>
    </section>
  ) : null;

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">枢</div>
          <div>
            <h1>知枢</h1>
          </div>
        </div>

        <div className="status-line">
          <span className={health.includes("ok") ? "status-dot ok" : "status-dot"} />
          <span>{health}</span>
        </div>

        <div className="sidebar-stack">
          <div className="sidebar-block">
            <button
              className={!activeSpaceId ? "sidebar-item active" : "sidebar-item"}
              onClick={selectDirectMode}
              type="button"
            >
              <strong>无资料对话</strong>
              <small>像普通 Chat AI 一样直接开始</small>
            </button>
          </div>

          <div className="sidebar-block">
            <div className="section-heading">
              <span className="eyebrow">Spaces</span>
              <button className="ghost-button" onClick={() => setShowCreateSpace((current) => !current)} type="button">
                {showCreateSpace ? "收起" : "新建"}
              </button>
            </div>
            {showCreateSpace ? (
              <form className="stack-form" onSubmit={createSpace}>
                <input
                  placeholder="例如：DFlash 论文"
                  value={spaceForm.name}
                  onChange={(event) => setSpaceForm({ ...spaceForm, name: event.target.value })}
                />
                <textarea
                  placeholder="这个 Space 用来研究什么"
                  value={spaceForm.description}
                  onChange={(event) => setSpaceForm({ ...spaceForm, description: event.target.value })}
                />
                <button disabled={busy === "space"}>{busy === "space" ? "创建中..." : "创建 Space"}</button>
              </form>
            ) : null}
            <div className="sidebar-list sidebar-scroll">
              {spaces.map((space) => (
                <button
                  className={space.space_id === activeSpaceId ? "sidebar-item active" : "sidebar-item"}
                  key={space.space_id}
                  onClick={() => selectSpace(space.space_id)}
                  type="button"
                >
                  <strong>{space.name}</strong>
                  <small>{space.description || "已自动附带默认知识库"}</small>
                </button>
              ))}
              {spaces.length === 0 ? <p className="muted">还没有 Space。先直接聊天，或创建一个资料空间。</p> : null}
            </div>
          </div>

          <div className="sidebar-block sidebar-sessions">
            <div className="section-heading">
              <span className="eyebrow">Sessions</span>
              <button className="ghost-button" onClick={startNewSession} type="button">
                {activeSpaceId ? "新会话" : "清空"}
              </button>
            </div>
            {activeSpaceId ? (
              <div className={`sidebar-list ${sessions.length > 1 ? "sidebar-scroll" : ""}`}>
                {sessions.map((session) => (
                  <button
                    className={session.session_id === sessionId ? "sidebar-item active" : "sidebar-item"}
                    key={session.session_id}
                    onClick={() => selectSession(session.session_id)}
                    type="button"
                  >
                    <strong>{session.title || "未命名会话"}</strong>
                    <small>{summarizeSessionPreview(session)}</small>
                  </button>
                ))}
                {sessions.length === 0 ? <p className="muted">当前 Space 还没有历史会话。</p> : null}
              </div>
            ) : (
              <p className="muted">无资料对话模式不落地服务器会话历史。</p>
            )}
          </div>
        </div>
      </aside>

      <main className="workspace">
        <header className="workspace-header">
          <div>
            <h2>{activeSpace?.name ?? "先聊，再决定是否创建资料空间"}</h2>
            <p>
              {activeSpaceId
                ? activeSpace?.description || "当前聊天会基于这个 Space 的资料检索。"
                : "当前是无资料对话模式。创建 Space 后，输入栏旁就会开放 PDF 导入。"}
            </p>
          </div>
          <div className="header-actions">
            <button
              className={activePane === "chat" ? "ghost-button active-tab" : "ghost-button"}
              onClick={() => setActivePane("chat")}
              type="button"
            >
              聊天
            </button>
            <button
              className={activePane === "library" ? "ghost-button active-tab" : "ghost-button"}
              disabled={!activeSpaceId}
              onClick={() => setActivePane("library")}
              type="button"
            >
              资料库
            </button>
          </div>
        </header>

        {notice ? (
          <div className="notice-toast" role="status">
            <span>{notice}</span>
            <button onClick={() => setNotice("")} type="button">
              关闭
            </button>
          </div>
        ) : null}

        {activePane === "chat" ? (
          <section className="chat-layout">
            <div className="message-panel" ref={messagePanelRef}>
              {currentMessages.length === 0 ? (
                <div className="empty-state">
                  <h3>{activeSpaceId ? "开始一轮基于资料的对话" : "开始一轮普通对话"}</h3>
                  <p>
                    {activeSpaceId
                      ? "先问问题；如果要补资料，直接用输入栏左侧的 PDF 按钮。"
                      : "现在可以直接聊天。创建 Space 后，再把 PDF 挂到对应资料空间里。"}
                  </p>
                </div>
              ) : null}

              {currentMessages.map((message) => (
                <article className={`message ${message.role}`} key={message.id}>
                  <div className="message-role">{message.role === "user" ? "你" : "知枢"}</div>
                  <div className="message-body">
                    <div
                      className="message-content"
                      dangerouslySetInnerHTML={{
                        __html: renderMessageHtml(
                          message.content || (chatLoading && message.role === "assistant" ? "正在生成..." : ""),
                        ),
                      }}
                    />
                  </div>
                  {message.citations?.length ? (
                    <div className="message-citations">
                      <div className="message-citation-bar">
                        <div className="message-footnote">{message.citations.length} 条依据</div>
                        <button
                          className="citation-toggle"
                          onClick={() => toggleCitationMessage(message.id)}
                          type="button"
                        >
                          {expandedCitationMessages[message.id] ? "收起" : "展开"}
                        </button>
                      </div>
                      {expandedCitationMessages[message.id] ? (
                        <div className="citation-list">
                          {message.citations.map((citation, index) => (
                            <div
                              className="citation-chip"
                              key={citation.chunk_id ?? `${citation.title ?? "citation"}-${index}`}
                            >
                              <strong>{formatRetrieveHitTitle(sources, citation)}</strong>
                              <span>{formatCitationMeta(sources, citation)}</span>
                              {renderCitationPreview(citation)}
                            </div>
                          ))}
                        </div>
                      ) : null}
                    </div>
                  ) : null}
                </article>
              ))}
            </div>

            {pendingUploadSection}

            <form className="composer" onSubmit={sendChat}>
              <input
                accept="application/pdf,.pdf"
                className="hidden-input"
                onChange={handlePdfSelected}
                ref={fileInputRef}
                type="file"
              />
              <button className="icon-button" onClick={triggerUploadPicker} type="button">
                上传 PDF
              </button>
              <textarea
                placeholder={
                  activeSpaceId
                    ? "问一个需要资料证据支撑的问题..."
                    : "先直接聊天；需要资料时再创建 Space 并上传 PDF..."
                }
                value={chatInput}
                onChange={(event) => setChatInput(event.target.value)}
                onCompositionStart={() => {
                  composingRef.current = true;
                }}
                onCompositionEnd={() => {
                  composingRef.current = false;
                }}
                onKeyDown={handleComposerKeyDown}
              />
              <div className="composer-actions">
                {chatLoading ? (
                  <button className="ghost-button" onClick={stopChat} type="button">
                    停止
                  </button>
                ) : null}
                <button disabled={chatLoading || !chatInput.trim()} type="submit">
                  {chatLoading ? "生成中..." : "发送"}
                </button>
              </div>
            </form>
          </section>
        ) : (
          <section className="library-layout">
            <input
              accept="application/pdf,.pdf"
              className="hidden-input"
              onChange={handlePdfSelected}
              ref={fileInputRef}
              type="file"
            />
            <section className="library-main">
              <section className="library-toolbar-panel">
                <div className="library-toolbar">
                  <div className="library-toolbar-head">
                    <div>
                      <h3>当前导入资料</h3>
                    </div>
                    <div className="panel-actions">
                      <span>{sources.length} items</span>
                      <button className="ghost-button" onClick={triggerUploadPicker} type="button">
                        上传 PDF
                      </button>
                    </div>
                  </div>
                  {sources.length === 0 ? <p className="muted">这个 Space 还没有资料。现在就可以上传第一份 PDF。</p> : null}
                  <div className="library-source-list">
                    {sources.map((source) => (
                      <button
                        className={source.source_id === activeSourceId ? "source-card active" : "source-card"}
                        key={source.source_id}
                        onClick={() => selectLibrarySource(source.source_id)}
                        type="button"
                      >
                        <div>
                          <strong>{source.title}</strong>
                          <span>{source.status} · {source.source_type}</span>
                          <small>{source.metadata.original_filename || source.uri}</small>
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
                {pendingUploadSection}
              </section>

              <section className="library-detail-grid">
                <section className="panel library-retrieval-panel">
                  <div className="library-panel-head">
                    <div className="panel-heading">
                      <div>
                        <h3>检索效果</h3>
                      </div>
                      {retrieveSummary ? <span>{retrieveSummary}</span> : null}
                    </div>
                    <form className="stack-form" onSubmit={runRetrievePreview}>
                      <input
                        placeholder="输入一个想验证检索效果的问题"
                        value={retrieveQuery}
                        onChange={(event) => setRetrieveQuery(event.target.value)}
                      />
                      <button disabled={!retrieveQuery.trim() || retrieveLoading}>
                        {retrieveLoading ? "检索中..." : "运行检索预览"}
                      </button>
                    </form>
                  </div>
                  <div className="library-panel-body">
                    <div className="hit-list">
                      {retrieveHits.map((hit, index) => (
                        <button
                          className={hit.chunk_id === focusedChunkId ? "hit-card active" : "hit-card"}
                          key={hit.chunk_id ?? `${hit.title ?? "hit"}-${index}`}
                          onClick={() => focusRetrieveHit(hit)}
                          type="button"
                        >
                          <strong>{formatRetrieveHitTitle(sources, hit)}</strong>
                          <span>{formatRetrieveHitMeta(sources, hit, sources.length > 1)}</span>
                          {renderRetrieveHitPreview(hit)}
                        </button>
                      ))}
                      {!retrieveHits.length ? <p className="muted">先运行一次检索预览，再查看命中片段和分数。</p> : null}
                    </div>
                  </div>
                </section>

                <section className="panel library-chunk-panel" ref={chunkPanelRef}>
                  <div className="library-panel-head">
                    <div className="panel-heading">
                      <div>
                        <h3>分块预览</h3>
                      </div>
                      {activeSourceId ? <span>{sourceChunks.length} chunks</span> : null}
                    </div>
                  </div>
                  <div className="library-panel-body">
                    {!activeSourceId ? <p className="muted">先选择一份资料，再查看解析后的 chunk。</p> : null}
                    {sourceChunksLoading ? <p className="muted">正在加载 chunk 预览...</p> : null}
                    {!sourceChunksLoading && activeSourceId ? (
                      <div className="chunk-list">
                        {sourceChunks.map((chunk, index) => (
                          <article
                            className={chunk.chunk_id === focusedChunkId ? "chunk-card active" : "chunk-card"}
                            key={chunk.chunk_id}
                            ref={(node) => {
                              chunkRefs.current[chunk.chunk_id] = node;
                            }}
                          >
                            <div className="chunk-meta">
                              <strong>{chunk.title || `Chunk ${index + 1}`}</strong>
                              <span>{formatChunkMeta(chunk, index)}</span>
                            </div>
                            {renderChunkPreview(chunk)}
                          </article>
                        ))}
                        {sourceChunks.length === 0 ? <p className="muted">当前资料还没有可预览的 chunk。</p> : null}
                      </div>
                    ) : null}
                  </div>
                </section>
              </section>
            </section>
          </section>
        )}
      </main>
    </div>
  );
}

function activeSpaceStorageKey() {
  return "zhishu-active-space";
}

function sessionStorageKey(spaceId: string) {
  return `zhishu-session:${spaceId || "default"}`;
}

function inferTitleFromFilename(filename: string) {
  return filename.replace(/\.pdf$/i, "").replace(/[_-]+/g, " ").trim() || "Untitled PDF";
}

function serializeHistory(messages: ChatMessage[]): DirectChatHistoryItem[] {
  return messages
    .filter((message) => message.content.trim())
    .map((message) => ({
      role: message.role,
      content: message.content.trim(),
    }));
}

function summarizeSessionPreview(session: ChatSession) {
  const trimmed = (session.summary || "").trim();
  if (!trimmed) return "恢复这轮资料对话";
  if (trimmed.startsWith("{")) {
    try {
      const parsed = JSON.parse(trimmed) as {
        topic?: string;
        current_focus?: string;
        known_facts?: string[];
      };
      const parts = [parsed.topic, parsed.current_focus, parsed.known_facts?.[0]]
        .map((item) => (item || "").trim())
        .filter(Boolean);
      if (parts.length > 0) {
        return truncateText(parts.join(" · "), 78);
      }
    } catch {
      // ignore
    }
  }
  return truncateText(trimmed.replace(/\s+/g, " "), 78);
}

function parseStoredCitations(metadata?: Record<string, string>) {
  const raw = metadata?.citations;
  if (!raw) return undefined;
  try {
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as RetrieveHit[]) : undefined;
  } catch {
    return undefined;
  }
}

function truncateText(value: string, limit: number) {
  if (value.length <= limit) return value;
  return `${value.slice(0, limit - 1).trimEnd()}…`;
}

function formatScore(score: unknown) {
  if (typeof score !== "number") return "score: -";
  return `score: ${score.toFixed(3)}`;
}

function formatChunkMeta(chunk: Chunk, index: number) {
  const page = typeof chunk.page_no === "number" ? `第 ${chunk.page_no} 页` : "页码未知";
  const section = chunk.section_path?.filter(Boolean).join(" / ");
  const kind = formatChunkKindLabel(chunkKind(chunk));
  return [kind, section || `Chunk ${index + 1}`, page].join(" · ");
}

function activeSourceLabel(sources: Source[], sourceId: string) {
  return sources.find((source) => source.source_id === sourceId)?.title || "当前资料";
}

function formatRetrieveHitTitle(sources: Source[], hit: RetrieveHit) {
  const sourceTitle = sourceTitleByHit(sources, hit);
  const sectionPath = normalizeSectionPath(hit.section_path);
  const rawTitle = String(hit.title || "").trim();
  const generic = isGenericHitTitle(rawTitle);
  if (sectionPath.length > 0) {
    return sectionPath[sectionPath.length - 1];
  }
  if (!generic && rawTitle) {
    return rawTitle;
  }
  return sourceTitle || "命中片段";
}

function formatRetrieveHitMeta(sources: Source[], hit: RetrieveHit, showSource: boolean) {
  const parts: string[] = [];
  const sourceTitle = sourceTitleByHit(sources, hit);
  const sectionPath = normalizeSectionPath(hit.section_path);
  if (showSource && sourceTitle) {
    parts.push(sourceTitle);
  }
  if (sectionPath.length > 0) {
    parts.push(sectionPath.join(" / "));
  }
  parts.push(formatScore(hit.score));
  return parts.join(" · ");
}

function formatCitationMeta(sources: Source[], hit: RetrieveHit) {
  const sourceTitle = sourceTitleByHit(sources, hit);
  const sectionPath = normalizeSectionPath(hit.section_path);
  const page = typeof hit.page_no === "number" ? `第 ${hit.page_no} 页` : "";
  const kind = formatChunkKindLabel(hitKind(hit));
  return [sourceTitle, kind, sectionPath.join(" / "), page].filter(Boolean).join(" · ");
}

function sourceTitleByHit(sources: Source[], hit: RetrieveHit) {
  const sourceId = typeof hit.source_id === "string" ? hit.source_id : "";
  return sources.find((source) => source.source_id === sourceId)?.title || "";
}

function renderRetrieveHitPreview(hit: RetrieveHit) {
  const kind = hitKind(hit);
  if (kind === "table") {
    return (
      <div className="hit-preview hit-preview-table">
        <span className="hit-type-badge">表格</span>
        <p>{tableSummaryFromMetadata(hit.metadata, hit.snippet || hit.text || "命中了表格块。")}</p>
      </div>
    );
  }
  if (kind === "image") {
    return (
      <div className="hit-preview hit-preview-media">
        <span className="hit-type-badge">多媒体</span>
        <p>{mediaSummaryFromMetadata(hit.metadata, hit.snippet || hit.text || "命中了图片/图表块。")}</p>
      </div>
    );
  }
  return <p>{String(hit.snippet || hit.text || "没有返回片段。")}</p>;
}

function renderCitationPreview(hit: RetrieveHit) {
  const kind = hitKind(hit);
  if (kind === "table") {
    const tableHtml = resolveTableHtml(hit.metadata);
    return (
      <div className="citation-preview">
        {tableHtml ? (
          <div
            className="citation-table-shell"
            dangerouslySetInnerHTML={{ __html: sanitizeTableHtml(tableHtml) }}
          />
        ) : (
          <p>{tableSummaryFromMetadata(hit.metadata, String(hit.snippet || hit.text || "命中了表格块。"))}</p>
        )}
      </div>
    );
  }
  if (kind === "image") {
    const sourceId = typeof hit.source_id === "string" ? hit.source_id : "";
    const assetRef = firstAssetRef(hit.metadata);
    const assetUrl = sourceId && assetRef ? api.sourceAssetUrl(sourceId, assetRef) : "";
    return (
      <div className="citation-preview">
        {assetUrl ? (
          <div className="citation-image-shell">
            <img
              alt={String(hit.text || hit.title || "citation media")}
              className="citation-image"
              src={assetUrl}
            />
          </div>
        ) : null}
        <p>{mediaSummaryFromMetadata(hit.metadata, String(hit.snippet || hit.text || "命中了图片/图表块。"))}</p>
      </div>
    );
  }
  return (
    <div className="citation-preview">
      <p>{String(hit.snippet || hit.text || "没有返回依据摘要。")}</p>
    </div>
  );
}

function renderChunkPreview(chunk: Chunk) {
  const kind = chunkKind(chunk);
  if (kind === "table") {
    const tableHtml = resolveTableHtml(chunk.metadata);
    const caption = tableCaption(chunk.metadata);
    return (
      <div className="chunk-content">
        {caption ? <div className="media-caption">{caption}</div> : null}
        {tableHtml ? (
          <div
            className="chunk-table-shell"
            dangerouslySetInnerHTML={{ __html: sanitizeTableHtml(tableHtml) }}
          />
        ) : (
          <div
            className="chunk-content"
            dangerouslySetInnerHTML={{
              __html: renderMessageHtml(String(chunk.text || "这个表格块没有正文。")),
            }}
          />
        )}
        {tableFootnote(chunk.metadata) ? (
          <div className="media-footnote">{tableFootnote(chunk.metadata)}</div>
        ) : null}
      </div>
    );
  }

  if (kind === "image") {
    const assetRef = firstAssetRef(chunk.metadata);
    const assetUrl = chunk.source_id && assetRef ? api.sourceAssetUrl(chunk.source_id, assetRef) : "";
    return (
      <div className="chunk-content">
        <div className="media-card">
          <div className="media-card-head">
            <span className="media-kind">{imageKindLabel(chunk.metadata)}</span>
            <span>{assetRefSummary(chunk.metadata)}</span>
          </div>
          {assetUrl ? (
            <div className="media-preview-shell">
              <img alt={String(chunk.text || chunk.title || "media preview")} className="media-preview-image" src={assetUrl} />
            </div>
          ) : null}
          <div
            className="media-card-body"
            dangerouslySetInnerHTML={{
              __html: renderMessageHtml(String(chunk.text || "这个媒体块没有可展示说明。")),
            }}
          />
        </div>
      </div>
    );
  }

  return (
    <div
      className="chunk-content"
      dangerouslySetInnerHTML={{
        __html: renderMessageHtml(chunk.text || "这个 chunk 没有正文。"),
      }}
    />
  );
}

function chunkKind(chunk: Chunk): ChunkKind {
  const docType = String(chunk.metadata?.doc_type || "").trim().toLowerCase();
  if (docType === "table") return "table";
  if (docType === "image") return "image";
  return "text";
}

function hitKind(hit: RetrieveHit): ChunkKind {
  const metadata = isRecord(hit.metadata) ? hit.metadata : {};
  const docType = String(metadata.doc_type || "").trim().toLowerCase();
  if (docType === "table") return "table";
  if (docType === "image") return "image";
  return "text";
}

function formatChunkKindLabel(kind: ChunkKind) {
  if (kind === "table") return "表格块";
  if (kind === "image") return "媒体块";
  return "文本块";
}

function resolveTableHtml(metadata: unknown) {
  if (!isRecord(metadata)) return "";
  const html = metadata.table_html ?? metadata.html ?? metadata.table_body;
  return typeof html === "string" ? html.trim() : "";
}

function tableCaption(metadata: unknown) {
  if (!isRecord(metadata)) return "";
  const value = metadata.table_caption;
  if (Array.isArray(value)) {
    return value.map((item) => String(item || "").trim()).filter(Boolean).join(" ");
  }
  if (typeof value === "string") {
    return value.trim();
  }
  return "";
}

function tableFootnote(metadata: unknown) {
  if (!isRecord(metadata)) return "";
  const value = metadata.table_footnote;
  if (Array.isArray(value)) {
    return value.map((item) => String(item || "").trim()).filter(Boolean).join(" ");
  }
  if (typeof value === "string") {
    return value.trim();
  }
  return "";
}

function tableSummaryFromMetadata(metadata: unknown, fallback: string) {
  const caption = tableCaption(metadata);
  if (caption) return caption;
  return truncateText(String(fallback || "命中了表格块。").replace(/\s+/g, " "), 180);
}

function mediaSummaryFromMetadata(metadata: unknown, fallback: string) {
  const figureKind = imageKindLabel(metadata);
  const asset = assetRefSummary(metadata);
  const base = truncateText(String(fallback || "命中了图片/图表块。").replace(/\s+/g, " "), 180);
  return [figureKind, asset, base].filter(Boolean).join(" · ");
}

function imageKindLabel(metadata: unknown) {
  if (!isRecord(metadata)) return "图像";
  const blockType = String(metadata.media_block_type || metadata.figure_kind || "").trim();
  if (!blockType) return "图像";
  if (blockType === "chart") return "图表";
  if (blockType === "figure") return "插图";
  if (blockType === "image") return "图片";
  return blockType;
}

function assetRefSummary(metadata: unknown) {
  if (!isRecord(metadata)) return "";
  const refs = metadata.asset_refs;
  if (!Array.isArray(refs) || refs.length === 0) return "未暴露图片 URL";
  return refs.map((item) => String(item || "").trim()).filter(Boolean).join(", ");
}

function firstAssetRef(metadata: unknown) {
  if (!isRecord(metadata)) return "";
  const refs = metadata.asset_refs;
  if (!Array.isArray(refs) || refs.length === 0) return "";
  return String(refs[0] || "").trim();
}

function sanitizeTableHtml(html: string) {
  const trimmed = html.trim();
  if (!trimmed) return "";
  if (trimmed.includes("<table")) {
    return `<div class="md-table">${trimmed}</div>`;
  }
  return renderMessageHtml(trimmed);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function normalizeSectionPath(value: unknown) {
  if (!Array.isArray(value)) return [];
  return value
    .map((item) => String(item || "").trim())
    .filter(Boolean);
}

function isGenericHitTitle(value: string) {
  const normalized = value.trim().toLowerCase();
  return !normalized || normalized === "article" || normalized === "untitled";
}

function errorMessage(error: unknown) {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return String(error);
}

export default App;
