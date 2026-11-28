"use client";

import {
  Activity,
  BarChart3,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  CircleAlert,
  ClipboardList,
  CalendarClock,
  LayoutDashboard,
  Layers3,
  LoaderCircle,
  LockKeyhole,
  RefreshCw,
  ShieldCheck,
  Target,
  Users,
} from "lucide-react";
import Link from "next/link"
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";

import Scorecard from "@/components/scorecard";
import Issues from "@/components/issues";
import Todos from "@/components/todos";

import { api, ApiError, type TeamContext } from "@/lib/api";
import { DEMO_USERS, roleLabel } from "@/lib/demo-users";

function initials(name: string): string {
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 403) {
      return "You do not have permission to access this team.";
    }

    if (error.status === 401) {
      return "Session expired. Select a demo identity.";
    }

    return `API ${error.status}: ${error.message}`;
  }

  return error instanceof Error
    ? error.message
    : "An unexpected error occurred.";
}

function StatCard({
  label,
  value,
  hint,
  icon: Icon,
}: {
  label: string;
  value: number;
  hint: string;
  icon: typeof Activity;
}) {
  return (
    <div className="os-stat">
      <div className="os-stat-top">
        <span>{label}</span>
        <Icon size={18} />
      </div>
      <strong>{value}</strong>
      <small>{hint}</small>
    </div>
  );
}

function Loading({ text }: { text: string }) {
  return (
    <div className="os-loading">
      <LoaderCircle size={22} className="os-spin" />
      {text}
    </div>
  );
}

function Empty({ text }: { text: string }) {
  return <div className="os-empty">{text}</div>;
}

function ownerName(ownerId: string, users: TeamContext["users"]): string {
  return users.find((person) => person.id === ownerId)?.name ?? ownerId;
}

