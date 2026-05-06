import type { EntityEditorDialogProps } from "./types";

export function EntityEditorDialog({
  action,
  busy,
  onChangeDescription,
  onChangeName,
  onClose,
  onDelete,
  onSave,
}: EntityEditorDialogProps) {
  if (!action) {
    return null;
  }

  return (
    <div className="dialog-backdrop" role="presentation">
      <div
        aria-labelledby="entity-editor-dialog-title"
        aria-modal="true"
        className="dialog-shell entity-editor-shell"
        role="dialog"
      >
        <div className="dialog-copy">
          <div className="dialog-badge neutral-badge">编辑</div>
          <h3 id="entity-editor-dialog-title">{action.title}</h3>
          <p>{action.subtitle}</p>
        </div>

        <div className="entity-editor-form">
          <label className="entity-editor-field">
            <span>标题</span>
            <input
              disabled={busy}
              onChange={(event) => onChangeName(event.target.value)}
              placeholder="输入标题"
              value={action.name}
            />
          </label>

          {action.kind === "space" ? (
            <label className="entity-editor-field">
              <span>简介</span>
              <textarea
                disabled={busy}
                onChange={(event) => onChangeDescription(event.target.value)}
                placeholder="输入简介"
                value={action.description}
              />
            </label>
          ) : null}
        </div>

        <div className="entity-editor-actions">
          <button className="danger-button" disabled={busy} onClick={onDelete} type="button">
            {action.deleteLabel}
          </button>
          <div className="dialog-actions">
            <button className="ghost-button" disabled={busy} onClick={onClose} type="button">
              取消
            </button>
            <button disabled={busy || !action.name.trim()} onClick={onSave} type="button">
              {busy ? "处理中..." : "保存修改"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
