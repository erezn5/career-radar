"use client";

import Link from "next/link";
import {
  useEffect,
  useRef,
  useState,
  useTransition,
  type DragEvent,
  type FormEvent,
} from "react";
import type {
  ApplicationInput,
  SavedVacancy,
  Vacancy,
} from "../../lib/contracts";
import { strings } from "../../lib/i18n";
import {
  applicationStage,
  pipelineCopy,
  stages,
  type Stage,
} from "../../lib/pipeline";
import { displayDate, jobsLink, type Locale } from "../../lib/search";
import {
  changeWorkspace,
  moveApplication,
  type WorkspaceActionState,
} from "../../lib/workspace-actions";

type Card = SavedVacancy | (Vacancy & ApplicationInput);
type Move = { card: Card };
const dragType = "application/x-careerradar-posting";

function cardStage(card: Card): Stage {
  return "status" in card ? applicationStage(card.status) : "saved";
}

function moves(card: Card): Stage[] {
  if (!("status" in card))
    return card.availability === "unavailable" ? [] : ["applied"];
  return stages.filter(
    (stage) =>
      stage !== "saved" && (stage !== cardStage(card) || stage === "closed"),
  );
}

function MoveDialog({
  locale,
  move,
  pending,
  onCancel,
  onSave,
}: {
  locale: Locale;
  move: Move;
  pending: boolean;
  onCancel: () => void;
  onSave: (data: FormData) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const copy = pipelineCopy(locale);
  const t = strings(locale);
  const isSaved = !("status" in move.card);
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSave(new FormData(event.currentTarget));
  }

  return (
    <dialog
      ref={dialog}
      className="pipeline-dialog"
      aria-labelledby="pipeline-dialog-heading"
      onCancel={(event) => {
        event.preventDefault();
        if (!pending) onCancel();
      }}
    >
      <form onSubmit={submit}>
        <h2 id="pipeline-dialog-heading">
          {isSaved ? copy.confirmation : copy.close}
        </h2>
        <strong>
          <bdi>{move.card.title ?? t.vacancyUnavailable}</bdi>
        </strong>
        {isSaved ? (
          <>
            <p>{copy.confirmCopy}</p>
            <label className="field">
              {t.applicationDate}
              <input
                name="applied_on"
                type="date"
                required
                defaultValue={new Date().toISOString().slice(0, 10)}
              />
            </label>
          </>
        ) : (
          <label className="field">
            {copy.closeReason}
            <select name="status" required defaultValue="">
              <option value="" disabled>
                {copy.choose}
              </option>
              <option value="rejected">{t.applicationLabels.rejected}</option>
              <option value="withdrawn">{t.applicationLabels.withdrawn}</option>
            </select>
          </label>
        )}
        <div className="job-actions">
          <button className="button primary" type="submit" disabled={pending}>
            {pending ? copy.saving : isSaved ? copy.confirm : copy.close}
          </button>
          <button
            className="button secondary"
            type="button"
            onClick={onCancel}
            disabled={pending}
          >
            {copy.cancel}
          </button>
        </div>
      </form>
    </dialog>
  );
}

