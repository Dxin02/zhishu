import { FormEvent, useEffect, useState } from "react";

import { api, ApiError } from "./api/client";
import type { ChatResponse, RetrieveHit, RetrievePreview, Source, Space } from "./api/types";

type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: RetrieveHit[];
};

type ImportMode = "markdown" | "web";
type RetrievalMode = "lexical" | "milvus" | "auto";

const emptyImport = {
  title: "",
  content: "",
  uri: "",
  tags: "",
};

function App() {
  const [spaces, setSpaces] = useState<Space[]>([]);
  const [activeSpaceId, setActiveSpaceId] = useState("");
  const [sources, setSources] = useState<Source[]>([]);
  const [health, setHealth] = useState("检测中");
  const [notice, setNotice] = useState("");
  const [spaceForm, setSpaceForm] = useState({ name: "", description: "" });
  const [importMode, setImportMode] = useState<ImportMode>("markdown");
  const [importForm, setImportForm] = useState(emptyImport);
  const [previewQuery, setPreviewQuery] = useState("这批资料最核心的证据是什么？");
  const [retrievalMode, setRetrievalMode] = useState<RetrievalMode>("auto");
  const [preview, setPreview] = useState<RetrievePreview | null>(null);
  const [chatInput, setChatInput] = useState("");
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [sessionId, setSessionId] = useState<string>(() => localStorage.getItem("zhishu-session") ?? "");
  const [busy, setBusy] = useState("");

  const activeSpace = spaces.find((space) => space.space_id === activeSpaceId) ?? null;
  const activeKbId = activeSpace?.default_kb?.kb_id ?? "";

  useEffect(() => {
    void bootstrap();
  }, []);

  useEffect(() => {
    if (!activeSpaceId) return;
    void loadSpaceSources(activeSpaceId);
  }, [activeSpaceId]);

  useEffect(() => {
    if (!activeSpaceId || !sessionId) return;
    void restoreSession(activeSpaceId, sessionId);
  }, [activeSpaceId, sessionId]);

  async function bootstrap() {
    try {
      const [healthPayload, spaceList] = await Promise.all([api.health(), api.listSpaces()]);
      setHealth(`${healthPayload.service ?? "zhishu"} · ${healthPayload.status}`);
      setSpaces(spaceList);
      setActiveSpaceId((current) => current || spaceList[0]?.space_id || "");
    } catch (error) {
      setHealth("API 未连接");
      setNotice(errorMessage(error));
    }
  }

  async function loadSpaceSources(spaceId: string) {
    try {
      setSources(await api.listSourcesBySpace(spaceId));
    } catch (error) {
      setNotice(errorMessage(error));
    }
  }

  async function restoreSession(spaceId: string, nextSessionId: string) {
    try {
      const detail = await api.getChatSession(spaceId, nextSessionId);
      setChatMessages(
        detail.messages.map((message, index) => ({
          id: `${message.role}-${message.created_at}-${index}`,
          role: message.role === "assistant" ? "assistant" : "user",
          content: message.content,
        })),
      );
    } catch {
      // Ignore missing sessions on refresh.
    }
  }

  async function createSpace(event: FormEvent) {
    event.preventDefault();
    if (!spaceForm.name.trim()) return;
    setBusy("space");
    try {
      const space = await api.createSpace({
        name: spaceForm.name.trim(),
        description: spaceForm.description.trim(),
      });
      setSpaces((current) => [space, ...current]);
      setActiveSpaceId(space.space_id);
      setSpaceForm({ name: "", description: "" });
      setNotice("Space 已创建，并自动附带默认知识库。");
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function importSource(event: FormEvent) {
    event.preventDefault();
    if (!activeKbId || !importForm.title.trim()) return;
    if (importMode !== "web" && !importForm.content.trim()) return;
    setBusy("import");
    try {
      const source = await api.importSource(activeKbId, {
        source_type: importMode,
        title: importForm.title.trim(),
        uri: importMode === "web" ? importForm.uri.trim() || null : null,
        content: importForm.content,
        tags: splitTags(importForm.tags),
        metadata: { imported_from: "apps/web" },
      });
      setSources((current) => [source, ...current]);
      setImportForm(emptyImport);
      setNotice("资料已导入，后端会自动解析、切块并索引。");
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function deleteSource(sourceId: string) {
    setBusy(sourceId);
    try {
      await api.deleteSource(sourceId);
      setSources((current) => current.filter((source) => source.source_id !== sourceId));
      setNotice("资料已删除。");
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function runPreview(event: FormEvent) {
    event.preventDefault();
    if (!activeSpaceId || !previewQuery.trim()) return;
    setBusy("preview");
    try {
      setPreview(
        await api.retrievePreview(activeSpaceId, {
          query: previewQuery.trim(),
          top_k: 5,
          kb_ids: activeKbId ? [activeKbId] : [],
          retrieval_mode: retrievalMode,
        }),
      );
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function sendChat(event: FormEvent) {
    event.preventDefault();
    if (!activeSpaceId || !chatInput.trim() || chatLoading) return;
    const query = chatInput.trim();
    const userMessage: ChatMessage = { id: crypto.randomUUID(), role: "user", content: query };
    const assistantId = crypto.randomUUID();
    setChatMessages((current) => [
      ...current,
      userMessage,
      { id: assistantId, role: "assistant", content: "正在检索证据并组织回答..." },
    ]);
    setChatInput("");
    setChatLoading(true);

    try {
      const response = await api.chat(activeSpaceId, {
        query,
        session_id: sessionId || undefined,
        kb_ids: activeKbId ? [activeKbId] : [],
        top_k: 5,
      });
      setChatMessages((current) =>
        current.map((message) =>
          message.id === assistantId
            ? { ...message, content: chatText(response), citations: response.citations }
            : message,
        ),
      );
      persistSession(response);
    } catch (error) {
      setChatMessages((current) =>
        current.map((message) =>
          message.id === assistantId ? { ...message, content: `请求失败：${errorMessage(error)}` } : message,
        ),
      );
    } finally {
      setChatLoading(false);
    }
  }

  function persistSession(response: ChatResponse) {
    if (response.session_id) {
      setSessionId(response.session_id);
      localStorage.setItem("zhishu-session", response.session_id);
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">枢</div>
          <div>
            <h1>知枢</h1>
            <p>Space / KB Console</p>
          </div>
        </div>
        <div className="status-line">
          <span className={health.includes("ok") ? "status-dot ok" : "status-dot"} />
          {health}
        </div>
        <form className="topic-form" onSubmit={createSpace}>
          <label>新建 Space</label>
          <input
            placeholder="例如：考研政治"
            value={spaceForm.name}
            onChange={(event) => setSpaceForm({ ...spaceForm, name: event.target.value })}
          />
          <textarea
            placeholder="用途 / 学习目标"
            value={spaceForm.description}
            onChange={(event) => setSpaceForm({ ...spaceForm, description: event.target.value })}
          />
          <button disabled={busy === "space"}>创建 Space</button>
        </form>
        <nav className="topic-list" aria-label="space 列表">
          <span className="eyebrow">Spaces</span>
          {spaces.length === 0 ? <p className="muted">还没有 space，先创建一个。</p> : null}
          {spaces.map((space) => (
            <button
              className={space.space_id === activeSpaceId ? "topic-item active" : "topic-item"}
              key={space.space_id}
              onClick={() => setActiveSpaceId(space.space_id)}
            >
              <strong>{space.name}</strong>
              <small>{space.default_kb?.name ?? "无默认知识库"}</small>
            </button>
          ))}
        </nav>
      </aside>

      <main className="workspace">
        <header className="topbar">
          <div>
            <span className="eyebrow">Knowledge Instrument</span>
            <h2>{activeSpace?.name ?? "知枢管理台"}</h2>
            <p>{activeSpace?.description || "围绕 space / kb / source / session 的最小主线。"}</p>
          </div>
          <div className="session-chip">Session {sessionId || "pending"}</div>
        </header>

        {notice ? (
          <div className="notice" role="status">
            {notice}
            <button onClick={() => setNotice("")}>关闭</button>
          </div>
        ) : null}

        <section className="grid-two">
          <section className="panel import-panel">
            <div className="panel-heading">
              <div>
                <span className="eyebrow">Ingestion</span>
                <h3>资料导入</h3>
              </div>
              <div className="tabs">
                <button className={importMode === "markdown" ? "active" : ""} onClick={() => setImportMode("markdown")}>
                  Markdown
                </button>
                <button className={importMode === "web" ? "active" : ""} onClick={() => setImportMode("web")}>
                  Web
                </button>
              </div>
            </div>
            <form onSubmit={importSource}>
              <input
                placeholder="资料标题"
                value={importForm.title}
                onChange={(event) => setImportForm({ ...importForm, title: event.target.value })}
              />
              {importMode === "web" ? (
                <input
                  placeholder="原始 URL"
                  value={importForm.uri}
                  onChange={(event) => setImportForm({ ...importForm, uri: event.target.value })}
                />
              ) : null}
              <textarea
                className="source-text"
                placeholder={importMode === "web" ? "粘贴网页正文 / HTML" : "粘贴 Markdown 内容"}
                value={importForm.content}
                onChange={(event) => setImportForm({ ...importForm, content: event.target.value })}
              />
              <input
                placeholder="标签，用逗号分隔"
                value={importForm.tags}
                onChange={(event) => setImportForm({ ...importForm, tags: event.target.value })}
              />
              <button disabled={!activeKbId || busy === "import"}>导入并自动索引</button>
            </form>
          </section>

          <section className="panel sources-panel">
            <div className="panel-heading">
              <div>
                <span className="eyebrow">Sources</span>
                <h3>资料列表</h3>
              </div>
              <span>{sources.length} items</span>
            </div>
            <div className="source-list">
              {sources.map((source) => (
                <article className="source-card" key={source.source_id}>
                  <div>
                    <strong>{source.title}</strong>
                    <span>{source.source_type} · {source.status}</span>
                    <small>{source.uri}</small>
                  </div>
                  <div className="card-actions">
                    <button className="danger" onClick={() => deleteSource(source.source_id)} disabled={busy === source.source_id}>
                      删除
                    </button>
                  </div>
                </article>
              ))}
              {sources.length === 0 ? <p className="muted">当前 space 还没有资料。</p> : null}
            </div>
          </section>
        </section>

        <section className="grid-two lower">
          <section className="panel retrieval-panel">
            <div className="panel-heading">
              <div>
                <span className="eyebrow">Retrieval Lab</span>
                <h3>检索预览</h3>
              </div>
            </div>
            <form className="query-row" onSubmit={runPreview}>
              <select value={retrievalMode} onChange={(event) => setRetrievalMode(event.target.value as RetrievalMode)}>
                <option value="auto">Auto</option>
                <option value="lexical">Lexical</option>
                <option value="milvus">Milvus</option>
              </select>
              <input value={previewQuery} onChange={(event) => setPreviewQuery(event.target.value)} />
              <button disabled={!activeSpaceId || busy === "preview"}>预览</button>
            </form>
            <div className="hit-columns">
              <HitColumn title="Dense" hits={preview?.dense_hits ?? []} scoreKey="dense_score" />
              <HitColumn title="Sparse" hits={preview?.sparse_hits ?? []} scoreKey="sparse_score" />
              <HitColumn
                title="Reranked"
                hits={preview?.reranked_hits ?? preview?.hits ?? []}
                scoreKey="rerank_score"
              />
            </div>
          </section>

          <section className="panel chat-panel">
            <div className="panel-heading">
              <div>
                <span className="eyebrow">Grounded Chat</span>
                <h3>检索对话</h3>
              </div>
              {chatLoading ? <span className="thinking">思考中</span> : null}
            </div>
            <div className="messages">
              {chatMessages.length === 0 ? (
                <p className="muted">提问后只会基于当前 space 的检索证据作答。</p>
              ) : null}
              {chatMessages.map((message) => (
                <article className={`message ${message.role}`} key={message.id}>
                  <span>{message.role === "user" ? "你" : "知枢"}</span>
                  <p>{message.content}</p>
                  {message.citations?.length ? <small>{message.citations.length} 条引用证据</small> : null}
                </article>
              ))}
            </div>
            <form className="chat-input" onSubmit={sendChat}>
              <textarea
                placeholder="问一个需要证据支撑的问题..."
                value={chatInput}
                onChange={(event) => setChatInput(event.target.value)}
              />
              <button disabled={!activeSpaceId || chatLoading}>发送</button>
            </form>
          </section>
        </section>
      </main>
    </div>
  );
}

function HitColumn({ title, hits, scoreKey }: { title: string; hits: RetrieveHit[]; scoreKey: keyof RetrieveHit }) {
  return (
    <div className="hit-column">
      <h4>{title}</h4>
      {hits.slice(0, 4).map((hit, index) => (
        <article className="hit-card" key={`${hit.chunk_id ?? hit.source_id ?? index}-${index}`}>
          <strong>{hit.title || hit.citation_anchor || `命中 ${index + 1}`}</strong>
          <p>{String(hit.snippet ?? hit.text ?? "").slice(0, 150) || "后端未返回文本摘要。"}</p>
          <small>{String(hit.explanation ?? "")}</small>
          <small>score {Number(hit[scoreKey] ?? hit.score ?? 0).toFixed(3)}</small>
        </article>
      ))}
      {hits.length === 0 ? <p className="muted">等待预览结果。</p> : null}
    </div>
  );
}

function splitTags(value: string) {
  return value.split(/[,，]/).map((tag) => tag.trim()).filter(Boolean);
}

function chatText(response: ChatResponse) {
  return response.answer || response.content || response.message || "后端返回了空回答。";
}

function errorMessage(error: unknown) {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return String(error);
}

export default App;
