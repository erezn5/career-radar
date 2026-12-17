"use client";

import {
  DndContext,
  DragOverlay,
  defaultDropAnimationSideEffects,
  MouseSensor,
  TouchSensor,
  pointerWithin,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
} from "@dnd-kit/core";
import {
  ArrowDownToLine,
  Bookmark,
  CalendarDays,
  CircleCheck,
  CircleX,
  Ellipsis,
  Flag,
  MapPin,
  MessageSquare,
  Move as MoveIcon,
  Plus,
  Send,
  Sparkles,
  UsersRound,
} from "lucide-react";
import Link from "next/link";
import { CompanyMark } from "./company-mark";
import {
  useEffect,
  useRef,
  useOptimistic,
  useState,
  useTransition,
  type ReactNode,
  type FormEvent,
  type RefObject,
} from "react";
import type {
  ApplicationInput,
  ApplicationStatus,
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
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    if (
      submitter instanceof HTMLButtonElement &&
      submitter.formMethod === "dialog"
    ) {
      if (!pending) {
        dialog.current?.close();
        onCancel();
      }
      return;
    }
    onSave(new FormData(event.currentTarget));
  }

  return (
    <dialog
      ref={dialog}
      className="pipeline-dialog"
      aria-labelledby="pipeline-dialog-heading"
      onClose={onCancel}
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
            type="submit"
            formMethod="dialog"
            formNoValidate
            disabled={pending}
          >
            {copy.cancel}
          </button>
        </div>
      </form>
    </dialog>
  );
}

const laneIcons = {
  saved: Bookmark,
  applied: Send,
  interview: UsersRound,
  offer: Flag,
  closed: CircleX,
};

function useBoardEdgeScroll(
  board: RefObject<HTMLDivElement | null>,
  dragging: boolean,
) {
  useEffect(() => {
    if (!dragging || !board.current) return;
    const scroller = board.current;
    let point: { x: number; y: number } | undefined;
    let frame: number;

    function track(event: MouseEvent | TouchEvent) {
      const pointer = "touches" in event ? event.touches[0] : event;
      if (pointer) point = { x: pointer.clientX, y: pointer.clientY };
    }

    function tick() {
      if (point && scroller.scrollWidth > scroller.clientWidth) {
        const { left, right, top, bottom } = scroller.getBoundingClientRect();
        const edge = Math.min(52, scroller.clientWidth * 0.14);
        if (
          point.y >= top &&
          point.y < bottom &&
          point.x >= left &&
          point.x <= right
        ) {
          const start = Math.max(0, 1 - (point.x - left) / edge);
          const end = Math.max(0, 1 - (right - point.x) / edge);
          if (start || end)
            scroller.scrollBy({
              left: (end - start) * 11,
              behavior: "instant",
            });
        }
      }
      frame = requestAnimationFrame(tick);
    }

    window.addEventListener("mousemove", track);
    window.addEventListener("touchmove", track, { passive: true });
    frame = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("mousemove", track);
      window.removeEventListener("touchmove", track);
    };
  }, [board, dragging]);
}

function CardTitle({
  card,
  locale,
  preview = false,
}: {
  card: Card;
  locale: Locale;
  preview?: boolean;
}) {
  const t = strings(locale);
  const title = card.title ?? t.vacancyUnavailable;
  return (
    <div className="pipeline-identity">
      <CompanyMark company={card.company} />
      <div>
        <h3>
          {card.availability === "available" && !preview ? (
            <Link
              href={jobsLink(locale, {}, card.posting_id) + "#details"}
              draggable={false}
            >
              <bdi>{title}</bdi>
            </Link>
          ) : (
            <bdi>{title}</bdi>
          )}
        </h3>
        {card.company && (
          <p>
            <bdi>{card.company}</bdi>
          </p>
        )}
      </div>
    </div>
  );
}