function PipelineCard({
  card,
  locale,
  score,
  view,
  pending,
  onMove,
  onDrag,
  onDragEnd,
}: {
  card: Card;
  locale: Locale;
  score?: number;
  view: "board" | "list";
  pending: boolean;
  onMove: (card: Card, stage: Stage) => void;
  onDrag: (event: DragEvent, card: Card) => void;
  onDragEnd: () => void;
}) {
  const copy = pipelineCopy(locale);
  const t = strings(locale);
  const tracked = "status" in card;
  const date = tracked ? card.applied_on : card.saved_at;
  const title = card.title ?? t.vacancyUnavailable;
  const destinations = moves(card);

  return (
    <article className="pipeline-card card" data-posting={card.posting_id}>
      <header className="pipeline-card-title">
        <h3>
          {card.availability === "available" ? (
            <Link href={jobsLink(locale, {}, card.posting_id) + "#details"}>
              <bdi>{title}</bdi>
            </Link>
          ) : (
            <bdi>{title}</bdi>
          )}
        </h3>
        {view === "board" && destinations.length > 0 && (
          <span
            className="pipeline-grip"
            aria-hidden="true"
            draggable={!pending}
            title={copy.drag}
            onDragStart={(event) => onDrag(event, card)}
            onDragEnd={onDragEnd}
          >
            ⠿
          </span>
        )}
      </header>
      {card.company && (
        <p className="pipeline-company">
          <bdi>{card.company}</bdi>
        </p>
      )}
      {card.locations.length > 0 && (
        <p className="muted">
          <bdi>{card.locations.join(" · ")}</bdi>
        </p>
      )}
      <div className="pipeline-meta">
        <time className="muted" dateTime={date}>
          {tracked ? t.applicationDate : copy.savedDate}{" "}
          <bdi>{displayDate(locale, date)}</bdi>
        </time>
        {(view === "list" || cardStage(card) === "closed") && (
          <span className="tag" data-stage={cardStage(card)}>
            {tracked ? t.applicationLabels[card.status] : copy.stages.saved}
          </span>
        )}
        {card.availability !== "available" && (
          <span className="tag" data-stage="closed">
            {card.availability === "closed"
              ? t.vacancyClosed
              : t.vacancyUnavailable}
          </span>
        )}
        {score !== undefined && (
          <span className="tag recommendation-score">
            {copy.score} <bdi>{score}/100</bdi>
          </span>
        )}
      </div>
      {tracked && card.notes && (
        <details className="pipeline-note">
          <summary>{t.applicationNotes}</summary>
          <p className="application-note" dir="auto">
            {card.notes}
          </p>
        </details>
      )}
      <div className="pipeline-card-actions">
        {destinations.length > 0 && (
          <details>
            <summary>{copy.move}</summary>
            <form
              onSubmit={(event) => {
                event.preventDefault();
                const stage = new FormData(event.currentTarget).get("stage");
                const destination = destinations.find(
                  (choice) => choice === stage,
                );
                if (destination) onMove(card, destination);
              }}
            >
              <label className="field">
                {copy.destination}
                <select
                  name="stage"
                  required
                  defaultValue={destinations[0]}
                  disabled={pending}
                >
                  {destinations.map((stage) => (
                    <option key={stage} value={stage}>
                      {copy.stages[stage]}
                    </option>
                  ))}
                </select>
              </label>
              <button
                className="button secondary"
                type="submit"
                disabled={pending}
              >
                {copy.change}
              </button>
            </form>
          </details>
        )}
        {tracked && (
          <Link href={`/${locale}/applications?edit=${card.posting_id}`}>
            {copy.edit}
          </Link>
        )}
      </div>
    </article>
  );
}

