import type { WorkspaceHeaderProps } from "./types";

export function WorkspaceHeader({
  activePane,
  activeSpace,
  activeSpaceId,
  onSelectPane,
}: WorkspaceHeaderProps) {
  return (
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
          onClick={() => onSelectPane("chat")}
          type="button"
        >
          聊天
        </button>
        <button
          className={activePane === "library" ? "ghost-button active-tab" : "ghost-button"}
          disabled={!activeSpaceId}
          onClick={() => onSelectPane("library")}
          type="button"
        >
          资料库
        </button>
      </div>
    </header>
  );
}
