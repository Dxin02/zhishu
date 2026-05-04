import { formatChunkMeta, formatRetrieveHitMeta, formatRetrieveHitTitle } from "./helpers";
import type { WorkspaceLibraryPaneProps } from "./types";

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

export function WorkspaceLibraryPane({
  activeSourceId,
  activeSpaceId,
  chunkPanelRef,
  chunkRefs,
  fileInputRef,
  focusedChunkId,
  onDeleteSource,
  onFocusRetrieveHit,
  onHandlePdfSelected,
  onRetrieveQueryChange,
  onRunRetrievePreview,
  onSelectLibrarySource,
  onTriggerUploadPicker,
  pendingUploadSection,
  renderChunkPreview,
  renderRetrieveHitPreview,
  retrieveHits,
  retrieveLoading,
  retrieveQuery,
  retrieveSummary,
  sourceChunks,
  sourceChunksLoading,
  sources,
}: WorkspaceLibraryPaneProps) {
  return (
    <section className="library-layout">
      <input
        accept="application/pdf,.pdf"
        className="hidden-input"
        onChange={onHandlePdfSelected}
        ref={fileInputRef}
        type="file"
      />
      <section className="library-main">
        <section className="library-toolbar-panel">
          <div className="library-toolbar">
            <div className="library-toolbar-head">
              <div>
                <h3>当前导入资料</h3>
              </div>
              <div className="panel-actions">
                <span>{sources.length} items</span>
                <button className="ghost-button" onClick={onTriggerUploadPicker} type="button">
                  上传 PDF
                </button>
              </div>
            </div>
            {sources.length === 0 ? <p className="muted">这个 Space 还没有资料。现在就可以上传第一份 PDF。</p> : null}
            <div className="library-source-list">
              {sources.map((source) => (
                <div className="source-row" key={source.source_id}>
                  <button
                    className={source.source_id === activeSourceId ? "source-card active" : "source-card"}
                    onClick={() => onSelectLibrarySource(source.source_id)}
                    type="button"
                  >
                    <div>
                      <strong>{source.title}</strong>
                      <span>{source.status} · {source.source_type}</span>
                      <small>{source.metadata.original_filename || source.uri}</small>
                    </div>
                  </button>
                  <button
                    aria-label={`删除资料 ${source.title}`}
                    className="row-icon-button"
                    onClick={() => onDeleteSource(source.source_id)}
                    type="button"
                  >
                    <TrashIcon />
                  </button>
                </div>
              ))}
            </div>
          </div>
          {pendingUploadSection}
        </section>

        <section className="library-detail-grid">
          <section className="panel library-retrieval-panel">
            <div className="library-panel-head">
              <div className="panel-heading">
                <div>
                  <h3>检索效果</h3>
                </div>
                {retrieveSummary ? <span>{retrieveSummary}</span> : null}
              </div>
              <form className="stack-form" onSubmit={onRunRetrievePreview}>
                <input
                  placeholder="输入一个想验证检索效果的问题"
                  value={retrieveQuery}
                  onChange={(event) => onRetrieveQueryChange(event.target.value)}
                />
                <button disabled={!retrieveQuery.trim() || retrieveLoading}>
                  {retrieveLoading ? "检索中..." : "运行检索预览"}
                </button>
              </form>
            </div>
            <div className="library-panel-body">
              <div className="hit-list">
                {retrieveHits.map((hit, index) => (
                  <button
                    className={hit.chunk_id === focusedChunkId ? "hit-card active" : "hit-card"}
                    key={hit.chunk_id ?? `${hit.title ?? "hit"}-${index}`}
                    onClick={() => onFocusRetrieveHit(hit)}
                    type="button"
                  >
                    <strong>{formatRetrieveHitTitle(sources, hit)}</strong>
                    <span>{formatRetrieveHitMeta(sources, hit, sources.length > 1)}</span>
                    {renderRetrieveHitPreview(hit)}
                  </button>
                ))}
                {!retrieveHits.length ? <p className="muted">先运行一次检索预览，再查看命中片段和分数。</p> : null}
              </div>
            </div>
          </section>

          <section className="panel library-chunk-panel">
            <div className="library-panel-head">
              <div className="panel-heading">
                <div>
                  <h3>分块预览</h3>
                </div>
                {activeSourceId ? <span>{sourceChunks.length} chunks</span> : null}
              </div>
            </div>
            <div className="library-panel-body" ref={chunkPanelRef}>
              {!activeSourceId ? <p className="muted">先选择一份资料，再查看解析后的 chunk。</p> : null}
              {sourceChunksLoading ? <p className="muted">正在加载 chunk 预览...</p> : null}
              {!sourceChunksLoading && activeSourceId ? (
                <div className="chunk-list">
                  {sourceChunks.map((chunk, index) => (
                    <article
                      className={chunk.chunk_id === focusedChunkId ? "chunk-card active" : "chunk-card"}
                      key={chunk.chunk_id}
                      ref={(node) => {
                        chunkRefs.current[chunk.chunk_id] = node;
                      }}
                    >
                      <div className="chunk-meta">
                        <strong>{chunk.title || `Chunk ${index + 1}`}</strong>
                        <span>{formatChunkMeta(chunk, index)}</span>
                      </div>
                      {renderChunkPreview(chunk, activeSpaceId)}
                    </article>
                  ))}
                  {sourceChunks.length === 0 ? <p className="muted">当前资料还没有可预览的 chunk。</p> : null}
                </div>
              ) : null}
            </div>
          </section>
        </section>
      </section>
    </section>
  );
}
