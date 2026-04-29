import { describe, expect, it, vi } from "vitest";

import { ApiError, ZhishuApiClient } from "./client";

describe("ZhishuApiClient", () => {
  it("sends JSON requests to the configured API base", async () => {
    const fetcher = vi.fn(async () => {
      return new Response(JSON.stringify({ status: "ok" }), {
        headers: { "Content-Type": "application/json" }
      });
    });
    const client = new ZhishuApiClient({ baseUrl: "http://api.test/api", fetcher });

    const result = await client.health();

    expect(result).toEqual({ status: "ok" });
    expect(fetcher).toHaveBeenCalledWith("http://api.test/api/health", {
      headers: { Accept: "application/json" },
      method: "GET"
    });
  });

  it("throws ApiError with response detail when a request fails", async () => {
    const fetcher = vi.fn(async () => {
      return new Response(JSON.stringify({ detail: "Topic not found" }), { status: 404 });
    });
    const client = new ZhishuApiClient({ baseUrl: "/api", fetcher });

    await expect(client.listSources("missing")).rejects.toMatchObject({
      status: 404,
      message: "Topic not found"
    });
  });
});
