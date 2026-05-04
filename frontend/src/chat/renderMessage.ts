function escapeHtml(value: string) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function stripSourceMarkers(value: string) {
  return value
    .replace(/\[来源[：:][^[\]]+\]/g, "")
    .replace(/【来源[：:][^【】]+】/g, "")
    .replace(/\s{2,}/g, " ")
    .trim();
}

function renderInline(value: string) {
  return value
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>");
}

function renderTableBlock(lines: string[]) {
  const rows = lines
    .map((line) => {
      const cells = [...line.matchAll(/<td>(.*?)<\/td>/g)].map((match) => escapeHtml(match[1] ?? ""));
      return cells;
    })
    .filter((cells) => cells.length > 0);

  if (rows.length === 0) {
    return "";
  }

  const [head, ...body] = rows;
  const headerHtml = `<tr>${head.map((cell) => `<th>${cell}</th>`).join("")}</tr>`;
  const bodyHtml = body
    .map((row) => `<tr>${row.map((cell) => `<td>${cell}</td>`).join("")}</tr>`)
    .join("");
  return `<div class="md-table"><table><thead>${headerHtml}</thead><tbody>${bodyHtml}</tbody></table></div>`;
}

export function renderMessageHtml(markdown: string) {
  const normalized = stripSourceMarkers(markdown || "").replace(/\r\n/g, "\n");
  const lines = normalized.split("\n");
  const output: string[] = [];
  let inCodeBlock = false;
  let codeLines: string[] = [];
  let inList = false;
  let inTable = false;
  let tableLines: string[] = [];
  let paragraphLines: string[] = [];

  const flushParagraph = () => {
    if (paragraphLines.length === 0) return;
    output.push(`<p>${renderInline(paragraphLines.join("<br />"))}</p>`);
    paragraphLines = [];
  };

  const flushList = () => {
    if (!inList) return;
    output.push("</ul>");
    inList = false;
  };

  const flushCodeBlock = () => {
    if (!inCodeBlock) return;
    output.push(`<pre><code>${codeLines.join("\n")}</code></pre>`);
    inCodeBlock = false;
    codeLines = [];
  };

  const flushTable = () => {
    if (!inTable) return;
    output.push(renderTableBlock(tableLines));
    inTable = false;
    tableLines = [];
  };

  for (const line of lines) {
    if (line.trim().startsWith("```")) {
      flushParagraph();
      flushList();
      flushTable();
      if (inCodeBlock) {
        flushCodeBlock();
      } else {
        inCodeBlock = true;
      }
      continue;
    }

    if (inCodeBlock) {
      codeLines.push(line);
      continue;
    }

    if (line.includes("<td>") && line.includes("</td>")) {
      flushParagraph();
      flushList();
      inTable = true;
      tableLines.push(line);
      continue;
    }

    if (inTable) {
      flushTable();
    }

    if (!line.trim()) {
      flushParagraph();
      flushList();
      flushTable();
      continue;
    }

    const escapedLine = escapeHtml(line);
    const listMatch = escapedLine.match(/^\s*[-*]\s+(.+)$/);
    if (listMatch) {
      flushParagraph();
      if (!inList) {
        output.push("<ul>");
        inList = true;
      }
      output.push(`<li>${renderInline(listMatch[1])}</li>`);
      continue;
    }

    if (inList) {
      flushList();
    }

    paragraphLines.push(escapedLine.trim());
  }

  flushParagraph();
  flushList();
  flushTable();
  flushCodeBlock();

  return output.join("");
}
