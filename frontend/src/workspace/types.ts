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

import type { ChatSession, Chunk, PdfParserId, RetrieveHit, Source, Space } from "../api/types";

export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: RetrieveHit[];
  grounded?: boolean;
};

export type PendingUploadItem = {
  file: File;
  title: string;
};

export type PendingUpload = {
  parserId: PdfParserId;
  files: PendingUploadItem[];
};

export type UploadProgress = {
  spaceId: string;
  spaceName: string;
  total: number;
  completed: number;
  uploadedCount: number;
  failedCount: number;
  currentFileName: string;
  fileStatuses: Array<"pending" | "uploading" | "done" | "failed">;
};

export type EditorAction =
  | {
      kind: "space";
      targetId: string;
      title: string;
      subtitle: string;
      name: string;
      description: string;
      deleteLabel: string;
    }
  | {
      kind: "session";
      targetId: string;
      title: string;
      subtitle: string;
      name: string;
      deleteLabel: string;
    }
  | {
      kind: "source";
      targetId: string;
      title: string;
      subtitle: string;
      name: string;
      deleteLabel: string;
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
  onEditSession: (sessionId: string) => void;
  onEditSpace: (spaceId: string) => void;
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
  onEditSource: (sourceId: string) => void;
  onRetrieveQueryChange: (value: string) => void;
  onRunRetrievePreview: (event: FormEvent) => void;
  onSelectLibrarySource: (sourceId: string) => void;
  onTriggerUploadPicker: () => void;
  renderChunkPreview: (chunk: Chunk, spaceId: string) => ReactNode;
  renderRetrieveHitPreview: (hit: RetrieveHit) => ReactNode;
};

export type PdfUploadDialogProps = {
  busy: boolean;
  pendingUpload: PendingUpload | null;
  uploadProgress: UploadProgress | null;
  onChooseFiles: () => void;
  onClose: () => void;
  onImport: () => void;
  onParserChange: (parserId: PdfParserId) => void;
  onTitleChange: (index: number, title: string) => void;
};

export type EntityEditorDialogProps = {
  action: EditorAction | null;
  busy: boolean;
  onChangeDescription: (value: string) => void;
  onChangeName: (value: string) => void;
  onClose: () => void;
  onDelete: () => void;
  onSave: () => void;
};
