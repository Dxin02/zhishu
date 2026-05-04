import type {
  ChangeEvent,
  Dispatch,
  FormEvent,
  KeyboardEvent,
  MutableRefObject,
  ReactNode,
  RefObject,
  SetStateAction,
} from "react";

import type { ChatSession, Chunk, RetrieveHit, Source, Space } from "../api/types";

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: RetrieveHit[];
  grounded?: boolean;
};

export type PendingUpload = {
  file: File;
  title: string;
};

export type ConfirmAction =
  | {
      kind: "space";
      targetId: string;
      title: string;
      message: string;
    }
  | {
      kind: "session";
      targetId: string;
      title: string;
      message: string;
    }
  | {
      kind: "source";
      targetId: string;
      title: string;
      message: string;
    };

export type ActivePane = "chat" | "library";
export type ChunkKind = "text" | "table" | "image";

export type WorkspaceSidebarProps = {
  activeSpaceId: string;
  busy: string;
  health: string;
  sessions: ChatSession[];
  sessionId: string;
  showCreateSpace: boolean;
  spaceForm: { name: string; description: string };
  spaces: Space[];
  onCreateSpace: (event: FormEvent) => void;
  onDeleteSession: (sessionId: string) => void;
  onDeleteSpace: (spaceId: string) => void;
  onSelectDirectMode: () => void;
  onSelectSession: (sessionId: string) => void;
  onSelectSpace: (spaceId: string) => void;
  onStartNewSession: () => void;
  onToggleCreateSpace: () => void;
  setSpaceForm: Dispatch<SetStateAction<{ name: string; description: string }>>;
};

export type WorkspaceHeaderProps = {
  activePane: ActivePane;
  activeSpace: Space | null;
  activeSpaceId: string;
  onSelectPane: (pane: ActivePane) => void;
};

export type WorkspaceChatPaneProps = {
  activeSpaceId: string;
  chatInput: string;
  chatLoading: boolean;
  currentMessages: ChatMessage[];
  expandedCitationMessages: Record<string, boolean>;
  messagePanelRef: RefObject<HTMLDivElement | null>;
  onChangeChatInput: (value: string) => void;
  onComposerKeyDown: (event: KeyboardEvent<HTMLTextAreaElement>) => void;
  onComposerStart: () => void;
  onComposerEnd: () => void;
  onSendChat: (event: FormEvent) => void;
  onStopChat: () => void;
  onToggleCitationMessage: (messageId: string) => void;
  pendingUploadSection: ReactNode;
  fileInputRef: RefObject<HTMLInputElement | null>;
  onHandlePdfSelected: (event: ChangeEvent<HTMLInputElement>) => void;
  onTriggerUploadPicker: () => void;
  renderCitationPreview: (hit: RetrieveHit, spaceId: string) => ReactNode;
  sources: Source[];
};

export type WorkspaceLibraryPaneProps = {
  activeSourceId: string;
  activeSpaceId: string;
  fileInputRef: RefObject<HTMLInputElement | null>;
  focusedChunkId: string;
  pendingUploadSection: ReactNode;
  retrieveHits: RetrieveHit[];
  retrieveLoading: boolean;
  retrieveQuery: string;
  retrieveSummary: string;
  sourceChunks: Chunk[];
  sourceChunksLoading: boolean;
  sources: Source[];
  chunkPanelRef: RefObject<HTMLDivElement | null>;
  chunkRefs: MutableRefObject<Record<string, HTMLElement | null>>;
  onFocusRetrieveHit: (hit: RetrieveHit) => void;
  onHandlePdfSelected: (event: ChangeEvent<HTMLInputElement>) => void;
  onDeleteSource: (sourceId: string) => void;
  onRetrieveQueryChange: (value: string) => void;
  onRunRetrievePreview: (event: FormEvent) => void;
  onSelectLibrarySource: (sourceId: string) => void;
  onTriggerUploadPicker: () => void;
  renderChunkPreview: (chunk: Chunk, spaceId: string) => ReactNode;
  renderRetrieveHitPreview: (hit: RetrieveHit) => ReactNode;
};
