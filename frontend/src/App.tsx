import {
  renderChunkPreview,
  renderCitationPreview,
  renderRetrieveHitPreview,
} from "./workspace/helpers";
import { ConfirmDialog } from "./workspace/ConfirmDialog";
import { WorkspaceChatPane } from "./workspace/WorkspaceChatPane";
import { WorkspaceHeader } from "./workspace/WorkspaceHeader";
import { WorkspaceLibraryPane } from "./workspace/WorkspaceLibraryPane";
import { WorkspaceSidebar } from "./workspace/WorkspaceSidebar";
import { useWorkspaceChat } from "./workspace/useWorkspaceChat";
import { useWorkspaceState } from "./workspace/useWorkspaceState";

function App() {
  const workspace = useWorkspaceState();
  const {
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
    currentMessages,
    deleteSession,
    deleteSource,
    deleteSpace,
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
  } = workspace;

  const chat = useWorkspaceChat({
    activeSpaceId,
    currentMessages,
    directMessages,
    loadWorkspace,
    sessionId,
    setDirectMessages,
    setNotice,
    setSessionId,
    setSpaceMessages,
  });
  const { chatInput, chatLoading, composingRef, handleComposerKeyDown, messagePanelRef, sendChat, setChatInput, stopChat } = chat;

  function triggerUploadPicker() {
    if (!activeSpaceId) {
      setNotice("先创建或选择一个 Space，再上传 PDF。");
      return;
    }
    fileInputRef.current?.click();
  }

  const pendingUploadSection = pendingUpload ? (
    <section className="upload-draft library-upload-draft">
      <div>
        <span className="eyebrow">PDF Draft</span>
        <h3>{pendingUpload.file.name}</h3>
        <p>默认使用 `paper` parser。你可以改标题，然后直接导入并自动索引。</p>
      </div>
      <input
        value={pendingUpload.title}
        onChange={(event) =>
          setPendingUpload((current) =>
            current ? { ...current, title: event.target.value } : current,
          )
        }
        placeholder="资料标题"
      />
      <div className="inline-actions">
        <button disabled={busy === "upload"} onClick={() => void importPendingPdf()} type="button">
          {busy === "upload" ? "导入中..." : "导入并创建索引"}
        </button>
        <button className="ghost-button" onClick={() => setPendingUpload(null)} type="button">
          取消
        </button>
      </div>
    </section>
  ) : null;

  return (
    <div className="shell">
      <WorkspaceSidebar
        activeSpaceId={activeSpaceId}
        busy={busy}
        health={health}
        sessions={sessions}
        sessionId={sessionId}
        showCreateSpace={showCreateSpace}
        spaceForm={spaceForm}
        spaces={spaces}
        onCreateSpace={createSpace}
        onDeleteSession={deleteSession}
        onDeleteSpace={deleteSpace}
        onSelectDirectMode={selectDirectMode}
        onSelectSession={selectSession}
        onSelectSpace={selectSpace}
        onStartNewSession={startNewSession}
        onToggleCreateSpace={() => setShowCreateSpace((current) => !current)}
        setSpaceForm={setSpaceForm}
      />

      <main className="workspace">
        <ConfirmDialog
          action={confirmAction}
          busy={busy.startsWith("delete-")}
          onCancel={cancelConfirmAction}
          onConfirm={() => void confirmDeleteAction()}
        />

        <WorkspaceHeader
          activePane={activePane}
          activeSpace={activeSpace}
          activeSpaceId={activeSpaceId}
          onSelectPane={setActivePane}
        />

        {notice ? (
          <div className="notice-toast" role="status">
            <span>{notice}</span>
            <button onClick={clearNotice} type="button">
              关闭
            </button>
          </div>
        ) : null}

        {activePane === "chat" ? (
          <WorkspaceChatPane
            activeSpaceId={activeSpaceId}
            chatInput={chatInput}
            chatLoading={chatLoading}
            currentMessages={currentMessages}
            expandedCitationMessages={expandedCitationMessages}
            fileInputRef={fileInputRef}
            messagePanelRef={messagePanelRef}
            onChangeChatInput={setChatInput}
            onComposerEnd={() => {
              composingRef.current = false;
            }}
            onComposerKeyDown={handleComposerKeyDown}
            onComposerStart={() => {
              composingRef.current = true;
            }}
            onHandlePdfSelected={handlePdfSelected}
            onSendChat={sendChat}
            onStopChat={stopChat}
            onToggleCitationMessage={toggleCitationMessage}
            onTriggerUploadPicker={triggerUploadPicker}
            pendingUploadSection={pendingUploadSection}
            renderCitationPreview={renderCitationPreview}
            sources={sources}
          />
        ) : (
          <WorkspaceLibraryPane
            activeSourceId={activeSourceId}
            activeSpaceId={activeSpaceId}
            chunkPanelRef={chunkPanelRef}
            chunkRefs={chunkRefs}
            fileInputRef={fileInputRef}
            focusedChunkId={focusedChunkId}
            onDeleteSource={deleteSource}
            onFocusRetrieveHit={focusRetrieveHit}
            onHandlePdfSelected={handlePdfSelected}
            onRetrieveQueryChange={setRetrieveQuery}
            onRunRetrievePreview={runRetrievePreview}
            onSelectLibrarySource={selectLibrarySource}
            onTriggerUploadPicker={triggerUploadPicker}
            pendingUploadSection={pendingUploadSection}
            renderChunkPreview={renderChunkPreview}
            renderRetrieveHitPreview={renderRetrieveHitPreview}
            retrieveHits={retrieveHits}
            retrieveLoading={retrieveLoading}
            retrieveQuery={retrieveQuery}
            retrieveSummary={retrieveSummary}
            sourceChunks={sourceChunks}
            sourceChunksLoading={sourceChunksLoading}
            sources={sources}
          />
        )}
      </main>
    </div>
  );
}

export default App;
