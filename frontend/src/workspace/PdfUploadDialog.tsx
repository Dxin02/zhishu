import type { PdfParserId } from "../api/types";
import type { PdfUploadDialogProps } from "./types";

const PARSER_OPTIONS: Array<{
  value: PdfParserId;
  label: string;
  description: string;
}> = [
  {
    value: "paper",
    label: "Paper",
    description: "论文结构，按标题、摘要、章节组织 chunk。",
  },
  {
    value: "book",
    label: "Book",
    description: "章节型长文，适合教材、书籍、规范文档。",
  },
  {
    value: "naive",
    label: "Naive",
    description: "线性切分，适合结构弱或版式混杂的 PDF。",
  },
];

export function PdfUploadDialog({
  busy,
  pendingUpload,
  uploadProgress,
  onChooseFiles,
  onClose,
  onImport,
  onParserChange,
  onTitleChange,
}: PdfUploadDialogProps) {
  if (!pendingUpload) {
    return null;
  }

  const progressPercent = uploadProgress
    ? Math.max(0, Math.min(100, Math.round((uploadProgress.completed / Math.max(uploadProgress.total, 1)) * 100)))
    : 0;

  return (
    <div className="dialog-backdrop" role="presentation">
      <div
        aria-labelledby="pdf-upload-dialog-title"
        aria-modal="true"
        className="dialog-shell upload-dialog-shell"
        role="dialog"
      >
        <div className="dialog-copy upload-dialog-copy">
          <div className="dialog-badge upload-dialog-badge">PDF Upload</div>
          <h3 id="pdf-upload-dialog-title">批量上传 PDF</h3>
          <p>
            当前后端会按你选择的 parser/chunk 策略入库。
            `naive / book / paper` 不会自动识别，本次导入会统一使用同一个策略。
          </p>
        </div>

        <div className="upload-dialog-grid">
          <section className="upload-dialog-section">
            <div className="upload-dialog-section-head">
              <strong>1. 选择 chunk 策略</strong>
              <span>{pendingUpload.files.length || 0} 份 PDF</span>
            </div>
            <div className="parser-option-list">
              {PARSER_OPTIONS.map((option) => (
                <button
                  className={
                    pendingUpload.parserId === option.value
                      ? "parser-option-card active"
                      : "parser-option-card"
                  }
                  disabled={busy}
                  key={option.value}
                  onClick={() => onParserChange(option.value)}
                  type="button"
                >
                  <strong>{option.label}</strong>
                  <span>{option.description}</span>
                </button>
              ))}
            </div>
          </section>

          <section className="upload-dialog-section">
            <div className="upload-dialog-section-head">
              <strong>2. 确认标题</strong>
              <button className="ghost-button compact-button" disabled={busy} onClick={onChooseFiles} type="button">
                {pendingUpload.files.length ? "重新选择文件" : "选择 PDF"}
              </button>
            </div>
            {pendingUpload.files.length ? (
              <div className="upload-file-list">
                {pendingUpload.files.map((entry, index) => (
                  <label
                    className={
                      uploadProgress?.fileStatuses[index]
                        ? `upload-file-card status-${uploadProgress.fileStatuses[index]}`
                        : "upload-file-card"
                    }
                    key={`${entry.file.name}-${index}`}
                  >
                    <span>{entry.file.name}</span>
                    <input
                      disabled={busy}
                      onChange={(event) => onTitleChange(index, event.target.value)}
                      placeholder="资料标题"
                      value={entry.title}
                    />
                  </label>
                ))}
              </div>
            ) : (
              <div className="upload-empty-state">
                <strong>还没有选择文件</strong>
                <span>先选 PDF，再统一确认标题并导入。</span>
              </div>
            )}
          </section>
        </div>

        {uploadProgress ? (
          <section className="upload-progress-panel compact" aria-live="polite">
            <div className="upload-progress-head">
              <strong>后台导入中</strong>
              <span>
                {uploadProgress.completed}/{uploadProgress.total} · 成功 {uploadProgress.uploadedCount} · 失败 {uploadProgress.failedCount}
              </span>
            </div>
            <div className="upload-progress-bar">
              <div className="upload-progress-bar-fill" style={{ width: `${progressPercent}%` }} />
            </div>
            <p className="upload-progress-copy">
              当前文件：{uploadProgress.currentFileName || "准备中"}
            </p>
          </section>
        ) : null}

        <div className="dialog-actions">
          <button className="ghost-button" disabled={busy} onClick={onClose} type="button">
            取消
          </button>
          <button
            disabled={
              busy ||
              !pendingUpload.parserId ||
              pendingUpload.files.length === 0 ||
              pendingUpload.files.some((entry) => !entry.title.trim())
            }
            onClick={onImport}
            type="button"
          >
            {busy ? "导入中..." : "批量导入并创建索引"}
          </button>
        </div>
      </div>
    </div>
  );
}
