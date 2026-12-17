import Link from "next/link";
import { Columns3, Compass, List, Search } from "lucide-react";
import { notFound, redirect } from "next/navigation";
import { Suspense } from "react";
import { z } from "zod";
import { loadAccount } from "../../../../lib/account";
import { strings } from "../../../../lib/i18n";
import { pipelineCopy, stages, type Stage } from "../../../../lib/pipeline";
import { jobsLink, type Locale, type QueryInput } from "../../../../lib/search";
import { readLocale, type LocaleParams } from "../../../../lib/server-locale";
import {
  loadApplications,
  loadRecommendations,
  loadSaved,
  readOffset,
  recommendationsEnabled,
  workspaceEnabled,
} from "../../../../lib/workspace";
import { CareerPipeline } from "../../../components/career-pipeline";
import { ExplorerFilters } from "../../../components/explorer-filters";
import { Shell } from "../../../components/shell";
import { WorkspaceFailure } from "../../../components/personal-page";
import { Loading } from "../../../components/states";

export const dynamic = "force-dynamic";

async function Pipeline({
  locale,
  view,
  stage,
  term,
  offset,
}: {
  locale: Locale;
  view: "board" | "list";
  stage?: Stage;
  term: string;
  offset: number;
}) {
  const copy = pipelineCopy(locale);
  const t = strings(locale);
  const base = `/${locale}/pipeline`;
  function href(mode: "board" | "list", next = 0) {
    const params = new URLSearchParams({ view: mode });
    if (stage) params.set("stage", stage);
    if (term) params.set("q", term);
    if (next) params.set("offset", String(next));
    return `${base}?${params}`;
  }
  try {
    const [saved, apps, matches] = await Promise.all([
      !stage || stage === "saved"
        ? loadSaved(offset, undefined, { term })
        : null,
      stage !== "saved" ? loadApplications(offset, stage, term) : null,
      recommendationsEnabled()
        ? loadRecommendations("best").catch(() => null)
        : null,
    ]);
    const scores =
      matches && "items" in matches
        ? Object.fromEntries(
            matches.items.map((item) => [item.canonical_id, item.score]),
          )
        : {};
    return (
      <>
        <div className="pipeline-toolbar">
          <nav className="segmented" aria-label={copy.view}>
            {(["board", "list"] as const).map((mode) => (
              <Link
                key={mode}
                href={href(mode, offset)}
                aria-current={view === mode ? "page" : undefined}
              >
                {mode === "board" ? (
                  <Columns3 size={17} aria-hidden="true" />
                ) : (
                  <List size={17} aria-hidden="true" />
                )}
                {copy[mode]}
              </Link>
            ))}
          </nav>
          <ExplorerFilters
            label={t.filters}
            selected={Number(Boolean(stage)) + Number(Boolean(term))}
            openOnMobile={view === "list"}
          >
            <form
              method="get"
              action={base}
              role="search"
              aria-label={copy.search}
            >
              <input type="hidden" name="view" value={view} />
              <label className="field pipeline-search">
                <Search size={17} aria-hidden="true" />
                <span className="sr-only">{copy.search}</span>
                <input
                  name="q"
                  type="search"
                  defaultValue={term}
                  key={term}
                  maxLength={120}
                  placeholder={copy.search}
                />
              </label>
              <label className="field">
                <span className="sr-only">{copy.stageFilter}</span>
                <select
                  name="stage"
                  defaultValue={stage ?? ""}
                  key={stage ?? ""}
                >
                  <option value="">{copy.allStages}</option>
                  {stages.map((value) => (
                    <option key={value} value={value}>
                      {copy.stages[value]}
                    </option>
                  ))}
                </select>
              </label>
              <button type="submit" className="button secondary">
                {t.applyFilters}
              </button>
            </form>
          </ExplorerFilters>
        </div>
        <CareerPipeline
          key={stage ?? "all"}
          cards={[...(saved?.items ?? []), ...(apps?.items ?? [])]}
          locale={locale}
          scores={scores}
          view={view}
          filter={stage}
        />
        {(offset > 0 || saved?.has_more || apps?.has_more) && (
          <nav className="pagination" aria-label={t.pagination}>
            {offset > 0 && (
              <Link href={href(view, Math.max(0, offset - 50))}>
                {copy.previousBatch}
              </Link>
            )}
            {offset < 1_000_000 && (saved?.has_more || apps?.has_more) && (
              <Link href={href(view, offset + 50)}>{copy.nextBatch}</Link>
            )}
          </nav>
        )}
      </>
    );
  } catch {
    return <WorkspaceFailure locale={locale} href={href(view, offset)} />;
  }
}

export default async function Page({
  params,
  searchParams,
}: LocaleParams & { searchParams: Promise<QueryInput> }) {
  if (!workspaceEnabled()) notFound();
  const [locale, account, query] = await Promise.all([
    readLocale(params),
    loadAccount(),
    searchParams,
  ]);
  if (!account.user && !account.failed)
    redirect(`/${locale}/sign-in?destination=pipeline`);
  const copy = pipelineCopy(locale);
  const t = strings(locale);
  const view = query.view === "list" ? "list" : "board";
  const stage = z.enum(stages).safeParse(query.stage).data;
  const term = typeof query.q === "string" ? query.q.trim().slice(0, 120) : "";
  const offset = readOffset(query.offset);
  return (
    <Shell locale={locale} section="pipeline">
      <div className="pipeline-page">
        <header className="pipeline-heading">
          <div>
            <h1>{copy.title}</h1>
            <p className="muted">{copy.introduction}</p>
          </div>
          <Link className="button primary" href={jobsLink(locale)}>
            <Compass size={17} aria-hidden="true" />
            {t.explore}
          </Link>
        </header>
        {account.failed ? (
          <WorkspaceFailure locale={locale} href={`/${locale}/pipeline`} />
        ) : (
          <Suspense fallback={<Loading locale={locale} />}>
            <Pipeline
              locale={locale}
              view={view}
              stage={stage}
              term={term}
              offset={offset}
            />
          </Suspense>
        )}
      </div>
    </Shell>
  );
}
