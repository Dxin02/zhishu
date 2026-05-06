import { renderMessageHtml } from "../chat/renderMessage";
import { api, ApiError } from "../api/client";
import type { ChatSession, Chunk, RetrieveHit, Source } from "../api/types";
import type { ChunkKind } from "./types";

export function summarizeSessionPreview(session: ChatSession) {
  const trimmed = (session.summary || "").trim();
  if (!trimmed) return "恢复这轮资料对话";
  if (trimmed.startsWith("{")) {
    try {
      const parsed = JSON.parse(trimmed) as {
        topic?: string;
        current_focus?: string;
        known_facts?: string[];
      };
      const parts = [parsed.topic, parsed.current_focus, parsed.known_facts?.[0]]
        .map((item) => (item || "").trim())
        .filter(Boolean);
      if (parts.length > 0) {
        return truncateText(parts.join(" · "), 78);
      }
    } catch {
      // ignore
    }
  }
  return truncateText(trimmed.replace(/\s+/g, " "), 78);
}

export function parseStoredCitations(metadata?: Record<string, string>) {
  const raw = metadata?.citations;
  if (!raw) return undefined;
  try {
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as RetrieveHit[]) : undefined;
  } catch {
    return undefined;
  }
}

export function truncateText(value: string, limit: number) {
  if (value.length <= limit) return value;
  return `${value.slice(0, limit - 1).trimEnd()}…`;
}

export function sourceSummary(source: Source) {
  const summary = String(source.metadata.source_summary || "").trim();
  if (summary) return truncateText(summary.replace(/\s+/g, " "), 280);
  return "摘要尚未提取。后续会从文献 abstract 或开头段落自动回填。";
}

export function formatScore(score: unknown) {
  if (typeof score !== "number") return "score: -";
  return `score: ${score.toFixed(3)}`;
}

export function formatChunkMeta(chunk: Chunk, index: number) {
  const page = typeof chunk.page_no === "number" ? `第 ${chunk.page_no} 页` : "页码未知";
  const section = chunk.section_path?.filter(Boolean).join(" / ");
  const kind = formatChunkKindLabel(chunkKind(chunk));
  return [kind, section || `Chunk ${index + 1}`, page].join(" · ");
}

export function formatRetrieveHitTitle(sources: Source[], hit: RetrieveHit) {
  const sourceTitle = sourceTitleByHit(sources, hit);
  const sectionPath = normalizeSectionPath(hit.section_path);
  const rawTitle = String(hit.title || "").trim();
  const generic = isGenericHitTitle(rawTitle);
  if (sectionPath.length > 0) {
    return sectionPath[sectionPath.length - 1];
  }
  if (!generic && rawTitle) {
    return rawTitle;
  }
  return sourceTitle || "命中片段";
}

export function formatRetrieveHitMeta(sources: Source[], hit: RetrieveHit, showSource: boolean) {
  const parts: string[] = [];
  const sourceTitle = sourceTitleByHit(sources, hit);
  const sectionPath = normalizeSectionPath(hit.section_path);
  if (showSource && sourceTitle) {
    parts.push(sourceTitle);
  }
  if (sectionPath.length > 0) {
    parts.push(sectionPath.join(" / "));
  }
  parts.push(formatScore(hit.score));
  return parts.join(" · ");
}

export function formatCitationMeta(sources: Source[], hit: RetrieveHit) {
  const sourceTitle = sourceTitleByHit(sources, hit);
  const sectionPath = normalizeSectionPath(hit.section_path);
  const page = typeof hit.page_no === "number" ? `第 ${hit.page_no} 页` : "";
  const kind = formatChunkKindLabel(hitKind(hit));
  return [sourceTitle, kind, sectionPath.join(" / "), page].filter(Boolean).join(" · ");
}

