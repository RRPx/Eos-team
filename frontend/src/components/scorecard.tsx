"use client";

import {
  AlertCircle,
  Check,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  ExternalLink,
  LoaderCircle,
  Pencil,
  RotateCcw,
  X,
} from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type KeyboardEvent } from "react";

import {
  api,
  type Measurable,
  type ScorecardCell,
  type TeamContext,
} from "@/lib/api";

type CellIdentity = {
  measurableId: string;
  weekStart: string;
};

type ScoreInput = CellIdentity & {
  value: string;
};

interface Props {
  teamId: string;
  userId: string;
  context: TeamContext;
  onOpenIssue: (issueId: string) => void;
}

const WEEKS_PER_PAGE = 3;

function weekLabel(value: string): string {
  return new Date(`${value}T12:00:00Z`).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}

function goalLabel(measurable: Measurable): string {
  const { goal, unit } = measurable;

  switch (goal.type) {
    case "at_least":
      return `≥ ${goal.value ?? "?"} ${unit}`;
    case "at_most":
      return `≤ ${goal.value ?? "?"} ${unit}`;
    case "exactly":
      return `= ${goal.value ?? "?"} ${unit}`;
    case "between":
      return `${goal.min ?? "?"}–${goal.max ?? "?"} ${unit}`;
    default:
      return unit;
  }
}

function validateScore(value: string): string | null {
  const trimmed = value.trim();

  if (!trimmed) {
    return "Enter a score before saving.";
  }

  if (!/^-?(?:\d+\.?\d*|\.\d+)$/.test(trimmed)) {
    return "Enter a valid decimal number.";
  }

  const unsigned = trimmed.replace(/^-/, "");
  const [integerPart, fractionPart = ""] = unsigned.split(".");

  if (integerPart.replace(/^0+/, "").length > 10 || fractionPart.length > 4) {
    return "Use at most 10 integer digits and 4 decimal places.";
  }

  return null;
}

function statusTitle(cell: ScorecardCell): string {
  return cell.status.replaceAll("_", " ");
}