export function CareerPipeline({
  cards,
  locale,
  scores,
  view,
  filter,
}: {
  cards: Card[];
  locale: Locale;
  scores: Record<string, number>;
  view: "board" | "list";
  filter?: Stage;
}) {
  const copy = pipelineCopy(locale);
  const [pending, start] = useTransition();
  const [confirmation, setConfirmation] = useState<Move>();
  const [result, setResult] = useState<WorkspaceActionState>("idle");
  const [dragged, setDragged] = useState<Card>();
  const [over, setOver] = useState<Stage>();
  const status = useRef<HTMLParagraphElement>(null);
  const t = strings(locale);
  const shownStages = filter ? [filter] : stages;
  const messages = {
    idle: "",
    success: copy.moved,
    duplicate: copy.changed,
    expired: copy.expired,
    failed: copy.failed,
    invalid: copy.failed,
  };

  useEffect(() => {
    if (result !== "idle") status.current?.focus();
  }, [result]);

  function finish(action: () => Promise<WorkspaceActionState>) {
    start(async () => {
      let outcome: WorkspaceActionState;
      try {
        outcome = await action();
      } catch {
        outcome = "failed";
      }
      setResult(outcome);
      setConfirmation(undefined);
    });
  }

  function move(card: Card, destination: Stage) {
    if (pending || !moves(card).includes(destination)) return;
    setResult("idle");
    if (!("status" in card) || destination === "closed") {
      setConfirmation({ card });
    } else if (destination !== "saved") {
      const previous = card.status;
      finish(() => moveApplication(card.posting_id, previous, destination));
    }
  }

  function confirm(data: FormData) {
    if (!confirmation || pending) return;
    const { card } = confirmation;
    if ("status" in card) {
      finish(() =>
        moveApplication(card.posting_id, card.status, data.get("status")),
      );
    } else {
      data.set("status", "applied");
      data.set("notes", "");
      finish(() => changeWorkspace("apply", card.posting_id, "idle", data));
    }
  }

  function startDrag(event: DragEvent, card: Card) {
    event.dataTransfer.setData(dragType, card.posting_id);
    event.dataTransfer.effectAllowed = "move";
    setDragged(card);
  }

  function stopDrag() {
    setDragged(undefined);
    setOver(undefined);
  }

  function renderCard(card: Card) {
    return (
      <PipelineCard
        key={card.posting_id}
        card={card}
        locale={locale}
        score={card.canonical_id ? scores[card.canonical_id] : undefined}
        view={view}
        pending={pending}
        onMove={move}
        onDrag={startDrag}
        onDragEnd={stopDrag}
      />
    );
  }

  return (
    <>
      <div className="pipeline-feedback">
        <p
          ref={status}
          tabIndex={-1}
          role="status"
          aria-live="polite"
          data-result={result}
        >
          {pending ? copy.saving : messages[result]}
        </p>
        {result === "expired" && (
          <Link href={`/${locale}/sign-in?destination=pipeline`}>
            {t.signIn}
          </Link>
        )}
        {(result === "failed" ||
          result === "duplicate" ||
          result === "invalid") && (
          <button
            className="button secondary"
            type="button"
            onClick={() => window.location.reload()}
          >
            {t.retry}
          </button>
        )}
      </div>
      {view === "list" ? (
        cards.length > 0 ? (
          <div className="pipeline-list">{cards.map(renderCard)}</div>
        ) : (
          <section className="card state">
            <p>{filter ? copy.empty[filter] : copy.noResults}</p>
            <Link href={jobsLink(locale)}>{t.explore}</Link>
          </section>
        )
      ) : (
        <div className="pipeline-board" data-filtered={Boolean(filter)}>
          {shownStages.map((stage) => {
            const candidates = cards.filter(
              (card) => cardStage(card) === stage,
            );
            return (
              <section
                className="pipeline-column"
                key={stage}
                data-stage={stage}
                data-over={over === stage}
                aria-labelledby={`pipeline-${stage}`}
                onDragOver={(event) => {
                  if (dragged && moves(dragged).includes(stage) && !pending) {
                    event.preventDefault();
                    event.dataTransfer.dropEffect = "move";
                    setOver(stage);
                  }
                }}
                onDragLeave={(event) => {
                  if (!(
                    event.relatedTarget instanceof Node &&
                    event.currentTarget.contains(event.relatedTarget)
                  ))
                    setOver(undefined);
                }}
                onDrop={(event) => {
                  event.preventDefault();
                  const id = event.dataTransfer.getData(dragType);
                  if (dragged && dragged.posting_id === id)
                    move(dragged, stage);
                  stopDrag();
                }}
              >
                <header>
                  <h2 id={`pipeline-${stage}`}>{copy.stages[stage]}</h2>
                  <span aria-label={String(candidates.length)}>
                    {candidates.length}
                  </span>
                </header>
                {candidates.length > 0 ? (
                  candidates.map(renderCard)
                ) : (
                  <div className="pipeline-column-empty">
                    <p>{copy.empty[stage]}</p>
                    {stage === "saved" && (
                      <Link href={jobsLink(locale)}>{t.explore}</Link>
                    )}
                  </div>
                )}
              </section>
            );
          })}
        </div>
      )}
      {confirmation && (
        <MoveDialog
          locale={locale}
          move={confirmation}
          pending={pending}
          onCancel={() => setConfirmation(undefined)}
          onSave={confirm}
        />
      )}
    </>
  );
}
