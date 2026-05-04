import { describe, expect, it } from "vitest";

import { renderMessageHtml } from "./renderMessage";

describe("renderMessageHtml", () => {
  it("renders paragraphs and inline formatting", () => {
    const html = renderMessageHtml("这是 **重点**，还有 `code`。\n下一行。");
    expect(html).toContain("<p>这是 <strong>重点</strong>，还有 <code>code</code>。<br />下一行。</p>");
  });

  it("renders unordered lists", () => {
    const html = renderMessageHtml("- 第一项\n- 第二项");
    expect(html).toBe("<ul><li>第一项</li><li>第二项</li></ul>");
  });

  it("renders fenced code blocks", () => {
    const html = renderMessageHtml("```ts\nconst a = 1;\n```");
    expect(html).toBe("<pre><code>const a = 1;</code></pre>");
  });

  it("renders html td rows as a table block", () => {
    const html = renderMessageHtml("<tr><td>列1</td><td>列2</td></tr>\n<tr><td>A</td><td>B</td></tr>");
    expect(html).toContain("<table>");
    expect(html).toContain("<th>列1</th>");
    expect(html).toContain("<td>A</td>");
  });

  it("escapes html before rendering", () => {
    const html = renderMessageHtml("<script>alert(1)</script>");
    expect(html).toBe("<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>");
  });
});