export default function Scorecard({
  teamId,
  userId,
  context,
  onOpenIssue,
}: Props) {
  const queryClient = useQueryClient();

  const [page, setPage] = useState(0);

  const [editing, setEditing] = useState<CellIdentity | null>(null);

  const [draft, setDraft] = useState("");
  const [busyKey, setBusyKey] = useState<string | null>(null);

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const canWrite = context.can_write;

  const scorecardKey = ["scorecard", userId, teamId] as const;

  const scorecardQuery = useQuery({
    queryKey: scorecardKey,
    queryFn: () => api.scorecard(teamId),
  });

  const saveMutation = useMutation({
    mutationFn: (input: ScoreInput) =>
      api.saveScore(teamId, input.measurableId, input.weekStart, input.value),
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: scorecardKey,
      }),
  });

  const issueMutation = useMutation({
    mutationFn: (input: CellIdentity) =>
      api.makeIssue(teamId, input.measurableId, input.weekStart),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({
          queryKey: scorecardKey,
        }),
        queryClient.invalidateQueries({
          queryKey: ["issues", userId, teamId],
        }),
        queryClient.invalidateQueries({
          queryKey: ["context", userId, teamId],
        }),
      ]),
  });

  const scorecard = scorecardQuery.data;

  // Derive presentation order without changing API data.
  const orderedWeeks = scorecard
    ? [...scorecard.weeks].sort((a, b) => b.localeCompare(a))
    : [];

  const pageCount = Math.max(
    1,
    Math.ceil(orderedWeeks.length / WEEKS_PER_PAGE),
  );

  const currentPage = Math.min(page, pageCount - 1);

  const startIndex = currentPage * WEEKS_PER_PAGE;

  const visibleWeeks = orderedWeeks.slice(
    startIndex,
    startIndex + WEEKS_PER_PAGE,
  );

  const isLatest = currentPage === 0;
  const isOldest = currentPage === pageCount - 1;
  const navigationDisabled = busyKey !== null || editing !== null;

  function goToPage(nextPage: number) {
    if (navigationDisabled) return;

    const bounded = Math.min(pageCount - 1, Math.max(0, nextPage));

    setPage(bounded);
    setError("");
    setNotice("");
  }

  function beginEditing(measurableId: string, cell: ScorecardCell) {
    if (!canWrite || busyKey !== null) return;

    setEditing({
      measurableId,
      weekStart: cell.week_start,
    });

    setDraft(cell.value ?? "");
    setError("");
    setNotice("");
  }

  function cancelEditing() {
    if (busyKey !== null) return;

    setEditing(null);
    setDraft("");
    setError("");
  }

  async function saveScore(event: FormEvent) {
    event.preventDefault();

    if (!editing || !canWrite || busyKey) return;

    const validation = validateScore(draft);

    if (validation) {
      setError(validation);
      return;
    }

    const activeCell = editing;
    const key = `${activeCell.measurableId}:${activeCell.weekStart}`;

    setBusyKey(key);
    setError("");
    setNotice("");

    try {
      await saveMutation.mutateAsync({
        ...activeCell,
        value: draft.trim(),
      });

      setEditing(null);
      setDraft("");
      setNotice("Score saved successfully.");
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Score could not be saved.",
      );
    } finally {
      setBusyKey(null);
    }
  }

  async function makeIssue(measurableId: string, weekStart: string) {
    if (!canWrite || busyKey) return;

    const key = `${measurableId}:${weekStart}`;

    setBusyKey(key);
    setError("");
    setNotice("");

    try {
      const issue = await issueMutation.mutateAsync({
        measurableId,
        weekStart,
      });

      onOpenIssue(issue.id);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Could not create the Issue.",
      );
    } finally {
      setBusyKey(null);
    }
  }

  function handleEditorKey(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      cancelEditing();
    }
  }

  return (
    <section className="os-panel" id="scorecard">
      <div className="os-panel-header">
        <div>
          <div className="os-eyebrow">PERFORMANCE</div>

          <h2>Weekly scorecard</h2>

          <p>Recent weeks first · Click a value to edit</p>
        </div>

        <span className="os-small-chip">
          {canWrite ? "Editing enabled" : "Read-only access"}
        </span>
      </div>

      {/* Feedback messages */}

      {error && (
        <div className="sc-notice sc-notice-error" role="alert">
          <AlertCircle size={17} />
          <span>{error}</span>
          <button
            type="button"
            onClick={() => setError("")}
            aria-label="Dismiss error"
          >
            <X size={16} />
          </button>
        </div>
      )}

      {notice && (
        <div className="sc-notice sc-notice-success" role="status">
          <Check size={17} />
          <span>{notice}</span>
          <button
            type="button"
            onClick={() => setNotice("")}
            aria-label="Dismiss message"
          >
            <X size={16} />
          </button>
        </div>
      )}

      {/* Data states */}

      {scorecardQuery.isPending ? (
        <div className="os-loading">
          <LoaderCircle size={20} className="os-spin" />
          Loading Scorecard…
        </div>
      ) : scorecardQuery.isError ? (
        <div className="sc-error-panel">
          <AlertCircle size={20} />
          <p>{scorecardQuery.error.message}</p>
          <button type="button" onClick={() => void scorecardQuery.refetch()}>
            Retry
          </button>
        </div>
      ) : !scorecard || scorecard.measurables.length === 0 ? (
        <div className="os-empty">No Measurables for this team.</div>
      ) : (
        <>
          {/* Week navigation */}

          <div className="sc-toolbar sc-navigation">
            <div className="sc-navigation-meta">
              <span className="sc-navigation-title">
                {isLatest ? "Latest weeks" : "Historical weeks"}
              </span>

              <span className="sc-navigation-subtitle">
                {orderedWeeks.length > 0
                  ? `Weeks ${startIndex + 1}–${Math.min(
                      startIndex + WEEKS_PER_PAGE,
                      orderedWeeks.length,
                    )} of ${orderedWeeks.length}`
                  : "No weeks"}
              </span>
            </div>

            <div
              className="sc-navigation-actions"
              role="group"
              aria-label="Scorecard week navigation"
            >
              <button
                type="button"
                className="sc-nav-button"
                aria-label="Newer weeks"
                title="Newer weeks"
                disabled={isLatest || navigationDisabled}
                onClick={() => goToPage(currentPage - 1)}
              >
                <ChevronLeft size={17} />
              </button>

              <button
                type="button"
                className="sc-nav-latest"
                disabled={isLatest || navigationDisabled}
                onClick={() => goToPage(0)}
                title="Return to latest weeks"
              >
                <RotateCcw size={13} />
                Latest
              </button>

              <button
                type="button"
                className="sc-nav-button"
                aria-label="Older weeks"
                title="Older weeks"
                disabled={isOldest || navigationDisabled}
                onClick={() => goToPage(currentPage + 1)}
              >
                <ChevronRight size={17} />
              </button>
            </div>
          </div>

          {/* Page indicators */}

          <div
            className="sc-pagination"
            role="group"
            aria-label="Select Scorecard page"
          >
            {Array.from({ length: pageCount }, (_, index) => (
              <button
                key={index}
                type="button"
                className={`sc-page-dot ${
                  currentPage === index ? "active" : ""
                }`}
                aria-label={`Show weeks ${
                  index * WEEKS_PER_PAGE + 1
                } to ${Math.min(
                  (index + 1) * WEEKS_PER_PAGE,
                  orderedWeeks.length,
                )}`}
                aria-current={currentPage === index ? "page" : undefined}
                disabled={navigationDisabled}
                onClick={() => goToPage(index)}
              />
            ))}
          </div>

          {/* Scorecard table — no horizontal scrolling */}

          <div className="sc-table-frame">
            <table className="sc-table">
              <colgroup>
                <col className="sc-name-column" />
                {visibleWeeks.map((week) => (
                  <col key={week} />
                ))}
              </colgroup>

              <thead>
                <tr>
                  <th scope="col">Measurable</th>

                  {visibleWeeks.map((week, index) => (
                    <th
                      key={week}
                      scope="col"
                      className={
                        index === 0 && isLatest ? "sc-recent-column" : ""
                      }
                    >
                      <span className="sc-week-heading">{weekLabel(week)}</span>

                      {index === 0 && isLatest && (
                        <span className="sc-current-label">Most recent</span>
                      )}
                    </th>
                  ))}
                </tr>
              </thead>

              <tbody>
                {scorecard.measurables.map((measurable) => (
                  <tr key={measurable.id}>
                    <th scope="row" className="sc-row-heading">
                      <strong>{measurable.name}</strong>

                      <small>
                        {context.users.find(
                          (member) => member.id === measurable.owner_id,
                        )?.name ?? measurable.owner_id}
                      </small>

                      <span>{goalLabel(measurable)}</span>
                    </th>

                    {visibleWeeks.map((week) => {
                      const cell = measurable.cells.find(
                        (item) => item.week_start === week,
                      );

                      if (!cell) {
                        return (
                          <td key={week}>
                            <span className="sc-cell-spacer">—</span>
                          </td>
                        );
                      }

                      const key = `${measurable.id}:${week}`;

                      const isBusy = busyKey === key;

                      const active =
                        editing?.measurableId === measurable.id &&
                        editing.weekStart === week;

                      return (
                        <td key={week}>
                          <div className="sc-cell">
                            {active ? (
                              <form
                                className="sc-editor"
                                onSubmit={(event) => void saveScore(event)}
                              >
                                <input
                                  autoFocus
                                  aria-label={`Edit ${measurable.name} for ${week}`}
                                  inputMode="decimal"
                                  value={draft}
                                  disabled={isBusy}
                                  onChange={(event) =>
                                    setDraft(event.target.value)
                                  }
                                  onKeyDown={handleEditorKey}
                                />

                                <div className="sc-editor-actions">
                                  <button
                                    type="submit"
                                    disabled={isBusy}
                                    aria-label="Save score"
                                    title="Save"
                                  >
                                    {isBusy ? (
                                      <LoaderCircle
                                        size={14}
                                        className="os-spin"
                                      />
                                    ) : (
                                      <Check size={14} />
                                    )}
                                  </button>

                                  <button
                                    type="button"
                                    disabled={isBusy}
                                    aria-label="Cancel editing"
                                    onClick={cancelEditing}
                                    title="Cancel"
                                  >
                                    <X size={14} />
                                  </button>
                                </div>
                              </form>
                            ) : (
                              <button
                                type="button"
                                className={`sc-value sc-${cell.status}`}
                                disabled={!canWrite || busyKey !== null}
                                onClick={() =>
                                  beginEditing(measurable.id, cell)
                                }
                                title={statusTitle(cell)}
                              >
                                <span>{cell.value ?? "—"}</span>

                                {canWrite && <Pencil size={11} />}
                              </button>
                            )}

                            {cell.issue_id ? (
                              <button
                                type="button"
                                className="sc-issue-link"
                                onClick={() => onOpenIssue(cell.issue_id!)}
                              >
                                <ExternalLink size={11} />
                                View Issue
                              </button>
                            ) : cell.status === "off_track" && canWrite ? (
                              <button
                                type="button"
                                className="sc-make-issue"
                                disabled={busyKey !== null}
                                onClick={() =>
                                  void makeIssue(measurable.id, week)
                                }
                              >
                                {isBusy ? (
                                  <LoaderCircle size={12} className="os-spin" />
                                ) : (
                                  <CircleAlert size={12} />
                                )}
                                Make Issue
                              </button>
                            ) : (
                              <span className="sc-cell-spacer">
                                {cell.status === "pending" ? "Pending" : ""}
                              </span>
                            )}
                          </div>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Legend */}

          <div className="sc-footer">
            <span>
              <i className="sc-dot sc-dot-green" />
              On track
            </span>

            <span>
              <i className="sc-dot sc-dot-red" />
              Off track
            </span>

            <span>
              <i className="sc-dot sc-dot-gray" />
              Pending
            </span>
          </div>
        </>
      )}
    </section>
  );
}
