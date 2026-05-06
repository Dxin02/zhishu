import { renderMessageHtml } from "../chat/renderMessage";
import { formatCitationMeta, formatRetrieveHitTitle } from "./helpers";
import type { WorkspaceChatPaneProps } from "./types";

export function WorkspaceChatPane({
  activeSpaceId,
  chatInput,
  chatLoading,
  currentMessages,
  expandedCitationMessages,
  fileInputRef,
  messagePanelRef,
  onChangeChatInput,
  onComposerEnd,
  onComposerKeyDown,
  onComposerStart,
  onHandlePdfSelected,
  onSendChat,
  onStopChat,
  onToggleCitationMessage,
  onTriggerUploadPicker,
  pendingUploadSection,
  renderCitationPreview,
  sources,
}: WorkspaceChatPaneProps) {
  return (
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
                    onClick={() => onToggleCitationMessage(message.id)}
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
                        {renderCitationPreview(citation, activeSpaceId)}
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

      <form className="composer" onSubmit={onSendChat}>
        <input
          accept="application/pdf,.pdf"
          className="hidden-input"
          multiple
          onChange={onHandlePdfSelected}
          ref={fileInputRef}
          type="file"
        />
        <button className="icon-button" onClick={onTriggerUploadPicker} type="button">
          上传 PDF
        </button>
        <textarea
          placeholder={
            activeSpaceId
              ? "问一个需要资料证据支撑的问题..."
              : "先直接聊天；需要资料时再创建 Space 并上传 PDF..."
          }
          value={chatInput}
          onChange={(event) => onChangeChatInput(event.target.value)}
          onCompositionStart={onComposerStart}
          onCompositionEnd={onComposerEnd}
          onKeyDown={onComposerKeyDown}
        />
        <div className="composer-actions">
          {chatLoading ? (
            <button className="ghost-button" onClick={onStopChat} type="button">
              停止
            </button>
          ) : null}
          <button disabled={chatLoading || !chatInput.trim()} type="submit">
            {chatLoading ? "生成中..." : "发送"}
          </button>
        </div>
      </form>
    </section>
  );
}
