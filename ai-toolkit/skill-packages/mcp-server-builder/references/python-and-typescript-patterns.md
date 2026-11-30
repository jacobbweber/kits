# Python (`FastMCP`) & TypeScript (`McpServer`) Blueprints

## 1. Python (`mcp` SDK — `FastMCP` + Pydantic v2)

### Key Practices
- Manage `httpx.AsyncClient` lifecycle via `FastMCP(..., lifespan=...)` rather than opening a new TCP/TLS pool per tool call.
- Configure `logging.basicConfig(stream=sys.stderr)` immediately at module load so third-party libraries never pollute `stdout`.
- Enforce `ConfigDict(str_strip_whitespace=True, extra="forbid")` on Pydantic input models.

### Minimal Production Skeleton (`server.py`)

```python
from __future__ import annotations

import json
import logging
import os
import sys
from contextlib import asynccontextmanager
from enum import Enum
from typing import Any

import httpx
from mcp.server.fastmcp import Context, FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field

# CRITICAL: Keep stdout strictly clean for stdio JSON-RPC frames
logging.basicConfig(level=logging.INFO, stream=sys.stderr)
logger = logging.getLogger("service_mcp")

CHARACTER_LIMIT = 25_000
API_BASE_URL = os.environ.get("SERVICE_API_URL", "https://api.example.com/v1")


@asynccontextmanager
async def app_lifespan(_server: FastMCP):
    token = os.environ.get("SERVICE_API_TOKEN", "")
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    async with httpx.AsyncClient(base_url=API_BASE_URL, headers=headers, timeout=20.0) as client:
        yield {"http": client}


mcp = FastMCP("service_mcp", lifespan=app_lifespan)


class ResponseFormat(str, Enum):
    CONCISE = "concise"
    JSON = "json"


class SearchItemsInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    query: str = Field(..., min_length=1, max_length=200, description="Search phrase, e.g. 'payment timeout'")
    limit: int = Field(default=20, ge=1, le=100, description="Max items to return (1-100)")
    cursor: str | None = Field(default=None, description="Pagination cursor from previous response")
    format: ResponseFormat = Field(default=ResponseFormat.CONCISE, description="'concise' markdown or 'json'")


def clamp_output(text: str) -> str:
    if len(text) <= CHARACTER_LIMIT:
        return text
    return text[:CHARACTER_LIMIT] + "\n\n[Truncated at 25,000 chars. Narrow 'query' or reduce 'limit'.]"


def format_http_error(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        if code == 401:
            return "Error (401 Unauthorized): Verify SERVICE_API_TOKEN is set and unexpired."
        if code == 404:
            return "Error (404 Not Found): Resource ID does not exist. Use service_search_items first."
        if code == 429:
            return "Error (429 Rate Limited): Retry with a smaller limit after a brief pause."
        return f"Error (HTTP {code}): Upstream API rejected request."
    if isinstance(exc, httpx.TimeoutException):
        return "Error (Timeout): Upstream service took >20s. Narrow filters and retry."
    return f"Error ({type(exc).__name__}): Unexpected request failure."


@mcp.tool(
    name="service_search_items",
    annotations=ToolAnnotations(
        title="Search Service Items",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    ),
)
async def service_search_items(params: SearchItemsInput, ctx: Context) -> str:
    """Search items by keyword with bounded pagination. Use before fetching details by ID."""
    client: httpx.AsyncClient = ctx.request_context.lifespan_context["http"]
    try:
        resp = await client.get(
            "/items",
            params={"q": params.query, "limit": params.limit, **({"cursor": params.cursor} if params.cursor else {})},
        )
        resp.raise_for_status()
        payload: dict[str, Any] = resp.json()
    except Exception as exc:
        return format_http_error(exc)

    if params.format == ResponseFormat.JSON:
        return clamp_output(json.dumps(payload, indent=2))

    items = payload.get("items", [])
    if not items:
        return f"No items matched query '{params.query}'."
    lines = [f"Found {len(items)} item(s) (has_more={payload.get('has_more', False)}, next_cursor={payload.get('next_cursor')}):"]
    for item in items:
        lines.append(f"- [{item['id']}] {item['title']} (status={item.get('status', 'unknown')})")
    return clamp_output("\n".join(lines))


if __name__ == "__main__":
    # Default local stdio; pass transport="streamable-http" for remote HTTP deployments
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    mcp.run(transport=transport)
```

---

## 2. Node / TypeScript (`@modelcontextprotocol/sdk` + `zod`)

### Key Practices
- Enable `"strict": true` in `tsconfig.json` and use ESM `.js` import extensions when compiling with `Node16`/`NodeNext`.
- Redirect all operational logs via `console.error(...)` (never `console.log(...)` on `stdio`).
- Return `{ content: [{ type: "text", text }], isError: true }` on handled domain/API errors so the host surfaces clean tool-level error feedback without crashing the server session.

### Minimal Production Skeleton (`src/index.ts`)

```typescript
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";

const CHARACTER_LIMIT = 25_000;

const server = new McpServer({
  name: "service-mcp-server",
  version: "1.0.0",
});

function clampOutput(text: string): string {
  return text.length <= CHARACTER_LIMIT
    ? text
    : `${text.slice(0, CHARACTER_LIMIT)}\n\n[Truncated at 25,000 chars. Narrow filters or lower limit.]`;
}

server.registerTool(
  "service_get_item",
  {
    title: "Get Service Item",
    description: "Fetch a single item by stable ID. Use after service_search_items.",
    inputSchema: {
      item_id: z.string().min(1).max(64).describe("Stable item ID, e.g. 'itm_9482'"),
    },
    annotations: {
      readOnlyHint: true,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: true,
    },
  },
  async ({ item_id }) => {
    try {
      const apiUrl = process.env.SERVICE_API_URL ?? "https://api.example.com/v1";
      const res = await fetch(`${apiUrl}/items/${encodeURIComponent(item_id)}`, {
        headers: {
          Accept: "application/json",
          ...(process.env.SERVICE_API_TOKEN ? { Authorization: `Bearer ${process.env.SERVICE_API_TOKEN}` } : {}),
        },
        signal: AbortSignal.timeout(15_000),
      });

      if (res.status === 404) {
        return {
          isError: true,
          content: [{ type: "text", text: `Item '${item_id}' not found. Search first with service_search_items.` }],
        };
      }
      if (!res.ok) {
        return {
          isError: true,
          content: [{ type: "text", text: `Upstream HTTP ${res.status}. Check credentials or retry.` }],
        };
      }

      const data = await res.json();
      return {
        content: [{ type: "text", text: clampOutput(JSON.stringify(data, null, 2)) }],
      };
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      return {
        isError: true,
        content: [{ type: "text", text: `Request failed (${msg}). Verify network and SERVICE_API_URL.` }],
      };
    }
  }
);

async function main(): Promise<void> {
  const transport = new StdioServerTransport();
  await server.connect(transport);
  console.error("service-mcp-server running on stdio");
}

main().catch((err) => {
  console.error("Fatal startup error:", err);
  process.exit(1);
});
```