function CardActions({
  card,
  locale,
  pending,
  onMove,
}: {
  card: Card;
  locale: Locale;
  pending: boolean;
  onMove: (card: Card, stage: Stage) => void;
}) {
  const copy = pipelineCopy(locale);
  const t = strings(locale);
  const destinations = moves(card);
  if (!destinations.length && !("status" in card)) return null;
  return (
    <details
      className="pipeline-card-menu"
      data-card-menu
      onKeyDown={(event) => {
        if (event.key === "Escape" && event.currentTarget.open) {
          event.stopPropagation();
          event.currentTarget.open = false;
          event.currentTarget.querySelector("summary")?.focus();
        }
      }}
    >
      <summary aria-label={copy.move} title={copy.move}>
        <Ellipsis size={20} aria-hidden="true" />
      </summary>
      <div className="pipeline-menu-panel">
        {destinations.length > 0 && (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              const selection = new FormData(event.currentTarget).get("stage");
              const stage = destinations.find((value) => value === selection);
              if (stage) onMove(card, stage);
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
                  <option value={stage} key={stage}>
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
        )}
        {"status" in card && (
          <Link href={`/${locale}/applications?edit=${card.posting_id}`}>
            {copy.edit}
          </Link>
        )}
        {"status" in card && card.notes && (
          <details className="pipeline-note">
            <summary>{t.applicationNotes}</summary>
            <p className="application-note" dir="auto">
              {card.notes}
            </p>
          </details>
        )}
      </div>
    </details>
  );
}

function PipelineCard({
  card,
  locale,
  score,
  view,
  pending,
  arriving,
  onMove,
}: {
  card: Card;
  locale: Locale;
  score?: number;
  view: "board" | "list";
  pending: boolean;
  arriving: boolean;
  onMove: (card: Card, stage: Stage) => void;
}) {
  const copy = pipelineCopy(locale);
  const t = strings(locale);
  const tracked = "status" in card;
  const stage = cardStage(card);
  const date = tracked ? card.applied_on : card.saved_at;
  const draggable = view === "board" && moves(card).length > 0;
  const drag = useDraggable({
    id: card.posting_id,
    disabled: !draggable || pending,
  });
  const row = view === "list";
  const startFromChrome = (target: EventTarget) =>
    target instanceof Element &&
    !target.closest(
      "a, button, input, label, select, textarea, summary, [data-card-menu]",
    );

  return (
    <article
      ref={drag.setNodeRef}
      className="pipeline-card card"
      data-posting={card.posting_id}
      data-draggable={draggable}
      data-dragging={drag.isDragging}
      data-arriving={arriving}
      onMouseDown={(event) => {
        if (startFromChrome(event.target)) drag.listeners?.onMouseDown?.(event);
      }}
      onTouchStart={(event) => {
        if (startFromChrome(event.target))
          drag.listeners?.onTouchStart?.(event);
      }}
    >
      <CardTitle card={card} locale={locale} />
      {(row ||
        card.locations.length > 0 ||
        card.availability !== "available") && (
        <div className="pipeline-location">
          {card.locations.length > 0 && <MapPin size={14} aria-hidden="true" />}
          <bdi>{card.locations.join(" · ")}</bdi>
          {card.availability !== "available" && (
            <span className="stage-chip" data-stage="closed">
              {card.availability === "closed"
                ? t.vacancyClosed
                : t.vacancyUnavailable}
            </span>
          )}
        </div>
      )}
      {(row || stage === "closed") && (
        <span className="stage-chip card-stage" data-stage={stage}>
          {tracked ? t.applicationLabels[card.status] : copy.stages.saved}
        </span>
      )}
      <div className="pipeline-card-date">
        <CalendarDays size={14} aria-hidden="true" />
        <time
          dateTime={date}
          aria-label={`${tracked ? t.applicationDate : copy.savedDate}: ${displayDate(locale, date)}`}
        >
          <bdi>{displayDate(locale, date)}</bdi>
        </time>
        {tracked && card.notes && (
          <span className="pipeline-note-icon" title={t.applicationNotes}>
            <MessageSquare size={14} aria-hidden="true" />
            <span className="sr-only">{t.applicationNotes}</span>
          </span>
        )}
      </div>
      {(score !== undefined || row) && (
        <span className="pipeline-score product-badge">
          {score === undefined ? (
            "—"
          ) : (
            <>
              <Sparkles size={13} aria-hidden="true" />
              <bdi>{score}/100</bdi>
              <span className="sr-only">{copy.score}</span>
            </>
          )}
        </span>
      )}
      <CardActions
        card={card}
        locale={locale}
        pending={pending}
        onMove={onMove}
      />
    </article>
  );
}

