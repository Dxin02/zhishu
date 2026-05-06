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
    .replace(/[ \t]{2,}/g, " ")
    .trim();
}

function renderInline(value: string) {
  return value
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\*([^*]+)\*/g, "<em>$1</em>");
}

function renderTableBlock(lines: string[]) {
  const markdownRows = lines
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) =>
      line
        .replace(/^\|/, "")
        .replace(/\|$/, "")
        .split("|")
        .map((cell) => escapeHtml(cell.trim())),
    );

  if (
    markdownRows.length >= 2 &&
    markdownRows[1]?.every((cell) => /^:?-{3,}:?$/.test(cell.replace(/&amp;/g, "&")))
  ) {
    const [head, _separator, ...body] = markdownRows;
    const headerHtml = `<tr>${head.map((cell) => `<th>${renderInline(cell)}</th>`).join("")}</tr>`;
    const bodyHtml = body
      .map((row) => `<tr>${row.map((cell) => `<td>${renderInline(cell)}</td>`).join("")}</tr>`)
      .join("");
    return `<div class="md-table"><table><thead>${headerHtml}</thead><tbody>${bodyHtml}</tbody></table></div>`;
  }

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
  let listType: "ul" | "ol" | null = null;
  let inTable = false;
  let tableLines: string[] = [];
  let paragraphLines: string[] = [];

  const flushParagraph = () => {
    if (paragraphLines.length === 0) return;
    output.push(`<p>${renderInline(paragraphLines.join("<br />"))}</p>`);
    paragraphLines = [];
  };

  const flushList = () => {
    if (!listType) return;
    output.push(`</${listType}>`);
    listType = null;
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

    const trimmedLine = line.trim();

    if (
      (line.includes("<td>") && line.includes("</td>")) ||
      (trimmedLine.startsWith("|") && trimmedLine.includes("|"))
    ) {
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

    if (/^\s*---+\s*$/.test(trimmedLine) || /^\s*\*\*\*+\s*$/.test(trimmedLine)) {
      flushParagraph();
      flushList();
      output.push("<hr />");
      continue;
    }

    const headingMatch = escapedLine.match(/^\s*(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      flushParagraph();
      flushList();
      const level = headingMatch[1].length;
      output.push(`<h${level}>${renderInline(headingMatch[2].trim())}</h${level}>`);
      continue;
    }

    const unorderedListMatch = escapedLine.match(/^\s*[-*]\s+(.+)$/);
    if (unorderedListMatch) {
      flushParagraph();
      if (listType !== "ul") {
        flushList();
        output.push("<ul>");
        listType = "ul";
      }
      output.push(`<li>${renderInline(unorderedListMatch[1])}</li>`);
      continue;
    }

    const orderedListMatch = escapedLine.match(/^\s*\d+\.\s+(.+)$/);
    if (orderedListMatch) {
      flushParagraph();
      if (listType !== "ol") {
        flushList();
        output.push("<ol>");
        listType = "ol";
      }
      output.push(`<li>${renderInline(orderedListMatch[1])}</li>`);
      continue;
    }

    if (listType) {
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
