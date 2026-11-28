"use client";

import {
  AlertCircle,
  Check,
  CheckCircle2,
  Circle,
  ClipboardList,
  ExternalLink,
  LoaderCircle,
  RotateCcw,
  X,
} from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { api, type TeamContext, type Todo } from "@/lib/api";

type Filter = "all" | "open" | "done";

interface Props {
  teamId: string;
  userId: string;
  context: TeamContext;
  selectedTodoId: string | null;
  onSelectTodo: (id: string | null) => void;
  onOpenIssue: (issueId: string) => void;
}

function message(error: unknown): string {
  return error instanceof Error ? error.message : "Unable to update To-Do.";
}

function dateLabel(value: string): string {
  const date = new Date(`${value}T12:00:00Z`);

  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
        timeZone: "UTC",
      });
}

function completionSummary(input: Record<string, unknown> | null) {
  if (!input) {
    return {
      rate: null as number | null,
      due: null as number | null,
      done: null as number | null,
      meetsTarget: null as boolean | null,
    };
  }

  return {
    rate: typeof input.rate_percent === "number" ? input.rate_percent : null,
    due: typeof input.due === "number" ? input.due : null,
    done: typeof input.done === "number" ? input.done : null,
    meetsTarget:
      typeof input.meets_target === "boolean" ? input.meets_target : null,
  };
}

