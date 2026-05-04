import { summarizeSessionPreview } from "./helpers";
import type { WorkspaceSidebarProps } from "./types";

function TrashIcon() {
  return (
    <svg aria-hidden="true" className="row-icon-svg" viewBox="0 0 16 16">
      <path
        d="M6 2.5h4l.5 1H13a.75.75 0 1 1 0 1.5h-.6l-.54 7.04A1.75 1.75 0 0 1 10.12 13.7H5.88a1.75 1.75 0 0 1-1.74-1.66L3.6 5H3a.75.75 0 0 1 0-1.5h2.5l.5-1Zm-.9 2.5.53 6.92c.01.14.12.25.25.25h4.24a.25.25 0 0 0 .25-.25L10.9 5H5.1ZM6.8 6.3c.3 0 .55.25.55.55v3.2a.55.55 0 1 1-1.1 0v-3.2c0-.3.25-.55.55-.55Zm2.4 0c.3 0 .55.25.55.55v3.2a.55.55 0 1 1-1.1 0v-3.2c0-.3.25-.55.55-.55Z"
        fill="currentColor"
      />
    </svg>
  );
}

export function WorkspaceSidebar({
  activeSpaceId,
  busy,
  health,
  sessions,
  sessionId,
  showCreateSpace,
  spaceForm,
  spaces,
  onCreateSpace,
  onDeleteSession,
  onDeleteSpace,
  onSelectDirectMode,
  onSelectSession,
  onSelectSpace,
  onStartNewSession,
  onToggleCreateSpace,
  setSpaceForm,
}: WorkspaceSidebarProps) {
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark">枢</div>
        <div>
          <h1>知枢</h1>
        </div>
      </div>

      <div className="sidebar-status">
        <span className={health.includes("ok") ? "status-dot ok" : "status-dot"} />
        <span>{health}</span>
      </div>

      <div className="sidebar-stack">
        <div className="sidebar-block">
          <button
            className={!activeSpaceId ? "sidebar-item active" : "sidebar-item"}
            onClick={onSelectDirectMode}
            type="button"
          >
            <strong>无资料对话</strong>
            <small>像普通 Chat AI 一样直接开始</small>
          </button>
        </div>

        <div className="sidebar-block">
          <div className="section-heading">
            <span className="eyebrow">Spaces</span>
            <button className="ghost-button" onClick={onToggleCreateSpace} type="button">
              {showCreateSpace ? "收起" : "新建"}
            </button>
          </div>
          {showCreateSpace ? (
            <form className="stack-form" onSubmit={onCreateSpace}>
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
              <div className="sidebar-row" key={space.space_id}>
                <button
                  className={space.space_id === activeSpaceId ? "sidebar-item active" : "sidebar-item"}
                  onClick={() => onSelectSpace(space.space_id)}
                  type="button"
                >
                  <strong>{space.name}</strong>
                  <small>{space.description || "已自动附带默认知识库"}</small>
                </button>
                <button
                  aria-label={`删除 ${space.name}`}
                  className="row-icon-button"
                  disabled={busy === "delete-space"}
                  onClick={() => onDeleteSpace(space.space_id)}
                  type="button"
                >
                  <TrashIcon />
                </button>
              </div>
            ))}
            {spaces.length === 0 ? <p className="muted">还没有 Space。先直接聊天，或创建一个资料空间。</p> : null}
          </div>
        </div>

        <div className="sidebar-block sidebar-sessions">
          <div className="section-heading">
            <span className="eyebrow">Sessions</span>
            <button className="ghost-button" onClick={onStartNewSession} type="button">
              {activeSpaceId ? "新会话" : "清空"}
            </button>
          </div>
          {activeSpaceId ? (
            <div className={`sidebar-list ${sessions.length > 1 ? "sidebar-scroll" : ""}`}>
              {sessions.map((session) => (
                <div className="sidebar-row" key={session.session_id}>
                  <button
                    className={session.session_id === sessionId ? "sidebar-item active" : "sidebar-item"}
                    onClick={() => onSelectSession(session.session_id)}
                    type="button"
                  >
                    <strong>{session.title || "未命名会话"}</strong>
                    <small>{summarizeSessionPreview(session)}</small>
                  </button>
                  <button
                    aria-label={`删除会话 ${session.title || session.session_id}`}
                    className="row-icon-button"
                    disabled={busy === "delete-session"}
                    onClick={() => onDeleteSession(session.session_id)}
                    type="button"
                  >
                    <TrashIcon />
                  </button>
                </div>
              ))}
              {sessions.length === 0 ? <p className="muted">当前 Space 还没有历史会话。</p> : null}
            </div>
          ) : (
            <p className="muted">无资料对话模式不落地服务器会话历史。</p>
          )}
        </div>
      </div>
    </aside>
  );
}