export function renderRetrieveHitPreview(hit: RetrieveHit) {
  const kind = hitKind(hit);
  if (kind === "table") {
    return (
      <div className="hit-preview hit-preview-table">
        <span className="hit-type-badge">表格</span>
        <p>{tableSummaryFromMetadata(hit.metadata, hit.snippet || hit.text || "命中了表格块。")}</p>
      </div>
    );
  }
  if (kind === "image") {
    return (
      <div className="hit-preview hit-preview-media">
        <span className="hit-type-badge">多媒体</span>
        <p>{mediaSummaryFromMetadata(hit.metadata, hit.snippet || hit.text || "命中了图片/图表块。")}</p>
      </div>
    );
  }
  return <p>{String(hit.snippet || hit.text || "没有返回片段。")}</p>;
}

export function renderCitationPreview(hit: RetrieveHit, spaceId: string) {
  const kind = hitKind(hit);
  if (kind === "table") {
    const tableHtml = resolveTableHtml(hit.metadata);
    return (
      <div className="citation-preview">
        {tableHtml ? (
          <div
            className="citation-table-shell"
            dangerouslySetInnerHTML={{ __html: sanitizeTableHtml(tableHtml) }}
          />
        ) : (
          <p>{tableSummaryFromMetadata(hit.metadata, String(hit.snippet || hit.text || "命中了表格块。"))}</p>
        )}
      </div>
    );
  }
  if (kind === "image") {
    const sourceId = typeof hit.source_id === "string" ? hit.source_id : "";
    const assetRef = firstAssetRef(hit.metadata);
    const assetUrl =
      spaceId && sourceId && assetRef ? api.workspaceSourceAssetUrl(spaceId, sourceId, assetRef) : "";
    return (
      <div className="citation-preview">
        {assetUrl ? (
          <div className="citation-image-shell">
            <img
              alt={String(hit.text || hit.title || "citation media")}
              className="citation-image"
              src={assetUrl}
            />
          </div>
        ) : null}
        <p>{mediaSummaryFromMetadata(hit.metadata, String(hit.snippet || hit.text || "命中了图片/图表块。"))}</p>
      </div>
    );
  }
  return (
    <div className="citation-preview">
      <p>{String(hit.snippet || hit.text || "没有返回依据摘要。")}</p>
    </div>
  );
}

export function renderChunkPreview(chunk: Chunk, spaceId: string) {
  const kind = chunkKind(chunk);
  if (kind === "table") {
    const tableHtml = resolveTableHtml(chunk.metadata);
    const caption = tableCaption(chunk.metadata);
    return (
      <div className="chunk-content">
        {caption ? <div className="media-caption">{caption}</div> : null}
        {tableHtml ? (
          <div
            className="chunk-table-shell"
            dangerouslySetInnerHTML={{ __html: sanitizeTableHtml(tableHtml) }}
          />
        ) : (
          <div
            className="chunk-content"
            dangerouslySetInnerHTML={{
              __html: renderMessageHtml(String(chunk.text || "这个表格块没有正文。")),
            }}
          />
        )}
        {tableFootnote(chunk.metadata) ? (
          <div className="media-footnote">{tableFootnote(chunk.metadata)}</div>
        ) : null}
      </div>
    );
  }

  if (kind === "image") {
    const assetRef = firstAssetRef(chunk.metadata);
    const assetUrl =
      spaceId && chunk.source_id && assetRef
        ? api.workspaceSourceAssetUrl(spaceId, chunk.source_id, assetRef)
        : "";
    return (
      <div className="chunk-content">
        <div className="media-card">
          <div className="media-card-head">
            <span className="media-kind">{imageKindLabel(chunk.metadata)}</span>
            <span>{assetRefSummary(chunk.metadata)}</span>
          </div>
          {assetUrl ? (
            <div className="media-preview-shell">
              <img alt={String(chunk.text || chunk.title || "media preview")} className="media-preview-image" src={assetUrl} />
            </div>
          ) : null}
          <div
            className="media-card-body"
            dangerouslySetInnerHTML={{
              __html: renderMessageHtml(String(chunk.text || "这个媒体块没有可展示说明。")),
            }}
          />
        </div>
      </div>
    );
  }

  return (
    <div
      className="chunk-content"
      dangerouslySetInnerHTML={{
        __html: renderMessageHtml(chunk.text || "这个 chunk 没有正文。"),
      }}
    />
  );
}

