"use client";

import { useActionState, type ReactNode } from "react";
import type { WorkspaceActionState } from "../../lib/workspace-actions";
import { strings } from "../../lib/i18n";
import type { Locale } from "../../lib/search";

export function WorkspaceForm({
  action,
  locale,
  label,
  success,
  children,
  compact = false,
}: {
  action: (
    state: WorkspaceActionState,
    form: FormData,
  ) => Promise<WorkspaceActionState>;
  locale: Locale;
  label: string;
  success: string;
  children?: ReactNode;
  compact?: boolean;
}) {
  const t = strings(locale);
  const [state, submit, pending] = useActionState(action, "idle");
  const messages = {
    idle: "",
    success,
    failed: t.workspaceFailure,
    invalid: t.workspaceInvalid,
    expired: t.workspaceExpired,
    duplicate: t.applicationDuplicate,
  };
  return (
    <form
      action={submit}
      className={compact ? "workspace-form compact" : "workspace-form"}
    >
      {children}
      <button
        type="submit"
        className={compact ? "button secondary" : "button primary"}
        disabled={pending}
      >
        {pending ? t.workspaceSaving : label}
      </button>
      <p role={state === "success" || state === "idle" ? "status" : "alert"}>
        {!pending && messages[state]}
      </p>
      {state === "expired" ? (
        <a href={`/${locale}/sign-in`}>{t.signIn}</a>
      ) : null}
    </form>
  );
}
