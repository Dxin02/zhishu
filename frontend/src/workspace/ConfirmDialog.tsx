import type { ConfirmAction } from "./types";

type ConfirmDialogProps = {
  action: ConfirmAction | null;
  busy: boolean;
  onCancel: () => void;
  onConfirm: () => void;
};

export function ConfirmDialog({
  action,
  busy,
  onCancel,
  onConfirm,
}: ConfirmDialogProps) {
  if (!action) {
    return null;
  }

  return (
    <div className="dialog-backdrop" role="presentation">
      <div
        aria-labelledby="confirm-dialog-title"
        aria-modal="true"
        className="dialog-shell"
        role="dialog"
      >
        <div className="dialog-copy">
          <div className="dialog-badge">删除确认</div>
          <h3 id="confirm-dialog-title">{action.title}</h3>
          <p>{action.message}</p>
        </div>
        <div className="dialog-actions">
          <button
            className="ghost-button"
            disabled={busy}
            onClick={onCancel}
            type="button"
          >
            取消
          </button>
          <button
            className="danger-solid-button"
            disabled={busy}
            onClick={onConfirm}
            type="button"
          >
            {busy ? "处理中..." : "确认删除"}
          </button>
        </div>
      </div>
    </div>
  );
}
