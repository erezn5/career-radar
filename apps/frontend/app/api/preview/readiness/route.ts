import { NextRequest } from "next/server";
import {
  matchesPreviewHost,
  privatePreviewConfig,
  previewCacheHeaders,
} from "../../../../lib/private-preview";
import { backendFetch } from "../../../../lib/request-diagnostics";

export async function GET(request: NextRequest) {
  const config = privatePreviewConfig();
  if (!config || !matchesPreviewHost(request, config.browser))
    return new Response(null, { status: 404, headers: previewCacheHeaders });

  try {
    const response = await backendFetch(
      `${config.upstream}/ready`,
      { cache: "no-store", redirect: "error" },
      2500,
    );
    if (!response.ok)
      return Response.json(
        { status: "starting" },
        { headers: previewCacheHeaders },
      );
    const result: unknown = await response.json();
    const ready =
      typeof result === "object" &&
      result !== null &&
      "status" in result &&
      result.status === "ready";
    return Response.json(
      { status: ready ? "ready" : "starting" },
      { headers: previewCacheHeaders },
    );
  } catch {
    return Response.json(
      { status: "starting" },
      { headers: previewCacheHeaders },
    );
  }
}
