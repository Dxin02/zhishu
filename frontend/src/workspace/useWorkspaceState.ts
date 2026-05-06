import { useEffect, useRef, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";

import { api, ApiError } from "../api/client";
import type { ChatSession, Chunk, PdfParserId, RetrieveHit, Source, Space } from "../api/types";
import { errorMessage, parseStoredCitations } from "./helpers";
import type { ActivePane, ChatMessage, EditorAction, PendingUpload, UploadProgress } from "./types";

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
  const [uploadProgress, setUploadProgress] = useState<UploadProgress | null>(null);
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
  const [editorAction, setEditorAction] = useState<EditorAction | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const noticeTimerRef = useRef<number | null>(null);
  const activeSpaceIdRef = useRef("");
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
    activeSpaceIdRef.current = activeSpaceId;
  }, [activeSpaceId]);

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

  function editSpace(spaceId: string) {
    const target = spaces.find((space) => space.space_id === spaceId);
    if (!target) return;
    setEditorAction({
      kind: "space",
      targetId: spaceId,
      title: `编辑 Space「${target.name}」`,
      subtitle: "可以修改标题和简介，或删除整个 Space。",
      name: target.name,
      description: target.description,
      deleteLabel: "删除这个 Space",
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

  function editSession(nextSessionId: string) {
    if (!activeSpaceId) return;
    const target = sessions.find((session) => session.session_id === nextSessionId);
    if (!target) return;
    setEditorAction({
      kind: "session",
      targetId: nextSessionId,
      title: `编辑会话「${target.title || nextSessionId}」`,
      subtitle: "可以修改会话标题，或删除该会话。",
      name: target.title || "",
      deleteLabel: "删除这个会话",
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
    }
  }

  function selectSession(nextSessionId: string) {
    if (!activeSpaceId) return;
    localStorage.setItem(sessionStorageKey(activeSpaceId), nextSessionId);
    setSessionId(nextSessionId);
    setActivePane("chat");
  }

  function editSource(sourceId: string) {
    if (!activeSpaceId) return;
    const target = sources.find((source) => source.source_id === sourceId);
    if (!target) return;
    setEditorAction({
      kind: "source",
      targetId: sourceId,
      title: `编辑资料「${target.title}」`,
      subtitle: "可以修改资料标题，或删除该资料及其索引。",
      name: target.title,
      deleteLabel: "删除这份资料",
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
    }
  }

  function handlePdfSelected(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    if (!files.length) return;
    setPendingUpload((current) => ({
      parserId: current?.parserId || "paper",
      files: files.map((file) => ({
        file,
        title: inferTitleFromFilename(file.name),
      })),
    }));
    event.target.value = "";
  }

  async function importPendingPdf() {
    if (!activeSpaceId || !pendingUpload) {
      setNotice("当前没有可用资料空间，无法导入 PDF。");
      return;
    }
    if (pendingUpload.files.some((entry) => !entry.title.trim())) {
      setNotice("每份 PDF 都需要标题。");
      return;
    }
    setBusy("upload");
    try {
      const targetSpaceId = activeSpaceId;
      const targetSpaceName =
        spaces.find((space) => space.space_id === targetSpaceId)?.name
        || activeSpace?.name
        || "当前 Space";
      const total = pendingUpload.files.length;
      let latestResult = null;
      let uploadedCount = 0;
      let failedCount = 0;
      const fileStatuses: UploadProgress["fileStatuses"] = pendingUpload.files.map(() => "pending");
      setPendingUpload(null);

      setUploadProgress({
        spaceId: targetSpaceId,
        spaceName: targetSpaceName,
        total,
        completed: 0,
        uploadedCount: 0,
        failedCount: 0,
        currentFileName: pendingUpload.files[0]?.file.name ?? "",
        fileStatuses: [...fileStatuses],
      });

      const uploadedSourceIds: string[] = [];
      for (const [index, entry] of pendingUpload.files.entries()) {
        fileStatuses[index] = "uploading";
        setUploadProgress({
          spaceId: targetSpaceId,
          spaceName: targetSpaceName,
          total,
          completed: index,
          uploadedCount,
          failedCount,
          currentFileName: entry.file.name,
          fileStatuses: [...fileStatuses],
        });

        const result = await api.uploadWorkspacePdfSource(targetSpaceId, {
          parser_id: pendingUpload.parserId,
          files: [
            {
              file: entry.file,
              title: entry.title.trim(),
            },
          ],
        });
        latestResult = result;

        if (result.uploaded.length > 0) {
          fileStatuses[index] = "done";
          uploadedCount += result.uploaded.length;
          uploadedSourceIds.push(...result.uploaded.map((item) => item.source_id).filter(Boolean) as string[]);
        } else {
          fileStatuses[index] = "failed";
          failedCount += 1;
        }

        setSpaces((current) =>
          current.map((space) => (space.space_id === targetSpaceId ? result.space : space)),
        );
        if (activeSpaceIdRef.current === targetSpaceId) {
          setSources(result.sources);
          setSessions(result.sessions);
        }
        setUploadProgress({
          spaceId: targetSpaceId,
          spaceName: targetSpaceName,
          total,
          completed: index + 1,
          uploadedCount,
          failedCount,
          currentFileName: entry.file.name,
          fileStatuses: [...fileStatuses],
        });
      }

      if (!latestResult) {
        throw new Error("上传没有返回结果");
      }

      const firstUploadedSourceId = uploadedSourceIds[0] ?? "";
      if (activeSpaceIdRef.current === targetSpaceId) {
        setActiveSourceId(firstUploadedSourceId || (latestResult.sources[0]?.source_id ?? ""));
      }
      if (failedCount > 0) {
        setNotice(
          `已导入 ${uploadedCount} 份 PDF，失败 ${failedCount} 份。`,
        );
      } else {
        setNotice(
          `已导入 ${uploadedCount} 份 PDF，并开始按 ${describeParserId(latestResult.parser_id)} 策略自动解析、切块和索引。`,
        );
      }
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setUploadProgress(null);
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

  function closeEditorAction() {
    if (busy.startsWith("edit-") || busy.startsWith("delete-")) return;
    setEditorAction(null);
  }

  function changeEditorActionName(value: string) {
    setEditorAction((current) => (current ? { ...current, name: value } : current));
  }

  function changeEditorActionDescription(value: string) {
    setEditorAction((current) =>
      current && current.kind === "space"
        ? { ...current, description: value }
        : current,
    );
  }

  async function saveEditorAction() {
    if (!editorAction) return;
    if (editorAction.kind === "space") {
      if (!editorAction.name.trim()) {
        setNotice("Space 名称不能为空。");
        return;
      }
      setBusy("edit-space");
      try {
        const updated = await api.updateSpace(editorAction.targetId, {
          name: editorAction.name.trim(),
          description: editorAction.description.trim(),
        });
        setSpaces((current) =>
          current.map((space) => (space.space_id === updated.space_id ? updated : space)),
        );
        setEditorAction(null);
        setNotice("Space 已更新。");
      } catch (error) {
        setNotice(errorMessage(error));
      } finally {
        setBusy("");
      }
      return;
    }
    if (editorAction.kind === "session") {
      if (!activeSpaceId) return;
      setBusy("edit-session");
      try {
        const updated = await api.updateWorkspaceChatSession(activeSpaceId, editorAction.targetId, {
          title: editorAction.name.trim(),
        });
        setSessions((current) =>
          current.map((session) => (session.session_id === updated.session_id ? updated : session)),
        );
        setEditorAction(null);
        setNotice("会话标题已更新。");
      } catch (error) {
        setNotice(errorMessage(error));
      } finally {
        setBusy("");
      }
      return;
    }
    if (!activeSpaceId) return;
    setBusy("edit-source");
    try {
      const updated = await api.updateWorkspaceSource(activeSpaceId, editorAction.targetId, {
        title: editorAction.name.trim(),
      });
      setSources((current) =>
        current.map((source) => (source.source_id === updated.source_id ? updated : source)),
      );
      setEditorAction(null);
      setNotice("资料标题已更新。");
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function deleteEditorAction() {
    if (!editorAction) return;
    if (editorAction.kind === "space") {
      await performDeleteSpace(editorAction.targetId);
      setEditorAction(null);
      return;
    }
    if (editorAction.kind === "session") {
      await performDeleteSession(editorAction.targetId);
      setEditorAction(null);
      return;
    }
    await performDeleteSource(editorAction.targetId);
    setEditorAction(null);
  }

  return {
    activePane,
    activeSourceId,
    activeSpace,
    activeSpaceId,
    busy,
    chunkPanelRef,
    chunkRefs,
    changeEditorActionDescription,
    changeEditorActionName,
    clearNotice,
    createSpace,
    deleteEditorAction,
    editSession,
    editSource,
    editSpace,
    editorAction,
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
    uploadProgress,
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
    saveEditorAction,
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
    closeEditorAction,
  };
}

function describeParserId(parserId: PdfParserId) {
  if (parserId === "paper") return "paper";
  if (parserId === "book") return "book";
  return "naive";
}