export function errorMessage(error: unknown) {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return String(error);
}

function sourceTitleByHit(sources: Source[], hit: RetrieveHit) {
  const sourceId = typeof hit.source_id === "string" ? hit.source_id : "";
  return sources.find((source) => source.source_id === sourceId)?.title || "";
}

function chunkKind(chunk: Chunk): ChunkKind {
  const docType = String(chunk.metadata?.doc_type || "").trim().toLowerCase();
  if (docType === "table") return "table";
  if (docType === "image") return "image";
  return "text";
}

function hitKind(hit: RetrieveHit): ChunkKind {
  const metadata = isRecord(hit.metadata) ? hit.metadata : {};
  const docType = String(metadata.doc_type || "").trim().toLowerCase();
  if (docType === "table") return "table";
  if (docType === "image") return "image";
  return "text";
}

function formatChunkKindLabel(kind: ChunkKind) {
  if (kind === "table") return "表格块";
  if (kind === "image") return "媒体块";
  return "文本块";
}

function resolveTableHtml(metadata: unknown) {
  if (!isRecord(metadata)) return "";
  const html = metadata.table_html ?? metadata.html ?? metadata.table_body;
  return typeof html === "string" ? html.trim() : "";
}

function tableCaption(metadata: unknown) {
  if (!isRecord(metadata)) return "";
  const value = metadata.table_caption;
  if (Array.isArray(value)) {
    return value.map((item) => String(item || "").trim()).filter(Boolean).join(" ");
  }
  if (typeof value === "string") {
    return value.trim();
  }
  return "";
}

function tableFootnote(metadata: unknown) {
  if (!isRecord(metadata)) return "";
  const value = metadata.table_footnote;
  if (Array.isArray(value)) {
    return value.map((item) => String(item || "").trim()).filter(Boolean).join(" ");
  }
  if (typeof value === "string") {
    return value.trim();
  }
  return "";
}

function tableSummaryFromMetadata(metadata: unknown, fallback: string) {
  const caption = tableCaption(metadata);
  if (caption) return caption;
  return truncateText(String(fallback || "命中了表格块。").replace(/\s+/g, " "), 180);
}

function mediaSummaryFromMetadata(metadata: unknown, fallback: string) {
  const figureKind = imageKindLabel(metadata);
  const asset = assetRefSummary(metadata);
  const base = truncateText(String(fallback || "命中了图片/图表块。").replace(/\s+/g, " "), 180);
  return [figureKind, asset, base].filter(Boolean).join(" · ");
}

function imageKindLabel(metadata: unknown) {
  if (!isRecord(metadata)) return "图像";
  const blockType = String(metadata.media_block_type || metadata.figure_kind || "").trim();
  if (!blockType) return "图像";
  if (blockType === "chart") return "图表";
  if (blockType === "figure") return "插图";
  if (blockType === "image") return "图片";
  return blockType;
}

function assetRefSummary(metadata: unknown) {
  if (!isRecord(metadata)) return "";
  const refs = metadata.asset_refs;
  if (!Array.isArray(refs) || refs.length === 0) return "未暴露图片 URL";
  return refs.map((item) => String(item || "").trim()).filter(Boolean).join(", ");
}

function firstAssetRef(metadata: unknown) {
  if (!isRecord(metadata)) return "";
  const refs = metadata.asset_refs;
  if (!Array.isArray(refs) || refs.length === 0) return "";
  return String(refs[0] || "").trim();
}

function sanitizeTableHtml(html: string) {
  const trimmed = html.trim();
  if (!trimmed) return "";
  if (trimmed.includes("<table")) {
    return `<div class="md-table">${trimmed}</div>`;
  }
  return renderMessageHtml(trimmed);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function normalizeSectionPath(value: unknown) {
  if (!Array.isArray(value)) return [];
  return value
    .map((item) => String(item || "").trim())
    .filter(Boolean);
}

function isGenericHitTitle(value: string) {
  const normalized = value.trim().toLowerCase();
  return !normalized || normalized === "article" || normalized === "untitled";
}
