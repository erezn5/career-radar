"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { strings } from "../../lib/i18n";
import type { Locale } from "../../lib/search";

const maxAttempts = 12;
const intervalMs = 5000;
const deadlineMs = 60_000;

export function BackendRecovery({
  locale,
  href,
}: {
  locale: Locale;
  href: string;
}) {
  const router = useRouter();
  const refresh = router.refresh;
  const t = strings(locale);
  const [cycle, setCycle] = useState(0);
  const [state, setState] = useState<
    "checking" | "waiting" | "ready" | "stopped"
  >("checking");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const controller = new AbortController();
    const started = Date.now();
    let completedAttempts = 0;

    const check = async () => {
      if (cancelled) return;
      completedAttempts += 1;
      setAttempt(completedAttempts);
      setState("checking");
      try {
        const response = await fetch("/api/preview/readiness", {
          cache: "no-store",
          signal: AbortSignal.any([
            controller.signal,
            AbortSignal.timeout(3500),
          ]),
        });
        const result: unknown = await response.json();
        if (
          response.ok &&
          typeof result === "object" &&
          result !== null &&
          "status" in result &&
          result.status === "ready"
        ) {
          setState("ready");
          refresh();
          return;
        }
      } catch {
        // The single readiness GET is safe to repeat; no write is retried here.
      }
      if (cancelled) return;
      if (
        completedAttempts >= maxAttempts ||
        Date.now() - started >= deadlineMs
      ) {
        setState("stopped");
        return;
      }
      setState("waiting");
      timer = setTimeout(check, intervalMs);
    };

    void check();
    return () => {
      cancelled = true;
      controller.abort();
      if (timer) clearTimeout(timer);
    };
  }, [cycle, refresh]);

  const message =
    state === "ready"
      ? t.previewReady
      : state === "stopped"
        ? t.previewStopped
        : state === "waiting"
          ? t.previewWaiting
              .replace("{attempt}", String(attempt))
              .replace("{total}", String(maxAttempts))
          : t.previewStarting;

  return (
    <section className="backend-recovery" aria-live="polite">
      <p role={state === "stopped" ? "alert" : "status"}>
        {state !== "stopped" && <span className="spinner" aria-hidden="true" />}
        {message}
      </p>
      {state === "stopped" ? (
        <button
          className="button secondary"
          onClick={() => {
            setAttempt(0);
            setState("checking");
            setCycle((value) => value + 1);
          }}
          type="button"
        >
          {t.previewCheckAgain}
        </button>
      ) : null}
      <a className="button secondary" href={href}>
        {t.retry}
      </a>
    </section>
  );
}
