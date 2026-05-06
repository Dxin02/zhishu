import {
  renderChunkPreview,
  renderCitationPreview,
  renderRetrieveHitPreview,
} from "./workspace/helpers";
import { EntityEditorDialog } from "./workspace/EntityEditorDialog";
import { PdfUploadDialog } from "./workspace/PdfUploadDialog";
import { UploadProgressWidget } from "./workspace/UploadProgressWidget";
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
    changeEditorActionDescription,
    changeEditorActionName,
    chunkPanelRef,
    chunkRefs,
    closeEditorAction,
    clearNotice,
    createSpace,
    currentMessages,
    deleteEditorAction,
    directMessages,
    editSession,
    editSource,
    editSpace,
    editorAction,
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
    if (uploadProgress) {
      setNotice(`资料仍在后台导入：${uploadProgress.spaceName} · ${uploadProgress.completed}/${uploadProgress.total}`);
      return;
    }
    setPendingUpload((current) => current ?? { parserId: "paper", files: [] });
  }

  function triggerPdfFilePicker() {
    fileInputRef.current?.click();
  }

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
        onEditSession={editSession}
        onEditSpace={editSpace}
        onSelectDirectMode={selectDirectMode}
        onSelectSession={selectSession}
        onSelectSpace={selectSpace}
        onStartNewSession={startNewSession}
        onToggleCreateSpace={() => setShowCreateSpace((current) => !current)}
        setSpaceForm={setSpaceForm}
      />

      <main className="workspace">
        <EntityEditorDialog
          action={editorAction}
          busy={busy.startsWith("edit-") || busy.startsWith("delete-")}
          onChangeDescription={changeEditorActionDescription}
          onChangeName={changeEditorActionName}
          onClose={closeEditorAction}
          onDelete={() => void deleteEditorAction()}
          onSave={() => void saveEditorAction()}
        />
        <PdfUploadDialog
          busy={busy === "upload"}
          uploadProgress={uploadProgress}
          onChooseFiles={triggerPdfFilePicker}
          onClose={() => setPendingUpload(null)}
          onImport={() => void importPendingPdf()}
          onParserChange={(parserId) =>
            setPendingUpload((current) =>
              current ? { ...current, parserId } : current,
            )
          }
          onTitleChange={(index, title) =>
            setPendingUpload((current) =>
              current
                ? {
                    ...current,
                    files: current.files.map((entry, entryIndex) =>
                      entryIndex === index ? { ...entry, title } : entry,
                    ),
                  }
                : current,
            )
          }
          pendingUpload={pendingUpload}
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
        <UploadProgressWidget progress={uploadProgress} />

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
            pendingUploadSection={null}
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
            onEditSource={editSource}
            onFocusRetrieveHit={focusRetrieveHit}
            onHandlePdfSelected={handlePdfSelected}
            onRetrieveQueryChange={setRetrieveQuery}
            onRunRetrievePreview={runRetrievePreview}
            onSelectLibrarySource={selectLibrarySource}
            onTriggerUploadPicker={triggerUploadPicker}
            pendingUploadSection={null}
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
