type RequestDiagnostic = {
  request_path: string;
  http_status: number;
  duration_ms: number;
  correlation_id: string;
  exception_category: string | null;
};

function diagnosticPath(input: RequestInfo | URL) {
  try {
    return new URL(
      input instanceof Request ? input.url : input.toString(),
      "https://careerradar.invalid",
    ).pathname;
  } catch {
    return "/invalid-url";
  }
}

export function correlationId() {
  return crypto.randomUUID();
}

function logFailure(diagnostic: RequestDiagnostic) {
  console.warn(
    JSON.stringify({
      event: "backend_request_failed",
      timestamp: new Date().toISOString(),
      ...diagnostic,
    }),
  );
}

function category(error: unknown) {
  if (
    error instanceof DOMException &&
    ["AbortError", "TimeoutError"].includes(error.name)
  )
    return "timeout";
  if (error instanceof TypeError) return "network_error";
  return "request_error";
}

export async function backendFetch(
  input: RequestInfo | URL,
  init: RequestInit,
  timeoutMs: number,
) {
  const id = correlationId();
  const headers = new Headers(init.headers);
  headers.set("X-Correlation-ID", id);
  const started = performance.now();
  try {
    const response = await fetch(input, {
      ...init,
      headers,
      signal: init.signal
        ? AbortSignal.any([init.signal, AbortSignal.timeout(timeoutMs)])
        : AbortSignal.timeout(timeoutMs),
    });
    if (!response.ok) {
      logFailure({
        request_path: diagnosticPath(input),
        http_status: response.status,
        duration_ms: Math.round(performance.now() - started),
        correlation_id: id,
        exception_category: "http_error",
      });
    }
    return response;
  } catch (error) {
    logFailure({
      request_path: diagnosticPath(input),
      http_status: 0,
      duration_ms: Math.round(performance.now() - started),
      correlation_id: id,
      exception_category: category(error),
    });
    throw error;
  }
}
