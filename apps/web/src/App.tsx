import { FormEvent, useEffect, useRef, useState } from "react";

import { api, ApiError } from "./api/client";
import type {
  ChatResponse,
  Report,
  RetrieveHit,
  RetrievePreview,
  Source,
  Topic,
  TopicMemory
} from "./api/types";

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
  tags: ""
};

function App() {
  const [topics, setTopics] = useState<Topic[]>([]);
  const [activeTopicId, setActiveTopicId] = useState<string>("");
  const [sources, setSources] = useState<Source[]>([]);
  const [health, setHealth] = useState("检测中");
  const [notice, setNotice] = useState("");
  const [topicForm, setTopicForm] = useState({ name: "", description: "", tags: "" });
  const [importMode, setImportMode] = useState<ImportMode>("markdown");
  const [importForm, setImportForm] = useState(emptyImport);
  const [previewQuery, setPreviewQuery] = useState("这批资料最核心的证据是什么？");
  const [retrievalMode, setRetrievalMode] = useState<RetrievalMode>("auto");
  const [preview, setPreview] = useState<RetrievePreview | null>(null);
  const [chatInput, setChatInput] = useState("");
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [sessionId, setSessionId] = useState<string>(() => localStorage.getItem("zhishu-session") ?? "");
  const [memory, setMemory] = useState<TopicMemory | null>(null);
  const [reports, setReports] = useState<Report[]>([]);
  const [busy, setBusy] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);

  const activeTopic = topics.find((topic) => topic.topic_id === activeTopicId);

  useEffect(() => {
    void bootstrap();
  }, []);

  useEffect(() => {
    if (!activeTopicId) return;
    void loadTopicData(activeTopicId);
  }, [activeTopicId]);

  useEffect(() => {
    if (!activeTopicId || !sessionId) return;
    void restoreSession(activeTopicId, sessionId);
  }, [activeTopicId, sessionId]);

  async function bootstrap() {
    try {
      const [healthPayload, topicList] = await Promise.all([api.health(), api.listTopics()]);
      setHealth(`${healthPayload.service ?? "zhishu"} · ${healthPayload.status}`);
      setTopics(topicList);
      setActiveTopicId((current) => current || topicList[0]?.topic_id || "");
    } catch (error) {
      setHealth("API 未连接");
      setNotice(errorMessage(error));
    }
  }

  async function loadTopicData(topicId: string) {
    try {
      const [sourceList, memoryPayload, reportList] = await Promise.all([
        api.listSources(topicId),
        api.memory(topicId).catch(() => null),
        api.reports(topicId).catch(() => [])
      ]);
      setSources(sourceList);
      setMemory(memoryPayload);
      setReports(reportList);
    } catch (error) {
      setNotice(errorMessage(error));
    }
  }

  async function restoreSession(topicId: string, nextSessionId: string) {
    try {
      const detail = await api.getChatSession(topicId, nextSessionId);
      setChatMessages(
        detail.messages.map((message, index) => ({
          id: `${message.role}-${message.created_at}-${index}`,
          role: message.role === "assistant" ? "assistant" : "user",
          content: message.content
        }))
      );
    } catch {
      // 旧 session 不存在时忽略，避免刷新页面后首屏报错。
    }
  }

  async function createTopic(event: FormEvent) {
    event.preventDefault();
    if (!topicForm.name.trim()) return;
    setBusy("topic");
    try {
      const topic = await api.createTopic({
        name: topicForm.name.trim(),
        description: topicForm.description.trim(),
        tags: splitTags(topicForm.tags)
      });
      setTopics((current) => [topic, ...current]);
      setActiveTopicId(topic.topic_id);
      setTopicForm({ name: "", description: "", tags: "" });
      setNotice("主题已创建");
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function importSource(event: FormEvent) {
    event.preventDefault();
    if (!activeTopicId || !importForm.title.trim() || !importForm.content.trim()) return;
    setBusy("import");
    try {
      const source = await api.importSource({
        topic_id: activeTopicId,
        source_type: importMode,
        title: importForm.title.trim(),
        uri: importMode === "web" ? importForm.uri.trim() : null,
        content: importForm.content,
        tags: splitTags(importForm.tags),
        metadata: { imported_from: "apps/web demo" }
      });
      setSources((current) => [source, ...current]);
      setImportForm(emptyImport);
      setNotice("资料已导入并切片");
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function handleDrop(event: React.DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    const file = event.dataTransfer.files[0];
    if (!file) return;
    await readUpload(file);
  }

  async function handleFileSelect(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    await readUpload(file);
    event.target.value = "";
  }

  async function readUpload(file: File) {
    if (file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf")) {
      setNotice("PDF 解析接入中：当前 demo 请先粘贴 Markdown 或网页正文。");
      return;
    }
    const text = await file.text();
    setImportMode("markdown");
    setImportForm((current) => ({
      ...current,
      title: current.title || file.name.replace(/\.[^.]+$/, ""),
      content: text
    }));
    setNotice("文件已读取为 Markdown 文本，确认后导入。");
  }

  async function deleteSource(sourceId: string) {
    setBusy(sourceId);
    try {
      await api.deleteSource(sourceId);
      setSources((current) => current.filter((source) => source.source_id !== sourceId));
      setNotice("资料已删除");
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function indexSource(sourceId: string) {
    setBusy(sourceId);
    try {
      const result = await api.indexSource(sourceId);
      setNotice(`索引完成：${result.indexed_chunk_count} 个 chunk 写入 ${result.collection_name}`);
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function runPreview(event: FormEvent) {
    event.preventDefault();
    if (!activeTopicId || !previewQuery.trim()) return;
    setBusy("preview");
    try {
      const result = await api.retrievePreview(activeTopicId, {
        query: previewQuery.trim(),
        top_k: 5,
        retrieval_mode: retrievalMode
      });
      setPreview(result);
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function sendChat(event: FormEvent) {
    event.preventDefault();
    if (!activeTopicId || !chatInput.trim() || chatLoading) return;
    const query = chatInput.trim();
    const userMessage: ChatMessage = { id: crypto.randomUUID(), role: "user", content: query };
    const assistantId = crypto.randomUUID();
    setChatMessages((current) => [
      ...current,
      userMessage,
      { id: assistantId, role: "assistant", content: "正在检索证据并组织回答..." }
    ]);
    setChatInput("");
    setChatLoading(true);

    try {
      let streamed = "";
      const response = await api
        .streamChat(activeTopicId, { query, session_id: sessionId || undefined, top_k: 5 }, (token) => {
          streamed += token;
          setChatMessages((current) =>
            current.map((message) =>
              message.id === assistantId ? { ...message, content: streamed } : message
            )
          );
        })
        .catch(async () => {
          const fallback = await api.chat(activeTopicId, {
            query,
            session_id: sessionId || undefined,
            top_k: 5
          });
          setChatMessages((current) =>
            current.map((message) =>
              message.id === assistantId
                ? { ...message, content: chatText(fallback), citations: fallback.citations }
                : message
            )
          );
          return fallback;
        });
      setChatMessages((current) =>
        current.map((message) =>
          message.id === assistantId
            ? { ...message, content: chatText(response), citations: response.citations }
            : message
        )
      );
      persistSession(response);
    } catch (error) {
      setChatMessages((current) =>
        current.map((message) =>
          message.id === assistantId ? { ...message, content: `请求失败：${errorMessage(error)}` } : message
        )
      );
    } finally {
      setChatLoading(false);
    }
  }

  async function refreshMemory() {
    if (!activeTopicId) return;
    setBusy("memory");
    try {
      setMemory(await api.refreshMemory(activeTopicId));
      setNotice("主题记忆已刷新");
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function generateReport() {
    if (!activeTopicId) return;
    setBusy("report");
    try {
      const report = await api.generateReport(activeTopicId);
      setReports((current) => [report, ...current]);
      setNotice("阶段报告已生成");
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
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
            <p>Scholar-Pilot Console</p>
          </div>
        </div>
        <div className="status-line">
          <span className={health.includes("ok") ? "status-dot ok" : "status-dot"} />
          {health}
        </div>
        <form className="topic-form" onSubmit={createTopic}>
          <label>新建主题</label>
          <input
            placeholder="例如：RAG 评估方法"
            value={topicForm.name}
            onChange={(event) => setTopicForm({ ...topicForm, name: event.target.value })}
          />
          <textarea
            placeholder="研究目标 / 背景"
            value={topicForm.description}
            onChange={(event) => setTopicForm({ ...topicForm, description: event.target.value })}
          />
          <input
            placeholder="标签，用逗号分隔"
            value={topicForm.tags}
            onChange={(event) => setTopicForm({ ...topicForm, tags: event.target.value })}
          />
          <button disabled={busy === "topic"}>创建调查</button>
        </form>
        <nav className="topic-list" aria-label="主题列表">
          <span className="eyebrow">Active Topics</span>
          {topics.length === 0 ? <p className="muted">还没有主题，先创建一个调查。</p> : null}
          {topics.map((topic) => (
            <button
              className={topic.topic_id === activeTopicId ? "topic-item active" : "topic-item"}
              key={topic.topic_id}
              onClick={() => setActiveTopicId(topic.topic_id)}
            >
              <strong>{topic.name}</strong>
              <small>{topic.tags.join(" · ") || "未标注"}</small>
            </button>
          ))}
        </nav>
      </aside>

      <main className="workspace">
        <header className="topbar">
          <div>
            <span className="eyebrow">Knowledge Instrument</span>
            <h2>{activeTopic?.name ?? "知枢管理台 demo"}</h2>
          </div>
          <div className="session-chip">Session {sessionId || "local pending"}</div>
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
                <span className="eyebrow">Sources</span>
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
              <label
                className="drop-zone"
                onDragOver={(event) => event.preventDefault()}
                onDrop={handleDrop}
              >
                <input ref={fileInputRef} type="file" accept=".md,.markdown,.txt,.pdf" onChange={handleFileSelect} />
                <strong>拖拽 Markdown / 文本文件到这里</strong>
                <span>PDF 会提示“PDF 解析接入中”，不伪造上传状态。</span>
              </label>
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
                placeholder={importMode === "web" ? "粘贴网页 HTML / 正文" : "粘贴 Markdown 内容"}
                value={importForm.content}
                onChange={(event) => setImportForm({ ...importForm, content: event.target.value })}
              />
              <input
                placeholder="资料标签，用逗号分隔"
                value={importForm.tags}
                onChange={(event) => setImportForm({ ...importForm, tags: event.target.value })}
              />
              <button disabled={!activeTopicId || busy === "import"}>导入资料</button>
            </form>
          </section>

          <section className="panel sources-panel">
            <div className="panel-heading">
              <div>
                <span className="eyebrow">Library Cards</span>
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
                    <button onClick={() => indexSource(source.source_id)} disabled={busy === source.source_id}>
                      建索引
                    </button>
                    <button className="danger" onClick={() => deleteSource(source.source_id)} disabled={busy === source.source_id}>
                      删除
                    </button>
                  </div>
                </article>
              ))}
              {sources.length === 0 ? <p className="muted">当前主题还没有资料。</p> : null}
            </div>
          </section>
        </section>

        <section className="grid-two lower">
          <section className="panel retrieval-panel">
            <div className="panel-heading">
              <div>
                <span className="eyebrow">Retrieval Lab</span>
                <h3>检索实验室</h3>
              </div>
            </div>
            <div className="explainer">
              <p><strong>Dense</strong>：语义向量召回，适合概念相近但字面不同的问题。</p>
              <p><strong>Sparse</strong>：关键词/词法召回，适合专有名词、数字和原文短语。</p>
              <p><strong>Reranked</strong>：融合后重排结果，优先看它判断最终上下文质量。</p>
            </div>
            <form className="query-row" onSubmit={runPreview}>
              <select value={retrievalMode} onChange={(event) => setRetrievalMode(event.target.value as RetrievalMode)}>
                <option value="auto">Auto</option>
                <option value="lexical">Lexical</option>
                <option value="milvus">Milvus</option>
              </select>
              <input value={previewQuery} onChange={(event) => setPreviewQuery(event.target.value)} />
              <button disabled={!activeTopicId || busy === "preview"}>预览</button>
            </form>
            <div className="hit-columns">
              <HitColumn title="Dense 语义召回" hits={preview?.dense_hits ?? []} scoreKey="dense_score" />
              <HitColumn title="Sparse 词法召回" hits={preview?.sparse_hits ?? []} scoreKey="sparse_score" />
              <HitColumn title="Reranked 融合重排" hits={preview?.reranked_hits ?? preview?.hits ?? []} scoreKey="rerank_score" />
            </div>
          </section>

          <section className="panel chat-panel">
            <div className="panel-heading">
              <div>
                <span className="eyebrow">Grounded Chat</span>
                <h3>精读对话</h3>
              </div>
              {chatLoading ? <span className="thinking">思考中</span> : null}
            </div>
            <div className="messages">
              {chatMessages.length === 0 ? (
                <p className="muted">向知枢提问，回答会优先基于当前主题资料和检索证据。</p>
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
              <button disabled={!activeTopicId || chatLoading}>发送</button>
            </form>
          </section>
        </section>
      </main>

      <aside className="inspector">
        <section className="panel compact">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">Memory</span>
              <h3>主题记忆</h3>
            </div>
            <button onClick={refreshMemory} disabled={!activeTopicId || busy === "memory"}>刷新</button>
          </div>
          <p className="reading">{memorySummary(memory)}</p>
          {Array.isArray(memory?.core_concepts) ? (
            <ul className="plain-list">
              {memory.core_concepts.map((item) => <li key={item}>{item}</li>)}
            </ul>
          ) : null}
        </section>
        <section className="panel compact">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">Reports</span>
              <h3>阶段报告</h3>
            </div>
            <button onClick={generateReport} disabled={!activeTopicId || busy === "report"}>生成</button>
          </div>
          <div className="report-list">
            {reports.map((report, index) => (
              <article className="report-card" key={report.report_id ?? `${report.title}-${index}`}>
                <strong>{report.title || `阶段报告 ${index + 1}`}</strong>
                <p>{report.summary || report.content || "报告已生成，等待后端返回摘要字段。"}</p>
                <small>{reportTime(report)}</small>
              </article>
            ))}
            {reports.length === 0 ? <p className="muted">暂无报告。</p> : null}
          </div>
        </section>
      </aside>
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

function memorySummary(memory: TopicMemory | null) {
  if (!memory) return "暂无主题记忆。导入资料后可手动刷新。";
  if (memory.stage_summaries?.length) return memory.stage_summaries[0];
  if (memory.reading_progress?.length) return memory.reading_progress[0];
  if (memory.open_questions?.length) return `待解决：${memory.open_questions[0]}`;
  return "主题记忆已建立，但还没有可展示摘要。";
}

function reportTime(report: Report) {
  const value = report.generated_at || report.created_at;
  return value ? new Date(value).toLocaleString("zh-CN") : "无时间戳";
}

function errorMessage(error: unknown) {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return String(error);
}

export default App;
