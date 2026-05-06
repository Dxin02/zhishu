import { formatChunkMeta, formatRetrieveHitMeta, formatRetrieveHitTitle, sourceSummary } from "./helpers";
import type { WorkspaceLibraryPaneProps } from "./types";

function EditIcon() {
  return (
    <svg aria-hidden="true" className="row-icon-svg" viewBox="0 0 16 16">
      <path
        d="m11.9 2.2 1.9 1.9a.9.9 0 0 1 0 1.28l-6.9 6.9-2.95.68a.5.5 0 0 1-.6-.6l.68-2.95 6.9-6.9a.9.9 0 0 1 1.28 0ZM10.8 4 5.04 9.76l-.36 1.54 1.54-.36L11.98 5.18 10.8 4Z"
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
  onEditSource,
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
        multiple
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
            {sources.length === 0 ? <p className="muted">这个 Space 还没有资料。现在就可以批量上传第一组 PDF。</p> : null}
            <div className="library-source-list">
              {sources.map((source) => (
                <div className="source-row" key={source.source_id}>
                  <button
                    className={source.source_id === activeSourceId ? "source-card active" : "source-card"}
                    onClick={() => onSelectLibrarySource(source.source_id)}
                    type="button"
                  >
                    <div>
                      <div className="source-card-head">
                        <strong>{source.title}</strong>
                        <span>{source.status} · {source.source_type}</span>
                      </div>
                      <p className="source-card-summary">{sourceSummary(source)}</p>
                      <small>{source.metadata.original_filename || source.uri}</small>
                    </div>
                  </button>
                  <button
                    aria-label={`编辑资料 ${source.title}`}
                    className="row-icon-button"
                    onClick={() => onEditSource(source.source_id)}
                    type="button"
                  >
                    <EditIcon />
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
