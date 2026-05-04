import { useEffect, useRef, useState } from "react";
import type {
  Dispatch,
  FormEvent,
  KeyboardEvent,
  SetStateAction,
} from "react";

import { api } from "../api/client";
import { errorMessage } from "./helpers";
import type { ChatMessage } from "./types";

type UseWorkspaceChatArgs = {
  activeSpaceId: string;
  currentMessages: ChatMessage[];
  directMessages: ChatMessage[];
  sessionId: string;
  setDirectMessages: Dispatch<SetStateAction<ChatMessage[]>>;
  setNotice: (value: string) => void;
  setSessionId: (value: string) => void;
  setSpaceMessages: Dispatch<SetStateAction<ChatMessage[]>>;
  loadWorkspace: (spaceId: string) => Promise<void>;
};

function serializeHistory(messages: ChatMessage[]) {
  return messages
    .filter((message) => message.content.trim())
    .map((message) => ({
      role: message.role,
      content: message.content.trim(),
    }));
}

function sessionStorageKey(spaceId: string) {
  return `zhishu-session:${spaceId || "default"}`;
}

export function useWorkspaceChat({
  activeSpaceId,
  currentMessages,
  directMessages,
  sessionId,
  setDirectMessages,
  setNotice,
  setSessionId,
  setSpaceMessages,
  loadWorkspace,
}: UseWorkspaceChatArgs) {
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);

  const abortRef = useRef<AbortController | null>(null);
  const messagePanelRef = useRef<HTMLDivElement | null>(null);
  const streamTimerRef = useRef<number | null>(null);
  const streamBufferRef = useRef("");
  const streamDrainResolversRef = useRef<Array<() => void>>([]);
  const composingRef = useRef(false);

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
    };
  }, []);

  async function sendChat(event: FormEvent) {
    event.preventDefault();
    const query = chatInput.trim();
    if (!query || chatLoading) return;

    const useScopedChat = Boolean(activeSpaceId);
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
        await api.streamWorkspaceChat(
          activeSpaceId,
          {
            query,
            session_id: sessionId || undefined,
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
                void loadWorkspace(activeSpaceId);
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

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey || composingRef.current) {
      return;
    }
    event.preventDefault();
    event.currentTarget.form?.requestSubmit();
  }

  return {
    chatInput,
    chatLoading,
    composingRef,
    handleComposerKeyDown,
    messagePanelRef,
    sendChat,
    setChatInput,
    stopChat,
  };
}