export default function Todos({
  teamId,
  userId,
  context,
  selectedTodoId,
  onSelectTodo,
  onOpenIssue,
}: Props) {
  const queryClient = useQueryClient();

  const [filter, setFilter] = useState<Filter>("all");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const rowRefs = useRef(new Map<string, HTMLDivElement>());

  const todosKey = ["todos", userId, teamId] as const;

  const contextKey = ["context", userId, teamId] as const;

  const todosQuery = useQuery({
    queryKey: todosKey,
    queryFn: () => api.todos(teamId),
  });

  const completionMutation = useMutation({
    mutationFn: (input: { todoId: string; done: boolean }) =>
      api.setTodoCompletion(teamId, input.todoId, input.done),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: todosKey,
        }),
        queryClient.invalidateQueries({
          queryKey: contextKey,
        }),
      ]);
    },
  });

  const todos = todosQuery.data ?? [];
  const canWrite = context.can_write;

  const openCount = todos.filter((todo) => todo.done_at === null).length;

  const doneCount = todos.length - openCount;

  // A newly created To-Do must be visible even if
  // the user was filtering to completed items.
  const selectedTodo = todos.find((todo) => todo.id === selectedTodoId);

  const visibleFilter: Filter = selectedTodo
    ? selectedTodo.done_at === null
      ? "open"
      : "done"
    : filter;

  const visibleTodos = todos.filter((todo) => {
    if (visibleFilter === "open") {
      return todo.done_at === null;
    }

    if (visibleFilter === "done") {
      return todo.done_at !== null;
    }

    return true;
  });

  // Only DOM focus/scroll occurs inside this effect.
  // No React state update is needed.
  useEffect(() => {
    if (!selectedTodoId) return;

    const element = rowRefs.current.get(selectedTodoId);

    if (!element) return;

    element.scrollIntoView({
      behavior: "smooth",
      block: "center",
    });

    element.focus({
      preventScroll: true,
    });
  }, [selectedTodoId, todosQuery.data, visibleFilter]);

  const weekly = completionSummary(context.summary.todo_completion);

  const overdueIds = new Set(context.summary.overdue_todo_ids);

  function changeFilter(next: Filter) {
    onSelectTodo(null);
    setFilter(next);
    setError("");
  }

  async function toggleCompletion(todo: Todo) {
    if (!canWrite || completionMutation.isPending) {
      return;
    }

    const nextDone = todo.done_at === null;

    setError("");
    setNotice("");

    try {
      await completionMutation.mutateAsync({
        todoId: todo.id,
        done: nextDone,
      });

      setNotice(nextDone ? "To-Do marked complete." : "To-Do reopened.");
    } catch (cause) {
      setError(message(cause));
    }
  }

  function ownerName(ownerId: string): string {
    return context.users.find((user) => user.id === ownerId)?.name ?? ownerId;
  }

  return (
    <section className="os-panel" id="todos">
      <div className="os-panel-header">
        <div>
          <div className="os-eyebrow">EXECUTE</div>
          <h2>To-Dos</h2>
          <p>Track commitments and close the loop</p>
        </div>
        <ClipboardList size={20} />
      </div>

      {/* Last closed week's completion */}
      <div className="td-summary">
        <div>
          <span className="td-summary-label">LAST CLOSED WEEK</span>
          <strong>{dateLabel(context.summary.last_closed_week_start)}</strong>
        </div>

        <div className="td-summary-rate">
          <strong>{weekly.rate === null ? "N/A" : `${weekly.rate}%`}</strong>
          <small>
            {weekly.done !== null && weekly.due !== null
              ? `${weekly.done} of ${weekly.due} completed on time`
              : "No completion rate available"}
          </small>
        </div>

        {weekly.meetsTarget !== null && (
          <span
            className={`td-target ${
              weekly.meetsTarget ? "td-target-met" : "td-target-missed"
            }`}
          >
            {weekly.meetsTarget ? "90% target met" : "Below 90% target"}
          </span>
        )}
      </div>

      {/* Feedback */}
      {error && (
        <div role="alert" className="is-notice is-error">
          <AlertCircle size={17} />
          <span>{error}</span>
          <button
            type="button"
            aria-label="Dismiss error"
            onClick={() => setError("")}
          >
            <X size={15} />
          </button>
        </div>
      )}

      {notice && (
        <div role="status" className="is-notice is-success">
          <Check size={17} />
          <span>{notice}</span>
          <button
            type="button"
            aria-label="Dismiss message"
            onClick={() => setNotice("")}
          >
            <X size={15} />
          </button>
        </div>
      )}

      {/* Filters */}
      <div className="is-tabs" role="group" aria-label="To-Do status filter">
        <button
          type="button"
          className={visibleFilter === "all" ? "active" : ""}
          aria-pressed={visibleFilter === "all"}
          onClick={() => changeFilter("all")}
        >
          All ({todos.length})
        </button>

        <button
          type="button"
          className={visibleFilter === "open" ? "active" : ""}
          aria-pressed={visibleFilter === "open"}
          onClick={() => changeFilter("open")}
        >
          Open ({openCount})
        </button>

        <button
          type="button"
          className={visibleFilter === "done" ? "active" : ""}
          aria-pressed={visibleFilter === "done"}
          onClick={() => changeFilter("done")}
        >
          Done ({doneCount})
        </button>
      </div>

      {/* Data states */}
      {todosQuery.isPending ? (
        <div className="os-loading">
          <LoaderCircle size={19} className="os-spin" />
          Loading To-Dos…
        </div>
      ) : todosQuery.isError ? (
        <div className="is-state" role="alert">
          <AlertCircle size={20} />
          <p>{message(todosQuery.error)}</p>
          <button
            type="button"
            className="is-secondary"
            onClick={() => void todosQuery.refetch()}
          >
            Retry
          </button>
        </div>
      ) : visibleTodos.length === 0 ? (
        <div className="os-empty">No To-Dos in this view.</div>
      ) : (
        <div className="td-list">
          {visibleTodos.map((todo) => {
            const done = todo.done_at !== null;
            const overdue = !done && overdueIds.has(todo.id);
            const selected = selectedTodoId === todo.id;

            return (
              <div
                key={todo.id}
                id={`todo-${todo.id}`}
                tabIndex={-1}
                ref={(element) => {
                  if (element) {
                    rowRefs.current.set(todo.id, element);
                  } else {
                    rowRefs.current.delete(todo.id);
                  }
                }}
                className={`td-row ${selected ? "td-selected" : ""}`}
              >
                <button
                  type="button"
                  className="td-check"
                  disabled={!canWrite || completionMutation.isPending}
                  aria-label={
                    done ? `Undo ${todo.title}` : `Complete ${todo.title}`
                  }
                  title={
                    canWrite
                      ? done
                        ? "Undo completion"
                        : "Mark complete"
                      : "Read-only access"
                  }
                  onClick={() => void toggleCompletion(todo)}
                >
                  {completionMutation.isPending &&
                  completionMutation.variables?.todoId === todo.id ? (
                    <LoaderCircle size={19} className="os-spin" />
                  ) : done ? (
                    <CheckCircle2 size={21} />
                  ) : (
                    <Circle size={21} />
                  )}
                </button>

                <div className="td-row-content">
                  <strong className={done ? "td-done-title" : ""}>
                    {todo.title}
                  </strong>

                  <div className="td-meta">
                    <span>{ownerName(todo.owner_id)}</span>
                    <span>Due {dateLabel(todo.due_date)}</span>
                  </div>

                  <div className="td-row-bottom">
                    {done ? (
                      <span className="td-pill td-complete">
                        <Check size={12} />
                        Completed
                      </span>
                    ) : overdue ? (
                      <span className="td-pill td-overdue">
                        <AlertCircle size={12} />
                        Overdue
                      </span>
                    ) : (
                      <span className="td-pill td-open">Open</span>
                    )}

                    {todo.source_issue_id && (
                      <button
                        type="button"
                        className="td-source-link"
                        onClick={() => onOpenIssue(todo.source_issue_id!)}
                      >
                        <ExternalLink size={12} />
                        Source Issue
                      </button>
                    )}
                  </div>
                </div>

                {done && canWrite && (
                  <RotateCcw
                    size={15}
                    className="td-undo-hint"
                    aria-hidden="true"
                  />
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