export default function TeamApp({ initialTeamId }: { initialTeamId?: string }) {
  const router = useRouter();
  const queryClient = useQueryClient();

  const [switching, setSwitching] = useState(false);

  const [switchError, setSwitchError] = useState("");

  const [selectedIssueId, setSelectedIssueId] = useState<string | null>(null);

  const [selectedTodoId, setSelectedTodoId] = useState<string | null>(null);

  // ==========================================================
  // Authentication
  // ==========================================================

  const sessionQuery = useQuery({
    queryKey: ["session"],
    queryFn: api.me,
    retry: false,
  });

  const user = sessionQuery.data ?? null;
  const userId = user?.id ?? "";

  const teamsQuery = useQuery({
    queryKey: ["teams", userId],
    queryFn: api.teams,
    enabled: Boolean(userId),
  });

  const teams = teamsQuery.data ?? [];

  const teamId = initialTeamId ?? teams[0]?.id ?? "";

  const activeTeam = teams.find((team) => team.id === teamId);

  const enabled = Boolean(userId && teamId);

  // ==========================================================
  // Shared server state
  // ==========================================================

  const contextQuery = useQuery({
    queryKey: ["context", userId, teamId],
    queryFn: () => api.context(teamId),
    enabled,
  });

  const scorecardQuery = useQuery({
    queryKey: ["scorecard", userId, teamId],
    queryFn: () => api.scorecard(teamId),
    enabled,
  });

  const issuesQuery = useQuery({
    queryKey: ["issues", userId, teamId],
    queryFn: () => api.issues(teamId, false),
    enabled,
  });

  const todosQuery = useQuery({
    queryKey: ["todos", userId, teamId],
    queryFn: () => api.todos(teamId),
    enabled,
  });

  const rocksQuery = useQuery({
    queryKey: ["rocks", userId, teamId],
    queryFn: () => api.rocks(teamId),
    enabled,
  });

  const context = contextQuery.data;
  const scorecard = scorecardQuery.data;
  const issues = issuesQuery.data ?? [];
  const todos = todosQuery.data ?? [];
  const rocks = rocksQuery.data?.rocks ?? [];

  const teamLoading =
    contextQuery.isPending ||
    scorecardQuery.isPending ||
    issuesQuery.isPending ||
    todosQuery.isPending ||
    rocksQuery.isPending;

  const teamError =
    contextQuery.error ??
    scorecardQuery.error ??
    issuesQuery.error ??
    todosQuery.error ??
    rocksQuery.error;

  const initializing =
    sessionQuery.isPending || (Boolean(userId) && teamsQuery.isPending);

  // ==========================================================
  // Navigation
  // ==========================================================

  function clearSelection() {
    setSelectedIssueId(null);
    setSelectedTodoId(null);
  }

  async function switchUser(nextUserId: string) {
    if (!nextUserId || switching) return;

    setSwitching(true);
    setSwitchError("");
    clearSelection();

    try {
      await api.switchUser(nextUserId);

      // No data belonging to the previous identity
      // should remain cached after switching.
      queryClient.clear();

      const updatedUser = await api.me();

      queryClient.setQueryData(["session"], updatedUser);

      router.replace("/");
    } catch (cause) {
      setSwitchError(errorMessage(cause));
    } finally {
      setSwitching(false);
    }
  }

  function navigateTeam(nextTeamId: string) {
    if (!nextTeamId || nextTeamId === teamId) {
      return;
    }

    clearSelection();

    router.push(`/teams/${encodeURIComponent(nextTeamId)}`);
  }

  async function refresh() {
    if (!enabled) return;

    await Promise.all([
      queryClient.invalidateQueries({
        queryKey: ["context", userId, teamId],
      }),
      queryClient.invalidateQueries({
        queryKey: ["scorecard", userId, teamId],
      }),
      queryClient.invalidateQueries({
        queryKey: ["issues", userId, teamId],
      }),
      queryClient.invalidateQueries({
        queryKey: ["todos", userId, teamId],
      }),
      queryClient.invalidateQueries({
        queryKey: ["rocks", userId, teamId],
      }),
    ]);
  }

  function openIssue(issueId: string) {
    setSelectedTodoId(null);
    setSelectedIssueId(issueId);

    document.getElementById("issues")?.scrollIntoView({
      behavior: "smooth",
      block: "start",
    });
  }

  function openTodo(todoId: string) {
    setSelectedIssueId(null);
    setSelectedTodoId(todoId);

    document.getElementById("todos")?.scrollIntoView({
      behavior: "smooth",
      block: "start",
    });
  }

  // ==========================================================
  // Derived summary metrics
  // ==========================================================

  const offTrackCount =
    scorecard?.measurables.filter((measurable) =>
      measurable.cells.some(
        (cell) =>
          cell.week_start === context?.summary.last_closed_week_start &&
          cell.status === "off_track",
      ),
    ).length ?? 0;

  const completedTodos = todos.filter((todo) => todo.done_at !== null).length;

  const overdueCount = context?.summary.overdue_todo_ids.length ?? 0;

  // ==========================================================
  // Render
  // ==========================================================

  return (
    <div className="os-app">
      <aside className="os-sidebar">
        <div className="os-brand">
          <span className="os-brand-icon">
            <Layers3 size={22} />
          </span>
          <div>
            <strong>TEAM OS</strong>
            <small>OPERATING SYSTEM</small>
          </div>
        </div>

        <div className="os-sidebar-label">WORKSPACE</div>

        <nav className="os-navigation">
          <a href="#overview" className="os-nav-link active">
            <LayoutDashboard size={18} />
            Overview
          </a>

          <a href="#scorecard" className="os-nav-link">
            <BarChart3 size={18} />
            Scorecard
          </a>

          <a href="#issues" className="os-nav-link">
            <CircleAlert size={18} />
            Issues
          </a>

          <a href="#todos" className="os-nav-link">
            <ClipboardList size={18} />
            To-Dos
          </a>

          <a href="#rocks" className="os-nav-link">
            <Target size={18} />
            Rocks
          </a>

          <Link
            href={`/meeting?team=${encodeURIComponent(teamId)}`}
            className="os-nav-link"
            aria-label={`Open Level 10 Meeting for ${activeTeam?.name ?? "selected team"}`}
          >
            <CalendarClock size={18} />
            Level 10 Meeting
          </Link>
        </nav>

        <div className="os-sidebar-bottom">
          <div className="os-secure">
            <ShieldCheck size={17} />
            Role-aware workspace
          </div>
          <small>Assessment development environment</small>
        </div>
      </aside>

      <div className="os-main">
        <header className="os-topbar">
          <div className="os-breadcrumb">
            <Layers3 size={17} />
            <span>Workspace</span>
            <span className="os-slash">/</span>
            <strong>{activeTeam?.name ?? "Select team"}</strong>
          </div>

          <div className="os-topbar-actions">
            <span className="os-live-indicator">
              <span />
              Demo workspace
            </span>

            {user && <span className="os-avatar">{initials(user.name)}</span>}
          </div>
        </header>

        <main className="os-content" id="overview">
          <div className="os-heading">
            <div>
              <div className="os-eyebrow">TEAM PERFORMANCE</div>

              <h1>
                {activeTeam ? `${activeTeam.name} overview` : "Your workspace"}
              </h1>

              <p>Clarity across priorities, scorecards and accountability.</p>
            </div>

            <div className="os-controls">
              {teams.length > 0 && (
                <label className="os-select-wrap">
                  <span>Team</span>
                  <select
                    aria-label="Select team"
                    value={teamId}
                    onChange={(event) => navigateTeam(event.target.value)}
                  >
                    {!activeTeam && (
                      <option value={teamId} disabled>
                        Unavailable team
                      </option>
                    )}

                    {teams.map((team) => (
                      <option key={team.id} value={team.id}>
                        {team.name}
                      </option>
                    ))}
                  </select>
                  <ChevronDown size={15} />
                </label>
              )}

              <label className="os-select-wrap">
                <span>Demo identity</span>
                <select
                  aria-label="Switch demo user"
                  value={userId}
                  disabled={switching}
                  onChange={(event) => void switchUser(event.target.value)}
                >
                  <option value="" disabled>
                    Select user
                  </option>

                  {DEMO_USERS.map((demo) => (
                    <option key={demo.id} value={demo.id}>
                      {demo.name} ({roleLabel(demo.role)})
                    </option>
                  ))}
                </select>
                <ChevronDown size={15} />
              </label>

              <button
                type="button"
                className="os-refresh"
                title="Refresh dashboard"
                aria-label="Refresh dashboard"
                disabled={!enabled}
                onClick={() => void refresh()}
              >
                <RefreshCw size={18} />
              </button>
            </div>
          </div>

          {user && (
            <div className="os-welcome">
              <div>
                <span className="os-welcome-icon">
                  <CalendarDays size={20} />
                </span>

                <div>
                  <strong>Welcome back, {user.name.split(" ")[0]}</strong>

                  <p>
                    {roleLabel(user.role)}
                    {" · "}
                    {context?.can_write
                      ? "Editing enabled"
                      : "Read-only access"}
                  </p>
                </div>
              </div>

              <span className="os-welcome-badge">
                {context?.can_write ? (
                  <ShieldCheck size={15} />
                ) : (
                  <LockKeyhole size={15} />
                )}
                {context?.can_write ? "Can edit" : "Read only"}
              </span>
            </div>
          )}

          {(switchError ||
            sessionQuery.error ||
            teamsQuery.error ||
            teamError) && (
            <div className="os-error" role="alert">
              <CircleAlert size={18} />

              <span>
                {switchError ||
                  errorMessage(
                    sessionQuery.error ?? teamsQuery.error ?? teamError,
                  )}
              </span>

              <button
                type="button"
                onClick={() => {
                  setSwitchError("");
                  void queryClient.invalidateQueries();
                }}
              >
                Retry
              </button>
            </div>
          )}

          {switching || initializing ? (
            <Loading text="Loading workspace…" />
          ) : sessionQuery.isError ? (
            <Empty text="Unable to load the session." />
          ) : !user ? (
            <div className="os-onboarding">
              <span className="os-onboarding-icon">
                <Users size={29} />
              </span>

              <h2>Choose a demo identity</h2>

              <p>
                Blake can access Leadership and Sales. Avery is an
                administrator. Ellis has read-only access.
              </p>

              <button
                type="button"
                onClick={() => void switchUser("u2")}
                disabled={switching}
              >
                Continue as Blake
              </button>
            </div>
          ) : !teamId ? (
            <Empty text="No accessible teams." />
          ) : teamError ? (
            <Empty text="Unable to load this team." />
          ) : teamLoading || !context ? (
            <Loading text="Loading dashboard…" />
          ) : (
            <>
              {/* Summary statistics */}
              <div className="os-stats">
                <StatCard
                  label="Measurables"
                  value={scorecard?.measurables.length ?? 0}
                  hint={`${offTrackCount} off track last closed week`}
                  icon={BarChart3}
                />

                <StatCard
                  label="Open Issues"
                  value={issues.length}
                  hint="Sorted by priority"
                  icon={CircleAlert}
                />

                <StatCard
                  label="To-Dos"
                  value={todos.length}
                  hint={`${completedTodos} completed · ${overdueCount} overdue`}
                  icon={ClipboardList}
                />

                <StatCard
                  label="Quarterly Rocks"
                  value={rocks.length}
                  hint="Current quarter"
                  icon={Target}
                />
              </div>

              {/* Reusable Scorecard */}
              <Scorecard
                key={`${userId}:${teamId}:scorecard`}
                teamId={teamId}
                userId={userId}
                context={context}
                onOpenIssue={openIssue}
              />

              {/* Issues and To-Dos */}
              <div className="os-columns">
                <Issues
                  key={`${userId}:${teamId}:issues`}
                  teamId={teamId}
                  userId={userId}
                  context={context}
                  selectedIssueId={selectedIssueId}
                  onSelectIssue={setSelectedIssueId}
                  onTodoCreated={openTodo}
                />

                <Todos
                  key={`${userId}:${teamId}:todos`}
                  teamId={teamId}
                  userId={userId}
                  context={context}
                  selectedTodoId={selectedTodoId}
                  onSelectTodo={setSelectedTodoId}
                  onOpenIssue={openIssue}
                />
              </div>

              {/* Quarterly Rocks */}
              <section className="os-panel" id="rocks">
                <div className="os-panel-header">
                  <div>
                    <div className="os-eyebrow">QUARTERLY PRIORITIES</div>
                    <h2>Rocks & milestones</h2>
                    <p>Progress against the quarter&apos;s commitments</p>
                  </div>

                  <Target size={20} />
                </div>

                {rocks.length === 0 ? (
                  <Empty text="No Rocks this quarter." />
                ) : (
                  <div className="os-rock-grid">
                    {rocks.map((rock) => (
                      <div className="os-rock" key={rock.id}>
                        <div className="os-rock-header">
                          <strong>{rock.title}</strong>

                          <span
                            className={`os-status ${
                              rock.status === "off_track"
                                ? "negative"
                                : "positive"
                            }`}
                          >
                            {rock.status.replaceAll("_", " ")}
                          </span>
                        </div>

                        <small>
                          Owner: {ownerName(rock.owner_id, context.users)}
                        </small>

                        <div className="os-progress-label">
                          <span>Progress</span>

                          <strong>{rock.progress_percent}%</strong>
                        </div>

                        <div className="os-progress-track">
                          <div
                            style={{
                              width: `${Math.min(
                                100,
                                Math.max(0, rock.progress_percent),
                              )}%`,
                            }}
                          />
                        </div>

                        <details className="os-details">
                          <summary>{rock.milestones.length} milestones</summary>

                          {rock.milestones.length === 0 ? (
                            <p>No milestones</p>
                          ) : (
                            rock.milestones.map((milestone) => (
                              <p key={milestone.id}>
                                {milestone.done ? "✓" : "○"} {milestone.title}
                                {" · "}
                                {milestone.due_date}
                              </p>
                            ))
                          )}
                        </details>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </>
          )}
        </main>
      </div>
    </div>
  );
}
