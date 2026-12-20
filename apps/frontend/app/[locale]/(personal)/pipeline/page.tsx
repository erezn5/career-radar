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

function pipelineHref(
  locale: Locale,
  mode: "board" | "list",
  stage?: Stage,
  term = "",
  offset = 0,
) {
  const params = new URLSearchParams({ view: mode });
  if (stage) params.set("stage", stage);
  if (term) params.set("q", term);
  if (offset) params.set("offset", String(offset));
  return `/${locale}/pipeline?${params}`;
}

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
              <Link
                href={pipelineHref(
                  locale,
                  view,
                  stage,
                  term,
                  Math.max(0, offset - 50),
                )}
              >
                {copy.previousBatch}
              </Link>
            )}
            {offset < 1_000_000 && (saved?.has_more || apps?.has_more) && (
              <Link href={pipelineHref(locale, view, stage, term, offset + 50)}>
                {copy.nextBatch}
              </Link>
            )}
          </nav>
        )}
      </>
    );
  } catch {
    return (
      <WorkspaceFailure
        locale={locale}
        href={pipelineHref(locale, view, stage, term, offset)}
      />
    );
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
  const base = `/${locale}/pipeline`;
  return (
    <Shell locale={locale} section="pipeline">
      <div className="pipeline-page">
        <div className="pipeline-controls pipeline-toolbar">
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
          {!account.failed && (
            <>
              <nav className="segmented" aria-label={copy.view}>
                {(["board", "list"] as const).map((mode) => (
                  <Link
                    key={mode}
                    href={pipelineHref(locale, mode, stage, term, offset)}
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
                id="pipeline-filters"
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
                  {(stage || term) && (
                    <Link
                      className="pipeline-reset"
                      href={pipelineHref(locale, view)}
                    >
                      {t.clear}
                    </Link>
                  )}
                </form>
              </ExplorerFilters>
            </>
          )}
        </div>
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
