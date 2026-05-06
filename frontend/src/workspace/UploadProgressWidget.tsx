import type { UploadProgress } from "./types";

type UploadProgressWidgetProps = {
  progress: UploadProgress | null;
};

export function UploadProgressWidget({ progress }: UploadProgressWidgetProps) {
  if (!progress) {
    return null;
  }

  const percent = Math.max(
    0,
    Math.min(100, Math.round((progress.completed / Math.max(progress.total, 1)) * 100)),
  );

  return (
    <aside aria-live="polite" className="upload-progress-widget">
      <div className="upload-progress-widget-head">
        <strong>{progress.spaceName} 正在导入</strong>
        <span>
          {progress.completed}/{progress.total}
        </span>
      </div>
      <div className="upload-progress-bar">
        <div className="upload-progress-bar-fill" style={{ width: `${percent}%` }} />
      </div>
      <p className="upload-progress-copy">
        当前文件：{progress.currentFileName || "准备中"}
      </p>
      <p className="upload-progress-copy">
        成功 {progress.uploadedCount} · 失败 {progress.failedCount}
      </p>
    </aside>
  );
}
