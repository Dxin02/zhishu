import { useEffect, useRef, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";

import { api, ApiError } from "../api/client";
import type { ChatSession, Chunk, RetrieveHit, Source, Space } from "../api/types";
import { errorMessage, parseStoredCitations } from "./helpers";
import type { ActivePane, ChatMessage, ConfirmAction, PendingUpload } from "./types";

export function activeSpaceStorageKey() {
  return "zhishu-active-space";
}

export function sessionStorageKey(spaceId: string) {
  return `zhishu-session:${spaceId || "default"}`;
}

export function inferTitleFromFilename(filename: string) {
  return filename.replace(/\.pdf$/i, "").replace(/[_-]+/g, " ").trim() || "Untitled PDF";
}

export function useWorkspaceState() {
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
  const [confirmAction, setConfirmAction] = useState<ConfirmAction | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const noticeTimerRef = useRef<number | null>(null);
  const chunkRefs = useRef<Record<string, HTMLElement | null>>({});
  const chunkPanelRef = useRef<HTMLDivElement | null>(null);

  const activeSpace = spaces.find((space) => space.space_id === activeSpaceId) ?? null;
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
    void loadWorkspace(activeSpaceId);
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
    scrollFocusedChunkIntoView();
  }, [focusedChunkId, sourceChunks]);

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

  async function loadWorkspace(spaceId: string) {
    try {
      const workspace = await api.getWorkspace(spaceId);
      setSources(workspace.sources);
      setSessions(workspace.sessions);
      setActiveSourceId((current) => {
        if (current && workspace.sources.some((source) => source.source_id === current)) {
          return current;
        }
        return workspace.sources[0]?.source_id ?? "";
      });
      setSpaces((current) =>
        current.map((space) => (space.space_id === spaceId ? workspace.space : space)),
      );
    } catch (error) {
      setNotice(errorMessage(error));
    }
  }

  async function loadSourceChunks(sourceId: string) {
    if (!activeSpaceId) {
      setSourceChunks([]);
      return;
    }
    setSourceChunksLoading(true);
    try {
      setSourceChunks(await api.listWorkspaceSourceChunks(activeSpaceId, sourceId));
    } catch (error) {
      setSourceChunks([]);
      setNotice(errorMessage(error));
    } finally {
      setSourceChunksLoading(false);
    }
  }

  async function restoreSession(spaceId: string, nextSessionId: string) {
    try {
      const detail = await api.getWorkspaceChatSession(spaceId, nextSessionId);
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

  function deleteSpace(spaceId: string) {
    const target = spaces.find((space) => space.space_id === spaceId);
    if (!target) return;
    setConfirmAction({
      kind: "space",
      targetId: spaceId,
      title: `删除 Space「${target.name}」`,
      message: "该 Space 下的资料、索引和历史会话都会一起删除，这个操作无法撤销。",
    });
  }

  async function performDeleteSpace(spaceId: string) {
    const target = spaces.find((space) => space.space_id === spaceId);
    if (!target) return;
    setBusy("delete-space");
    try {
      await api.deleteSpace(spaceId);
      const remaining = spaces.filter((space) => space.space_id !== spaceId);
      setSpaces(remaining);
      if (activeSpaceId === spaceId) {
        const nextSpaceId = remaining[0]?.space_id ?? "";
        if (nextSpaceId) {
          setActiveSpaceId(nextSpaceId);
        } else {
          localStorage.removeItem(activeSpaceStorageKey());
          setActiveSpaceId("");
          setSources([]);
          setSessions([]);
          setActiveSourceId("");
          setSessionId("");
          setSpaceMessages([]);
          setActivePane("chat");
        }
      }
      setNotice(`已删除 Space「${target.name}」。`);
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
      setConfirmAction(null);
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

  function deleteSession(nextSessionId: string) {
    if (!activeSpaceId) return;
    const target = sessions.find((session) => session.session_id === nextSessionId);
    if (!target) return;
    setConfirmAction({
      kind: "session",
      targetId: nextSessionId,
      title: `删除会话「${target.title || nextSessionId}」`,
      message: "该会话里的问答和依据会一起删除，这个操作无法撤销。",
    });
  }

  async function performDeleteSession(nextSessionId: string) {
    if (!activeSpaceId) return;
    setBusy("delete-session");
    try {
      await api.deleteWorkspaceChatSession(activeSpaceId, nextSessionId);
      const remaining = sessions.filter((session) => session.session_id !== nextSessionId);
      setSessions(remaining);
      if (sessionId === nextSessionId) {
        localStorage.removeItem(sessionStorageKey(activeSpaceId));
        setSessionId("");
        setSpaceMessages([]);
      }
      setNotice("会话已删除。");
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
      setConfirmAction(null);
    }
  }

  function selectSession(nextSessionId: string) {
    if (!activeSpaceId) return;
    localStorage.setItem(sessionStorageKey(activeSpaceId), nextSessionId);
    setSessionId(nextSessionId);
    setActivePane("chat");
  }

  function deleteSource(sourceId: string) {
    if (!activeSpaceId) return;
    const target = sources.find((source) => source.source_id === sourceId);
    if (!target) return;
    setConfirmAction({
      kind: "source",
      targetId: sourceId,
      title: `删除资料「${target.title}」`,
      message: "该资料的原文、切块和向量索引都会一起删除，这个操作无法撤销。",
    });
  }

  async function performDeleteSource(sourceId: string) {
    if (!activeSpaceId) return;
    setBusy("delete-source");
    try {
      await api.deleteWorkspaceSource(activeSpaceId, sourceId);
      const remaining = sources.filter((source) => source.source_id !== sourceId);
      setSources(remaining);
      if (activeSourceId === sourceId) {
        setActiveSourceId(remaining[0]?.source_id ?? "");
        setFocusedChunkId("");
      }
      setRetrieveHits((current) => current.filter((hit) => hit.source_id !== sourceId));
      setNotice("资料已删除。");
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
      setConfirmAction(null);
    }
  }

  function handlePdfSelected(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;
    if (!file) return;
    setPendingUpload({
      file,
      title: inferTitleFromFilename(file.name),
    });
    event.target.value = "";
  }

  async function importPendingPdf() {
    if (!activeSpaceId || !pendingUpload) {
      setNotice("当前没有可用资料空间，无法导入 PDF。");
      return;
    }
    if (!pendingUpload.title.trim()) {
      setNotice("请输入资料标题。");
      return;
    }
    setBusy("upload");
    try {
      const workspace = await api.uploadWorkspacePdfSource(activeSpaceId, {
        title: pendingUpload.title.trim(),
        parser_id: "paper",
        file: pendingUpload.file,
      });
      setSources(workspace.sources);
      setSessions(workspace.sessions);
      setSpaces((current) =>
        current.map((space) => (space.space_id === activeSpaceId ? workspace.space : space)),
      );
      setActiveSourceId((current) => {
        if (current && workspace.sources.some((source) => source.source_id === current)) {
          return current;
        }
        return workspace.sources[0]?.source_id ?? "";
      });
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
    if (!activeSpaceId || !retrieveQuery.trim()) return;
    setRetrieveLoading(true);
    try {
      const response = await api.retrieveWorkspacePreview(activeSpaceId, {
        query: retrieveQuery.trim(),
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
    const sameSource = !nextSourceId || nextSourceId === activeSourceId;
    const sameChunk = nextChunkId === focusedChunkId;
    if (nextSourceId && nextSourceId !== activeSourceId) {
      setActiveSourceId(nextSourceId);
    }
    setFocusedChunkId(nextChunkId);
    if (sameSource && sameChunk) {
      window.requestAnimationFrame(() => {
        scrollFocusedChunkIntoView();
      });
    }
  }

  function scrollFocusedChunkIntoView() {
    if (!focusedChunkId) return;
    const target = chunkRefs.current[focusedChunkId];
    const panel = chunkPanelRef.current;
    if (!target || !panel) return;
    window.requestAnimationFrame(() => {
      const panelRect = panel.getBoundingClientRect();
      const targetRect = target.getBoundingClientRect();
      const nextTop = panel.scrollTop + (targetRect.top - panelRect.top) - 18;
      panel.scrollTo({ top: Math.max(0, nextTop), behavior: "smooth" });
    });
  }

  function toggleCitationMessage(messageId: string) {
    setExpandedCitationMessages((current) => ({
      ...current,
      [messageId]: !current[messageId],
    }));
  }

  function clearNotice() {
    setNotice("");
  }

  async function confirmDeleteAction() {
    if (!confirmAction) return;
    if (confirmAction.kind === "space") {
      await performDeleteSpace(confirmAction.targetId);
      return;
    }
    if (confirmAction.kind === "session") {
      await performDeleteSession(confirmAction.targetId);
      return;
    }
    await performDeleteSource(confirmAction.targetId);
  }

  function cancelConfirmAction() {
    if (busy.startsWith("delete-")) return;
    setConfirmAction(null);
  }

  return {
    activePane,
    activeSourceId,
    activeSpace,
    activeSpaceId,
    busy,
    cancelConfirmAction,
    chunkPanelRef,
    chunkRefs,
    clearNotice,
    confirmAction,
    confirmDeleteAction,
    createSpace,
    deleteSession,
    deleteSource,
    deleteSpace,
    currentMessages,
    directMessages,
    expandedCitationMessages,
    fileInputRef,
    focusedChunkId,
    handlePdfSelected,
    health,
    importPendingPdf,
    loadWorkspace,
    notice,
    pendingUpload,
    focusRetrieveHit,
    retrieveHits,
    retrieveLoading,
    retrieveQuery,
    retrieveSummary,
    runRetrievePreview,
    selectDirectMode,
    selectLibrarySource,
    selectSession,
    selectSpace,
    sessionId,
    sessions,
    setActivePane,
    setDirectMessages,
    setNotice,
    setPendingUpload,
    setRetrieveQuery,
    setSessionId,
    setShowCreateSpace,
    setSpaceForm,
    setSpaceMessages,
    showCreateSpace,
    sourceChunks,
    sourceChunksLoading,
    sources,
    spaceForm,
    spaces,
    startNewSession,
    toggleCitationMessage,
  };
}