function Lane({
  stage,
  count,
  locale,
  eligible,
  active,
  children,
}: {
  stage: Stage;
  count: number;
  locale: Locale;
  eligible: boolean;
  active: boolean;
  children: ReactNode;
}) {
  const copy = pipelineCopy(locale);
  const name = copy.stages[stage];
  const Icon = laneIcons[stage];
  const drop = useDroppable({ id: stage });
  return (
    <section
      ref={drop.setNodeRef}
      className="pipeline-column"
      data-stage={stage}
      data-target={active && eligible}
      data-over={drop.isOver && active && eligible}
      data-rejected={drop.isOver && active && !eligible}
      aria-labelledby={`pipeline-${stage}`}
    >
      <header>
        <div className="lane-label">
          <Icon size={17} aria-hidden="true" />
          <h2 id={`pipeline-${stage}`}>{name}</h2>
        </div>
        <span>{count}</span>
        <p>{copy.laneDescription[stage]}</p>
      </header>
      {active && eligible && drop.isOver && (
        <div className="lane-drop-indicator" aria-hidden="true">
          <ArrowDownToLine size={22} />
          <strong>{copy.dropHere}</strong>
          <span>{name}</span>
        </div>
      )}
      <div className="lane-content">{children}</div>
    </section>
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
  const t = strings(locale);
  const [pending, start] = useTransition();
  const [confirmation, setConfirmation] = useState<Move | null>(null);
  const [result, setResult] = useState<WorkspaceActionState | "blocked">(
    "idle",
  );
  const [draggedId, setDraggedId] = useState<string>();
  const [arriving, setArriving] = useState<{ id: string; stage: Stage }>();
  const [visibleStage, setVisibleStage] = useState<Stage>(filter ?? "saved");
  const [reducedMotion, setReducedMotion] = useState(false);
  const board = useRef<HTMLDivElement>(null);
  useBoardEdgeScroll(board, Boolean(draggedId));
  const [visible, changeStatus] = useOptimistic(
    cards,
    (base, update: { id: string; status: ApplicationStatus }) =>
      base.map((card) =>
        card.posting_id === update.id && "status" in card
          ? { ...card, status: update.status }
          : card,
      ),
  );
  const status = useRef<HTMLParagraphElement>(null);
  const request = useRef(false);
  const focusNotice = useRef(false);
  const sensors = useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 7 } }),
    useSensor(TouchSensor, {
      activationConstraint: { delay: 220, tolerance: 8 },
    }),
  );
  const dragged = visible.find((card) => card.posting_id === draggedId);
  const eligible = dragged ? moves(dragged) : [];
  const messages = {
    idle: "",
    success: copy.moved,
    duplicate: copy.changed,
    expired: copy.expired,
    failed: copy.failed,
    invalid: copy.failed,
    blocked: copy.invalidDrop,
  };
  const shownStages = filter ? [filter] : stages;

  useEffect(() => {
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    function update() {
      setReducedMotion(motion.matches);
    }
    update();
    motion.addEventListener("change", update);
    return () => motion.removeEventListener("change", update);
  }, []);

  function laneOffset(scroller: HTMLElement, lane: HTMLElement) {
    const bounds = scroller.getBoundingClientRect();
    const column = lane.getBoundingClientRect();
    if (window.matchMedia("(max-width: 680px)").matches)
      return column.left + column.width / 2 - (bounds.left + bounds.width / 2);
    return locale === "he"
      ? column.right - bounds.right
      : column.left - bounds.left;
  }

  function jumpTo(stage: Stage) {
    const scroller = board.current;
    const lane = scroller?.querySelector<HTMLElement>(
      `[data-stage="${stage}"]`,
    );
    if (!scroller || !lane) return;
    scroller.scrollBy({
      left: laneOffset(scroller, lane),
      behavior: reducedMotion ? "instant" : "smooth",
    });
  }

  function updateVisibleStage() {
    const scroller = board.current;
    if (!scroller) return;
    const lanes = Array.from(
      scroller.querySelectorAll<HTMLElement>(".pipeline-column"),
    );
    const closest = lanes.reduce<HTMLElement | undefined>(
      (near, lane) =>
        !near ||
        Math.abs(laneOffset(scroller, lane)) <
          Math.abs(laneOffset(scroller, near))
          ? lane
          : near,
      undefined,
    );
    const stage = stages.find((item) => item === closest?.dataset.stage);
    if (stage) setVisibleStage(stage);
  }

  useEffect(() => {
    if (result !== "idle" && focusNotice.current) status.current?.focus();
  }, [result]);

  function finish(
    action: () => Promise<WorkspaceActionState>,
    optimistic?: { id: string; status: ApplicationStatus },
    focus = true,
  ) {
    if (request.current) return;
    request.current = true;
    focusNotice.current = focus;
    start(async () => {
      if (optimistic) changeStatus(optimistic);
      try {
        setResult(await action());
      } catch {
        setResult("failed");
      } finally {
        request.current = false;
        setConfirmation(null);
      }
    });
  }

  function move(card: Card, destination: Stage, focus = true) {
    if (pending || request.current || !moves(card).includes(destination))
      return;
    setResult("idle");
    if (!("status" in card) || destination === "closed") {
      setConfirmation({ card });
    } else if (destination !== "saved") {
      const previous = card.status;
      setArriving({ id: card.posting_id, stage: destination });
      finish(
        () => moveApplication(card.posting_id, previous, destination),
        { id: card.posting_id, status: destination },
        focus,
      );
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

  function renderCard(card: Card) {
    return (
      <PipelineCard
        key={card.posting_id}
        card={card}
        locale={locale}
        view={view}
        score={card.canonical_id ? scores[card.canonical_id] : undefined}
        pending={pending}
        arriving={
          arriving?.id === card.posting_id && arriving.stage === cardStage(card)
        }
        onMove={move}
      />
    );
  }
  const retry =
    result === "failed" || result === "duplicate" || result === "invalid";

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={pointerWithin}
      autoScroll={{ canScroll: (element) => element !== board.current }}
      accessibility={{
        announcements: {
          onDragStart: ({ active }) =>
            visible.find((card) => card.posting_id === active.id)?.title ??
            copy.drag,
          onDragOver: () => undefined,
          onDragEnd: () => undefined,
          onDragCancel: () => copy.dragCancelled,
        },
      }}
      onDragStart={({ active }) => {
        setResult("idle");
        setDraggedId(String(active.id));
      }}
      onDragCancel={() => setDraggedId(undefined)}
      onDragEnd={({ active, over }) => {
        setDraggedId(undefined);
        const card = visible.find((item) => item.posting_id === active.id);
        const destination = over && stages.find((stage) => stage === over.id);
        if (card && destination && cardStage(card) !== destination) {
          if (moves(card).includes(destination)) {
            move(card, destination, false);
          } else {
            focusNotice.current = false;
            setResult("blocked");
          }
        }
      }}
    >
      {view === "list" ? (
        visible.length > 0 ? (
          <div className="pipeline-list">
            <div className="pipeline-list-header" aria-hidden="true">
              <span>{t.jobs}</span>
              <span>{t.location}</span>
              <span>{copy.stageFilter}</span>
              <span>{locale === "he" ? "תאריך" : "Date"}</span>
              <span>{copy.score}</span>
            </div>
            {visible.map(renderCard)}
          </div>
        ) : (
          <section className="card state">
            <p>{filter ? copy.empty[filter] : copy.noResults}</p>
            <Link href={jobsLink(locale)}>{t.explore}</Link>
          </section>
        )
      ) : (
        <>
          {!filter && (
            <nav
              className="pipeline-stage-nav"
              aria-label={copy.stageNavigation}
            >
              {stages.map((stage) => {
                const Icon = laneIcons[stage];
                return (
                  <button
                    key={stage}
                    type="button"
                    aria-current={visibleStage === stage ? "true" : undefined}
                    data-stage={stage}
                    onClick={() => jumpTo(stage)}
                  >
                    <Icon size={16} aria-hidden="true" />
                    {copy.stages[stage]}
                  </button>
                );
              })}
            </nav>
          )}
          <p className="pipeline-hint" id="pipeline-drag-hint">
            <MoveIcon size={15} aria-hidden="true" />
            {copy.drag}
          </p>
          <div
            ref={board}
            className="pipeline-board"
            data-filtered={Boolean(filter)}
            data-active={Boolean(dragged)}
            tabIndex={0}
            role="region"
            aria-label={`${copy.title} · ${copy.board}`}
            aria-describedby="pipeline-drag-hint"
            onScroll={updateVisibleStage}
          >
            {shownStages.map((stage) => {
              const items = visible.filter((card) => cardStage(card) === stage);
              const Icon = laneIcons[stage];
              return (
                <Lane
                  key={stage}
                  stage={stage}
                  count={items.length}
                  locale={locale}
                  eligible={eligible.includes(stage)}
                  active={Boolean(dragged)}
                >
                  {items.length > 0 ? (
                    items.map(renderCard)
                  ) : (
                    <div className="pipeline-column-empty">
                      <Icon size={20} aria-hidden="true" />
                      <p>{copy.empty[stage]}</p>
                      {stage === "saved" && (
                        <Link href={jobsLink(locale)}>
                          <Plus size={15} aria-hidden="true" />
                          {t.explore}
                        </Link>
                      )}
                    </div>
                  )}
                </Lane>
              );
            })}
          </div>
        </>
      )}
      <DragOverlay
        zIndex={30}
        dropAnimation={
          reducedMotion
            ? null
            : {
                duration: 185,
                easing: "cubic-bezier(0.2, 0.7, 0.2, 1)",
                sideEffects: defaultDropAnimationSideEffects({
                  styles: { active: { opacity: "0.45" } },
                }),
              }
        }
      >
        {dragged && (
          <div className="pipeline-drag-preview" aria-hidden="true">
            <CardTitle card={dragged} locale={locale} preview />
            {dragged.locations[0] && <bdi>{dragged.locations[0]}</bdi>}
            <bdi>
              {displayDate(
                locale,
                "status" in dragged ? dragged.applied_on : dragged.saved_at,
              )}
            </bdi>
          </div>
        )}
      </DragOverlay>
      <div
        className="pipeline-feedback"
        data-visible={pending || result !== "idle"}
      >
        <p
          ref={status}
          tabIndex={-1}
          role="status"
          aria-live="polite"
          data-result={result}
        >
          {result === "success" && <CircleCheck size={17} aria-hidden="true" />}
          {pending ? copy.saving : messages[result]}
        </p>
        {result === "expired" && (
          <Link href={`/${locale}/sign-in?destination=pipeline`}>
            {t.signIn}
          </Link>
        )}
        {retry && (
          <button
            className="button secondary"
            type="button"
            onClick={() => window.location.reload()}
          >
            {t.retry}
          </button>
        )}
        {result !== "idle" && (
          <button
            className="pipeline-dismiss product-icon"
            aria-label={copy.dismiss}
            title={copy.dismiss}
            type="button"
            onClick={() => setResult("idle")}
          >
            <CircleX size={17} aria-hidden="true" />
          </button>
        )}
      </div>
      {confirmation && (
        <MoveDialog
          locale={locale}
          move={confirmation}
          pending={pending}
          onCancel={() => setConfirmation(null)}
          onSave={confirm}
        />
      )}
    </DndContext>
  );
}
