"use client";

import {
  AlertCircle,
  Check,
  CheckCircle2,
  CircleAlert,
  LoaderCircle,
  Plus,
  X,
} from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { api, type Issue, type TeamContext } from "@/lib/api";

type IssueTab = "open" | "solved";

interface Props {
  teamId: string;
  userId: string;
  context: TeamContext;
  selectedIssueId: string | null;
  onSelectIssue: (id: string | null) => void;
  onTodoCreated: (todoId: string) => void;
}

function errorText(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong.";
}

function sourceText(issue: Issue): string | null {
  const measurableId =
    issue.source?.measurable_id ?? issue.source_measurable_id;

  const weekStart = issue.source?.week_start ?? issue.source_week_start;

  if (!measurableId || !weekStart) return null;

  return `${measurableId} · week of ${weekStart}`;
}

function formatDate(value: string): string {
  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
      });
}

export default function Issues({
  teamId,
  userId,
  context,
  selectedIssueId,
  onSelectIssue,
  onTodoCreated,
}: Props) {
  const queryClient = useQueryClient();

  const [tab, setTab] = useState<IssueTab>("open");
  const [showCreate, setShowCreate] = useState(false);
  const [title, setTitle] = useState("");
  const [priority, setPriority] = useState("");

  const [solvingIssueId, setSolvingIssueId] = useState<string | null>(null);
  const [solveNote, setSolveNote] = useState("");

  const [addingTodoIssueId, setAddingTodoIssueId] = useState<string | null>(
    null,
  );
  const [todoTitle, setTodoTitle] = useState("");
  const [todoOwnerId, setTodoOwnerId] = useState("");

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const rowRefs = useRef(new Map<string, HTMLDivElement>());

  const canWrite = context.can_write;

  const openKey = ["issues", userId, teamId] as const;

  const solvedKey = ["issues", userId, teamId, "solved"] as const;

  const todosKey = ["todos", userId, teamId] as const;

  const contextKey = ["context", userId, teamId] as const;

  const scorecardKey = ["scorecard", userId, teamId] as const;

  const openQuery = useQuery({
    queryKey: openKey,
    queryFn: () => api.issues(teamId, false),
  });

  const solvedQuery = useQuery({
    queryKey: solvedKey,
    queryFn: () => api.issues(teamId, true),
    enabled: tab === "solved",
  });

  // Reuse the same To-Dos query as the dashboard and meeting workspace.
  // The API exposes the Issue relationship as source_issue_id.
  const todosQuery = useQuery({
    queryKey: todosKey,
    queryFn: () => api.todos(teamId),
  });

  const todos = todosQuery.data ?? [];

  const openIssues = openQuery.data ?? [];
  const solvedIssues = solvedQuery.data ?? [];

  const selectedIsOpen =
    selectedIssueId !== null &&
    openIssues.some((issue) => issue.id === selectedIssueId);

  const visibleTab: IssueTab = selectedIsOpen ? "open" : tab;

  const list = visibleTab === "open" ? openIssues : solvedIssues;

  const currentQuery = visibleTab === "open" ? openQuery : solvedQuery;

  // Effect only manipulates DOM, never React state.
  useEffect(() => {
    if (!selectedIssueId) return;

    const visible = list.some((issue) => issue.id === selectedIssueId);

    if (!visible) return;

    const element = rowRefs.current.get(selectedIssueId);

    if (element) {
      element.scrollIntoView({
        behavior: "smooth",
        block: "center",
      });

      element.focus({
        preventScroll: true,
      });
    }
  }, [selectedIssueId, openQuery.data, solvedQuery.data, visibleTab, list]);

  async function invalidateIssues() {
    await Promise.all([
      queryClient.invalidateQueries({
        queryKey: openKey,
      }),
      queryClient.invalidateQueries({
        queryKey: solvedKey,
      }),
      queryClient.invalidateQueries({
        queryKey: contextKey,
      }),
      queryClient.invalidateQueries({
        queryKey: scorecardKey,
      }),
    ]);
  }

  const createMutation = useMutation({
    mutationFn: (input: { title: string; priority: number | null }) =>
      api.createIssue(teamId, input.title, input.priority),
    onSuccess: invalidateIssues,
  });

  const priorityMutation = useMutation({
    mutationFn: (input: { issueId: string; priority: number | null }) =>
      api.setIssuePriority(teamId, input.issueId, input.priority),
    onSuccess: invalidateIssues,
  });

  const solveMutation = useMutation({
    mutationFn: (input: { issueId: string; note: string }) =>
      api.solveIssue(teamId, input.issueId, input.note),
    onSuccess: invalidateIssues,
  });

  const addTodoMutation = useMutation({
    mutationFn: (input: { issueId: string; title: string; ownerId: string }) =>
      api.addIssueTodo(teamId, input.issueId, input.title, input.ownerId),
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

  const isBusy =
    createMutation.isPending ||
    priorityMutation.isPending ||
    solveMutation.isPending ||
    addTodoMutation.isPending;

  function ownerName(id: string): string {
    return context.users.find((person) => person.id === id)?.name ?? id;
  }

  function changeTab(next: IssueTab) {
    onSelectIssue(null);
    setTab(next);
    setSolvingIssueId(null);
    setAddingTodoIssueId(null);
    setError("");
  }

  function selectIssue(id: string) {
    onSelectIssue(selectedIssueId === id ? null : id);
    setSolvingIssueId(null);
    setAddingTodoIssueId(null);
    setError("");
  }

  async function createIssue(event: FormEvent) {
    event.preventDefault();

    if (!canWrite || isBusy) return;

    const clean = title.trim();

    if (!clean) {
      setError("An Issue title is required.");
      return;
    }

    setError("");
    setNotice("");

    try {
      const created = await createMutation.mutateAsync({
        title: clean,
        priority: priority ? Number(priority) : null,
      });

      setTitle("");
      setPriority("");
      setShowCreate(false);
      setTab("open");
      setNotice("Issue created.");
      onSelectIssue(created.id);
    } catch (cause) {
      setError(errorText(cause));
    }
  }

  async function changePriority(issueId: string, value: string) {
    if (!canWrite || isBusy) return;

    setError("");

    try {
      await priorityMutation.mutateAsync({
        issueId,
        priority: value ? Number(value) : null,
      });

      setNotice("Priority updated.");
      onSelectIssue(issueId);
    } catch (cause) {
      setError(errorText(cause));
    }
  }

  async function solveIssue(event: FormEvent) {
    event.preventDefault();

    if (!canWrite || !solvingIssueId || isBusy) {
      return;
    }

    const note = solveNote.trim();

    if (!note) {
      setError("Resolution note is required.");
      return;
    }

    setError("");

    try {
      await solveMutation.mutateAsync({
        issueId: solvingIssueId,
        note,
      });

      setSolvingIssueId(null);
      setSolveNote("");
      setAddingTodoIssueId(null);
      setNotice("Issue solved.");
      onSelectIssue(null);
    } catch (cause) {
      setError(errorText(cause));
    }
  }

  function openTodoForm(issueId: string) {
    if (!canWrite) return;

    setAddingTodoIssueId(addingTodoIssueId === issueId ? null : issueId);

    setSolvingIssueId(null);
    setTodoTitle("");

    const currentUserEligible = context.eligible_owners.some(
      (owner) => owner.id === userId,
    );

    setTodoOwnerId(
      currentUserEligible ? userId : (context.eligible_owners[0]?.id ?? ""),
    );

    setError("");
  }

  async function addTodo(event: FormEvent) {
    event.preventDefault();

    if (!canWrite || isBusy || !addingTodoIssueId) {
      return;
    }

    const cleanTitle = todoTitle.trim();

    if (!cleanTitle) {
      setError("To-Do title is required.");
      return;
    }

    const eligible = context.eligible_owners.some(
      (owner) => owner.id === todoOwnerId,
    );

    if (!eligible) {
      setError("Select an eligible owner.");
      return;
    }

    setError("");
    setNotice("");

    try {
      const created = await addTodoMutation.mutateAsync({
        issueId: addingTodoIssueId,
        title: cleanTitle,
        ownerId: todoOwnerId,
      });

      setAddingTodoIssueId(null);
      setTodoTitle("");
      setTodoOwnerId("");
      setNotice("Linked To-Do created.");

      // Navigate to exactly the newly created To-Do.
      onTodoCreated(created.id);
    } catch (cause) {
      setError(errorText(cause));
    }
  }

  return (
    <section className="os-panel" id="issues">
      <div className="os-panel-header">
        <div>
          <div className="os-eyebrow">IDENTIFY</div>
          <h2>Issues</h2>
          <p>Prioritize, discuss and resolve blockers</p>
        </div>

        {canWrite && (
          <button
            type="button"
            className="is-primary"
            onClick={() => setShowCreate((value) => !value)}
          >
            <Plus size={15} />
            New Issue
          </button>
        )}
      </div>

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

      {showCreate && canWrite && (
        <form className="is-form" onSubmit={(event) => void createIssue(event)}>
          <label>
            Issue title
            <input
              required
              maxLength={250}
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="Describe the Issue"
            />
          </label>

          <label>
            Priority (optional)
            <select
              value={priority}
              onChange={(event) => setPriority(event.target.value)}
            >
              <option value="">No priority</option>
              {[5, 4, 3, 2, 1].map((value) => (
                <option key={value} value={value}>
                  P{value}
                </option>
              ))}
            </select>
          </label>

          <div className="is-form-actions">
            <button
              type="button"
              className="is-secondary"
              onClick={() => setShowCreate(false)}
              disabled={isBusy}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="is-primary"
              disabled={isBusy || !title.trim()}
            >
              {createMutation.isPending ? "Creating…" : "Create Issue"}
            </button>
          </div>
        </form>
      )}

      <div className="is-tabs" role="tablist" aria-label="Issue status">
        <button
          type="button"
          role="tab"
          aria-selected={visibleTab === "open"}
          className={visibleTab === "open" ? "active" : ""}
          onClick={() => changeTab("open")}
        >
          Open ({openIssues.length})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={visibleTab === "solved"}
          className={visibleTab === "solved" ? "active" : ""}
          onClick={() => changeTab("solved")}
        >
          Solved
        </button>
      </div>

      {currentQuery.isPending ? (
        <div className="os-loading">
          <LoaderCircle size={19} className="os-spin" />
          Loading Issues…
        </div>
      ) : currentQuery.isError ? (
        <div className="is-state" role="alert">
          <CircleAlert size={20} />
          <p>{errorText(currentQuery.error)}</p>
          <button
            type="button"
            className="is-secondary"
            onClick={() => void currentQuery.refetch()}
          >
            Retry
          </button>
        </div>
      ) : list.length === 0 ? (
        <div className="os-empty">
          {visibleTab === "open" ? "No open Issues." : "No solved Issues."}
        </div>
      ) : (
        <div className="is-list">
          {list.map((issue) => {
            const selected = selectedIssueId === issue.id;

            const source = sourceText(issue);
            const linkedTodos = todos.filter(
              (todo) => todo.source_issue_id === issue.id,
            );

            return (
              <div
                key={issue.id}
                id={`issue-${issue.id}`}
                tabIndex={-1}
                ref={(element) => {
                  if (element) {
                    rowRefs.current.set(issue.id, element);
                  } else {
                    rowRefs.current.delete(issue.id);
                  }
                }}
                className={`is-row ${selected ? "is-selected" : ""}`}
              >
                <button
                  type="button"
                  className="is-row-summary"
                  aria-expanded={selected}
                  onClick={() => selectIssue(issue.id)}
                >
                  <span className="is-priority">
                    {issue.priority === null ? "—" : `P${issue.priority}`}
                  </span>

                  <span className="is-row-main">
                    <strong>{issue.title}</strong>
                    <small>
                      {ownerName(issue.owner_id)}
                      {" · "}
                      {formatDate(issue.created_at)}
                    </small>
                  </span>

                  {selected && (
                    <span className="is-selected-label">Selected</span>
                  )}
                </button>

                {selected && (
                  <div className="is-details">
                    <div className="is-detail-grid">
                      <div>
                        <small>Owner</small>
                        <strong>{ownerName(issue.owner_id)}</strong>
                      </div>
                      <div>
                        <small>Created</small>
                        <strong>{formatDate(issue.created_at)}</strong>
                      </div>
                      <div>
                        <small>Source</small>
                        <strong>{source ?? "Manual Issue"}</strong>
                      </div>
                    </div>

                    {/* An Issue can have multiple To-Dos. Always show existing
                        linked actions before offering to create another. */}
                    <div
                      className="is-linked-todos"
                      style={{ marginTop: 16, marginBottom: 16 }}
                    >
                      <div
                        style={{
                          display: "flex",
                          justifyContent: "space-between",
                          gap: 12,
                          alignItems: "center",
                        }}
                      >
                        <strong>Linked To-Dos ({linkedTodos.length})</strong>
                        {todosQuery.isFetching && (
                          <small style={{ color: "var(--muted, #64748b)" }}>
                            Updating…
                          </small>
                        )}
                      </div>

                      {todosQuery.isError ? (
                        <div
                          className="is-notice is-error"
                          role="alert"
                          style={{ marginTop: 8 }}
                        >
                          <AlertCircle size={16} />
                          <span>Unable to load linked To-Dos.</span>
                          <button
                            type="button"
                            onClick={() => void todosQuery.refetch()}
                          >
                            Retry
                          </button>
                        </div>
                      ) : todosQuery.isPending ? (
                        <p style={{ marginTop: 8, fontSize: 13 }}>
                          Loading linked To-Dos…
                        </p>
                      ) : linkedTodos.length === 0 ? (
                        <p
                          style={{
                            marginTop: 8,
                            fontSize: 13,
                            color: "#64748b",
                          }}
                        >
                          No To-Dos linked to this Issue yet.
                        </p>
                      ) : (
                        <div style={{ display: "grid", gap: 8, marginTop: 10 }}>
                          {linkedTodos.map((todo) => (
                            <button
                              key={todo.id}
                              type="button"
                              className="is-secondary"
                              onClick={() => onTodoCreated(todo.id)}
                              style={{
                                width: "100%",
                                textAlign: "left",
                                display: "flex",
                                flexDirection: "column",
                                alignItems: "flex-start",
                                gap: 3,
                                padding: 12,
                              }}
                              title="Open this To-Do"
                            >
                              <span
                                style={{
                                  display: "flex",
                                  alignItems: "center",
                                  gap: 8,
                                }}
                              >
                                {todo.done_at ? (
                                  <CheckCircle2 size={15} />
                                ) : (
                                  <CircleAlert size={15} />
                                )}
                                <strong>{todo.title}</strong>
                              </span>
                              <small>
                                {ownerName(todo.owner_id)} · Due {todo.due_date}
                                {todo.done_at
                                  ? " · Completed"
                                  : todo.overdue
                                    ? " · Overdue"
                                    : " · Open"}
                              </small>
                            </button>
                          ))}
                        </div>
                      )}
                    </div>

                    {issue.solved_at ? (
                      <div className="is-resolution">
                        <CheckCircle2 size={17} />
                        <div>
                          <strong>Solved {formatDate(issue.solved_at)}</strong>
                          <p>{issue.resolution_note ?? "No resolution note"}</p>
                        </div>
                      </div>
                    ) : canWrite ? (
                      <>
                        <div className="is-detail-actions">
                          <label>
                            Priority
                            <select
                              value={issue.priority ?? ""}
                              disabled={isBusy}
                              aria-label={`Priority for ${issue.title}`}
                              onChange={(event) =>
                                void changePriority(
                                  issue.id,
                                  event.target.value,
                                )
                              }
                            >
                              <option value="">None</option>
                              {[5, 4, 3, 2, 1].map((value) => (
                                <option key={value} value={value}>
                                  P{value}
                                </option>
                              ))}
                            </select>
                          </label>

                          <div className="td-issue-actions">
                            <button
                              type="button"
                              className="is-primary"
                              disabled={isBusy}
                              onClick={() => openTodoForm(issue.id)}
                            >
                              <Plus size={14} />
                              {linkedTodos.length > 0
                                ? "Add another To-Do"
                                : "Add To-Do"}
                            </button>

                            <button
                              type="button"
                              className="is-secondary"
                              disabled={isBusy}
                              onClick={() => {
                                setSolvingIssueId(
                                  solvingIssueId === issue.id ? null : issue.id,
                                );
                                setAddingTodoIssueId(null);
                                setSolveNote("");
                              }}
                            >
                              Solve Issue
                            </button>
                          </div>
                        </div>

                        {addingTodoIssueId === issue.id && (
                          <form
                            className="is-solve-form"
                            onSubmit={(event) => void addTodo(event)}
                          >
                            <label>
                              To-Do title
                              <input
                                required
                                maxLength={250}
                                value={todoTitle}
                                placeholder="What needs to be done?"
                                onChange={(event) =>
                                  setTodoTitle(event.target.value)
                                }
                              />
                            </label>

                            <label>
                              Eligible owner
                              <select
                                required
                                value={todoOwnerId}
                                onChange={(event) =>
                                  setTodoOwnerId(event.target.value)
                                }
                              >
                                <option value="" disabled>
                                  Select owner
                                </option>
                                {context.eligible_owners.map((owner) => (
                                  <option key={owner.id} value={owner.id}>
                                    {owner.name}
                                  </option>
                                ))}
                              </select>
                            </label>

                            <p className="td-due-note">
                              Due date will be set by the server to seven
                              company-calendar days after creation.
                            </p>

                            <div className="is-form-actions">
                              <button
                                type="button"
                                className="is-secondary"
                                disabled={isBusy}
                                onClick={() => setAddingTodoIssueId(null)}
                              >
                                Cancel
                              </button>

                              <button
                                type="submit"
                                className="is-primary"
                                disabled={
                                  isBusy || !todoTitle.trim() || !todoOwnerId
                                }
                              >
                                {addTodoMutation.isPending
                                  ? "Creating…"
                                  : "Create To-Do"}
                              </button>
                            </div>
                          </form>
                        )}

                        {solvingIssueId === issue.id && (
                          <form
                            className="is-solve-form"
                            onSubmit={(event) => void solveIssue(event)}
                          >
                            <label>
                              Resolution note (required)
                              <textarea
                                required
                                rows={3}
                                value={solveNote}
                                placeholder="Explain how the Issue was resolved"
                                onChange={(event) =>
                                  setSolveNote(event.target.value)
                                }
                              />
                            </label>

                            <div className="is-form-actions">
                              <button
                                type="button"
                                className="is-secondary"
                                disabled={isBusy}
                                onClick={() => {
                                  setSolvingIssueId(null);
                                  setSolveNote("");
                                }}
                              >
                                Cancel
                              </button>
                              <button
                                type="submit"
                                className="is-primary"
                                disabled={isBusy || !solveNote.trim()}
                              >
                                {solveMutation.isPending
                                  ? "Saving…"
                                  : "Confirm solution"}
                              </button>
                            </div>
                          </form>
                        )}
                      </>
                    ) : (
                      <p className="is-readonly">Read-only access</p>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
