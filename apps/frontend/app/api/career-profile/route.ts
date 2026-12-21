import { privatePreviewEnabled } from "../../../lib/private-preview";
import { workspaceEnabled, workspaceRequest } from "../../../lib/workspace";

const privateHeaders = {
  "Cache-Control": "no-store",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
};

async function forward(request: Request) {
  if (
    !workspaceEnabled() ||
    (privatePreviewEnabled() && request.method === "POST")
  )
    return new Response(null, { status: 404, headers: privateHeaders });
  const origin = request.headers.get("origin");
  if (!origin)
    return new Response(null, { status: 403, headers: privateHeaders });

  const headers = new Headers({ Origin: origin });
  for (const name of ["content-type", "content-length", "x-profile-revision"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }

  // Stream the file directly to the size-limited API. Node requires duplex for streams.
  const options: RequestInit & { duplex: "half" } = {
    method: request.method,
    body: request.body,
    duplex: "half",
    headers,
    signal: request.signal,
  };
  try {
    const response = await workspaceRequest(
      request.method === "POST" ? "profile/cv" : "profile",
      options,
      13_000,
    );
    const contentType = response.headers.get("content-type");
    return new Response(response.body, {
      status: response.status,
      headers: {
        ...privateHeaders,
        ...(contentType ? { "Content-Type": contentType } : {}),
      },
    });
  } catch {
    return new Response(null, { status: 503, headers: privateHeaders });
  }
}

export { forward as POST, forward as PUT, forward as DELETE };
