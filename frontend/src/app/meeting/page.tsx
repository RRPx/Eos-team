"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  CircleAlert,
  Clock3,
  LoaderCircle,
  Play,
  Radio,
  RefreshCw,
  Square,
  Users,
} from "lucide-react";

import Scorecard from "@/components/scorecard";
import MeetingIDS from "@/components/meeting_ids";
import MeetingSummary from "@/components/meeting-summary";
import MeetingHistory from "@/components/meeting-history";
import Todos from "@/components/todos";
import { api } from "@/lib/api";
import {
  meetingApi,
  type MeetingSection,
  type MeetingState,
} from "@/lib/meeting-api";

const AGENDA: {
  id: MeetingSection;
  title: string;
  minutes: number;
  description: string;
}[] = [
  {
    id: "scorecard",
    title: "Scorecard",
    minutes: 5,
    description: "Review weekly performance",
  },
  {
    id: "ids",
    title: "IDS",
    minutes: 60,
    description: "Identify, Discuss, Solve",
  },
  {
    id: "conclude",
    title: "Conclude",
    minutes: 10,
    description: "Review To-Dos and rate the meeting",
  },
];

function formatTime(seconds: number): string {
  const total = Math.abs(Math.trunc(seconds));
  const minutes = Math.floor(total / 60);
  const remainder = total % 60;

  return (
    `${seconds < 0 ? "+" : ""}` +
    `${String(minutes).padStart(2, "0")}:` +
    `${String(remainder).padStart(2, "0")}`
  );
}

function initials(name: string): string {
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0] ?? "")
    .join("")
    .toUpperCase();
}

function errorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : "An unexpected error occurred.";
}

export default function MeetingPage() {
  const queryClient = useQueryClient();

  const [selectedTeamId, setSelectedTeamId] = useState("");

  const [connected, setConnected] = useState(false);
  const [rating, setRating] = useState<number | null>(null);

  const [focusedIssueId, setFocusedIssueId] = useState<string | null>(null);

  const [selectedTodoId, setSelectedTodoId] = useState<string | null>(null);

  const [completedMeeting, setCompletedMeeting] = useState<MeetingState | null>(
    null,
  );

  // The selected completed meeting ID is reflected in the URL, so
  // a summary can be revisited after refreshing or sharing its link.
  const [historicalMeetingId, setHistoricalMeetingId] = useState<string | null>(
    null,
  );

  const [actionError, setActionError] = useState("");

  // The clock changes only in an effect callback.
  // Date.now() is never called during rendering.
  const [clockMs, setClockMs] = useState(0);

  const [receivedAtMs, setReceivedAtMs] = useState(0);

  const lastMeetingId = useRef<string | null>(null);

  // ----------------------------------------------------------
  // Session and team queries
  // ----------------------------------------------------------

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

  // Read the requested team from the URL on the client.
  // The empty selection falls back to the first authorized
  // team while loading.
  const teamId = selectedTeamId || teams[0]?.id || "";

  const selectedTeam = teams.find((team) => team.id === teamId);

  const contextQuery = useQuery({
    queryKey: ["context", userId, teamId],
    queryFn: () => api.context(teamId),
    enabled: Boolean(userId && teamId),
  });

  // ----------------------------------------------------------
  // Meeting query — authoritative server state
  // ----------------------------------------------------------

  const meetingKey = ["active-meeting", userId, teamId] as const;

  const meetingQuery = useQuery({
    queryKey: meetingKey,
    queryFn: async () => {
      const result = await meetingApi.getActive(teamId);

      return {
        meeting: result,
        receivedAt: Date.now(),
      };
    },
    enabled: Boolean(userId && teamId),
    retry: 1,
    refetchOnWindowFocus: true,
    refetchOnReconnect: true,
  });

  const historyQuery = useQuery({
    queryKey: ["historical-meeting", userId, teamId, historicalMeetingId],
    queryFn: () => meetingApi.get(teamId, historicalMeetingId!),
    enabled: Boolean(userId && teamId && historicalMeetingId),
    retry: 1,
    refetchOnWindowFocus: false,
  });

  const activeMeeting = meetingQuery.data?.meeting ?? null;
  const historicalMeeting = historicalMeetingId
    ? historyQuery.data?.team_id === teamId
      ? historyQuery.data
      : completedMeeting?.id === historicalMeetingId &&
          completedMeeting.team_id === teamId
        ? completedMeeting
        : null
    : null;

  // An explicitly selected historical meeting takes precedence over
  // a newer live meeting. "Return to live" clears that selection.
  const currentMeeting = historicalMeetingId
    ? historicalMeeting
    : (activeMeeting ??
      (completedMeeting?.team_id === teamId ? completedMeeting : null));

  const isActive = currentMeeting !== null && currentMeeting.ended_at === null;

  const isAttendee =
    currentMeeting?.attendees.some((attendee) => attendee.user_id === userId) ??
    false;

  const canRate =
    isActive &&
    isAttendee &&
    contextQuery.data?.can_write === true &&
    currentMeeting?.section === "conclude";

  const myRating = currentMeeting?.ratings.find(
    (entry) => entry.user_id === userId,
  )?.rating;

  const currentAgendaIndex = AGENDA.findIndex(
    (item) => item.id === currentMeeting?.section,
  );

  // ----------------------------------------------------------
  // Clock
  // ----------------------------------------------------------

  useEffect(() => {
    // Read browser time only inside the effect callback.
    const interval = window.setInterval(() => {
      setClockMs(Date.now());
    }, 250);

    return () => {
      window.clearInterval(interval);
    };
  }, []);

  const responseTime = meetingQuery.data?.receivedAt ?? receivedAtMs;

  const elapsedSinceResponse = Math.max(
    0,
    Math.floor((clockMs - responseTime) / 1000),
  );

  const remaining =
    currentMeeting?.timer_initialized && isActive
      ? currentMeeting.section_remaining_seconds - elapsedSinceResponse
      : (currentMeeting?.section_remaining_seconds ?? 0);

  // ----------------------------------------------------------
  // SSE synchronization
  // ----------------------------------------------------------

  useEffect(() => {
    if (!userId || !teamId) return;

    let closed = false;

    const stream = new EventSource(meetingApi.eventsUrl(teamId));

    const refreshSharedState = () => {
      if (closed) return;

      // Every SSE event refreshes the active meeting.
      void queryClient.invalidateQueries({
        queryKey: ["active-meeting", userId, teamId],
      });

      // No 3-second throttle.
      // These queries are updated on every event.
      void queryClient.invalidateQueries({
        queryKey: ["scorecard", userId, teamId],
      });

      void queryClient.invalidateQueries({
        queryKey: ["issues", userId, teamId],
      });

      void queryClient.invalidateQueries({
        queryKey: ["todos", userId, teamId],
      });

      void queryClient.invalidateQueries({
        queryKey: ["context", userId, teamId],
      });
    };

    const onConnected = () => {
      if (closed) return;

      setConnected(true);
      refreshSharedState();
    };

    const onInvalidate = () => {
      refreshSharedState();
    };

    stream.addEventListener("connected", onConnected);

    stream.addEventListener("invalidate", onInvalidate);

    stream.onerror = () => {
      if (!closed) {
        setConnected(false);
      }
    };

    return () => {
      closed = true;
      stream.close();
    };
  }, [teamId, userId, queryClient]);

  // ----------------------------------------------------------
  // Meeting mutations
  // ----------------------------------------------------------

  // Shared Issue focus has its own mutation so selecting an Issue does not
  // reset meeting ratings or interfere with agenda lifecycle actions.
  const sharedIssueMutation = useMutation({
    mutationFn: (issueId: string | null) => {
      if (!currentMeeting || currentMeeting.ended_at) {
        throw new Error("There is no active meeting.");
      }
      return meetingApi.setCurrentIssue(teamId, currentMeeting.id, issueId);
    },
    onSuccess: (updated) => {
      setActionError("");
      queryClient.setQueryData(meetingKey, {
        meeting: updated,
        receivedAt: Date.now(),
      });
      // Re-fetch authoritative state to cover other edits arriving concurrently.
      void queryClient.invalidateQueries({ queryKey: meetingKey });
    },
    onError: (error) => setActionError(errorMessage(error)),
  });

  const meetingMutation = useMutation({
    mutationFn: (action: () => Promise<MeetingState>) => action(),

    onSuccess: (updated) => {
      setActionError("");
      setRating(null);
      setReceivedAtMs(Date.now());

      if (updated.ended_at) {
        setCompletedMeeting(updated);
        setHistoricalMeetingId(updated.id);
        queryClient.setQueryData(
          ["historical-meeting", userId, teamId, updated.id],
          updated,
        );
        const url = new URL(window.location.href);
        url.searchParams.set("team", teamId);
        url.searchParams.set("meeting", updated.id);
        window.history.replaceState({}, "", url);

        void queryClient.invalidateQueries({
          queryKey: ["meeting-history", userId, teamId],
        });

        // Invalidate the active query, which will now
        // return null. The saved result stays visible.
        void queryClient.invalidateQueries({
          queryKey: meetingKey,
        });
      } else {
        setCompletedMeeting(null);

        queryClient.setQueryData(meetingKey, {
          meeting: updated,
          receivedAt: Date.now(),
        });
      }
    },

    onError: (error) => {
      setActionError(errorMessage(error));
    },
  });

  function perform(action: () => Promise<MeetingState>) {
    if (meetingMutation.isPending) return;

    setActionError("");
    meetingMutation.mutate(action);
  }

  function changeTeam(nextTeamId: string) {
    if (meetingMutation.isPending) return;

    setSelectedTeamId(nextTeamId);
    setConnected(false);
    setRating(null);
    setFocusedIssueId(null);
    setSelectedTodoId(null);
    setCompletedMeeting(null);
    setHistoricalMeetingId(null);

    const url = new URL(window.location.href);
    url.searchParams.set("team", nextTeamId);
    url.searchParams.delete("meeting");
    window.history.replaceState({}, "", url);
  }

  // ----------------------------------------------------------
  // Team URL initialization
  // ----------------------------------------------------------

  useEffect(() => {
    if (!teams.length) return;

    const requestedTeam = new URLSearchParams(window.location.search).get(
      "team",
    );

    const permittedTeam = teams.find((team) => team.id === requestedTeam);

    if (permittedTeam && lastMeetingId.current !== permittedTeam.id) {
      lastMeetingId.current = permittedTeam.id;

      // Scheduled outside the effect's synchronous phase.
      queueMicrotask(() => {
        setSelectedTeamId(permittedTeam.id);
      });
    }
  }, [teams]);

  // Load the historical meeting ID from a bookmarked URL after mount.
  // This is a separate effect so changing teams does not reset a
  // valid historical link before it has been loaded.
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("meeting");
    if (!id) return;
    queueMicrotask(() => setHistoricalMeetingId(id));
  }, []);

  function showHistoricalMeeting(meetingId: string) {
    setActionError("");
    setCompletedMeeting(null);
    setHistoricalMeetingId(meetingId);
    const url = new URL(window.location.href);
    url.searchParams.set("team", teamId);
    url.searchParams.set("meeting", meetingId);
    window.history.replaceState({}, "", url);
  }

  function showActiveMeeting() {
    setHistoricalMeetingId(null);
    setCompletedMeeting(null);
    const url = new URL(window.location.href);
    url.searchParams.delete("meeting");
    window.history.replaceState({}, "", url);
    void meetingQuery.refetch();
  }

  // ----------------------------------------------------------
  // Helpers
  // ----------------------------------------------------------

  function attendeeName(id: string): string {
    return (
      contextQuery.data?.users.find((member) => member.id === id)?.name ??
      (id === userId ? user?.name : null) ??
      id
    );
  }

  const initialLoading =
    sessionQuery.isPending ||
    teamsQuery.isPending ||
    meetingQuery.isPending ||
    (Boolean(historicalMeetingId) && historyQuery.isPending);

  const queryError =
    sessionQuery.error ??
    teamsQuery.error ??
    meetingQuery.error ??
    historyQuery.error ??
    contextQuery.error;

  return (
    <main className="min-h-screen bg-[#f5f7fc] text-slate-900">
      <div className="mx-auto max-w-6xl px-5 py-8">
        {/* Header */}
        <header className="mb-8 flex flex-wrap items-center justify-between gap-4">
          <div>
            <Link
              href={teamId ? `/teams/${encodeURIComponent(teamId)}` : "/"}
              className="mb-3 inline-flex items-center gap-2 text-sm text-slate-500 hover:text-indigo-600"
            >
              <ArrowLeft size={16} />
              Back to Team Page
            </Link>

            <h1 className="text-3xl font-bold tracking-tight">
              Level 10 Meeting
            </h1>

            <p className="mt-2 text-sm text-slate-500">
              Shared team meetings with real-time updates.
            </p>
          </div>

          <div className="flex items-center gap-3">
            <span
              className={`inline-flex items-center gap-2 rounded-full px-3 py-2 text-xs font-semibold ${
                connected
                  ? "bg-emerald-100 text-emerald-700"
                  : "bg-slate-200 text-slate-500"
              }`}
            >
              <Radio size={14} />
              {connected ? "Live connection" : "Connecting"}
            </span>

            <button
              type="button"
              onClick={() => {
                void meetingQuery.refetch();
                void contextQuery.refetch();
              }}
              title="Refresh meeting"
              className="rounded-xl border border-slate-200 bg-white p-2.5 text-slate-600 hover:bg-slate-50"
            >
              <RefreshCw size={17} />
            </button>
          </div>
        </header>

        {/* Team and identity */}
        <section className="mb-6 flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-slate-400">
              Your team
            </p>

            <select
              value={teamId}
              onChange={(event) => changeTeam(event.target.value)}
              disabled={meetingMutation.isPending}
              className="mt-2 min-w-56 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold"
            >
              {teams.map((team) => (
                <option key={team.id} value={team.id}>
                  {team.name}
                </option>
              ))}
            </select>
          </div>

          <div className="text-right">
            <p className="text-xs text-slate-400">Signed in as</p>

            <p className="mt-1 text-sm font-semibold">
              {user?.name ?? "Loading..."}
            </p>

            <p className="text-xs text-slate-500">{user?.role ?? ""}</p>
          </div>
        </section>

        {userId && teamId && (
          <MeetingHistory
            key={`${userId}:${teamId}:history`}
            userId={userId}
            teamId={teamId}
            selectedMeetingId={historicalMeetingId}
            onSelectMeeting={showHistoricalMeeting}
            onReturnToLive={showActiveMeeting}
          />
        )}

        {/* Errors */}
        {(actionError || queryError) && (
          <div
            role="alert"
            className="mb-6 flex items-center gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
          >
            <CircleAlert size={18} />
            {actionError || errorMessage(queryError)}
          </div>
        )}

        {initialLoading ? (
          <div className="flex items-center justify-center gap-3 rounded-2xl bg-white p-16 text-slate-500">
            <LoaderCircle size={20} className="animate-spin" />
            Loading meeting...
          </div>
        ) : !teamId ? (
          <div className="rounded-2xl bg-white p-10 text-center text-slate-500">
            No accessible teams.
          </div>
        ) : !currentMeeting || currentMeeting.ended_at ? (
          /* No active meeting / Completed */
          <section className="rounded-3xl border border-slate-200 bg-white p-10 text-center shadow-sm">
            <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
              <CalendarClock size={28} />
            </div>

            <h2 className="text-2xl font-bold">
              {currentMeeting?.ended_at
                ? "Meeting completed"
                : historicalMeetingId
                  ? "Summary not available"
                  : "Ready for your next meeting?"}
            </h2>

            <p className="mx-auto mt-3 max-w-lg text-sm leading-6 text-slate-500">
              {currentMeeting?.ended_at
                ? "The meeting has ended and its summary has been saved."
                : historicalMeetingId
                  ? "This meeting could not be loaded. Check the link or your access to this team."
                  : `There is no active meeting for ${
                      selectedTeam?.name ?? "this team"
                    }.`}
            </p>

            {currentMeeting?.ended_at && (
              <div className="mx-auto mt-7 max-w-4xl">
                <MeetingSummary
                  meeting={currentMeeting}
                  context={contextQuery.data}
                />
                <div className="mt-5 flex flex-wrap items-center justify-center gap-3">
                  <button
                    type="button"
                    onClick={() => {
                      const url = new URL(window.location.href);
                      url.searchParams.set("team", teamId);
                      url.searchParams.set("meeting", currentMeeting.id);
                      window.history.replaceState({}, "", url);
                      void navigator.clipboard
                        .writeText(url.toString())
                        .catch(() => {
                          window.prompt(
                            "Copy this meeting summary URL:",
                            url.toString(),
                          );
                        });
                    }}
                    className="rounded-xl border border-slate-200 px-5 py-3 text-sm font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    Copy summary link
                  </button>
                  <button
                    type="button"
                    onClick={showActiveMeeting}
                    className="rounded-xl border border-indigo-200 px-5 py-3 text-sm font-semibold text-indigo-700 hover:bg-indigo-50"
                  >
                    Return to live meeting
                  </button>
                </div>
              </div>
            )}

            {historicalMeetingId && !currentMeeting && (
              <button
                type="button"
                onClick={showActiveMeeting}
                className="mt-6 rounded-xl border border-indigo-200 px-5 py-3 text-sm font-semibold text-indigo-700 hover:bg-indigo-50"
              >
                Return to live meeting
              </button>
            )}

            {!historicalMeetingId && contextQuery.data?.can_write && (
              <button
                type="button"
                disabled={meetingMutation.isPending}
                onClick={() => perform(() => meetingApi.start(teamId))}
                className="mt-7 inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-6 py-3 text-sm font-bold text-white disabled:opacity-50"
              >
                <Play size={17} />
                Start Meeting
              </button>
            )}
          </section>
        ) : (
          /* Active meeting */
          <div className="space-y-6">
            {/* Meeting header and agenda */}
            <section className="rounded-3xl bg-[#192643] p-7 text-white shadow-lg">
              <div className="flex flex-wrap items-start justify-between gap-5">
                <div>
                  <span className="inline-flex items-center gap-2 rounded-full bg-emerald-400/15 px-3 py-1.5 text-xs font-semibold text-emerald-300">
                    <span className="h-2 w-2 rounded-full bg-emerald-400" />
                    Live meeting
                  </span>

                  <h2 className="mt-3 text-2xl font-bold">
                    {selectedTeam?.name ?? teamId}
                  </h2>

                  <p className="mt-2 text-sm text-slate-300">
                    Facilitator: {attendeeName(currentMeeting.facilitator_id)}
                  </p>
                </div>

                <div className="text-right">
                  <p className="mb-2 text-xs font-bold uppercase tracking-widest text-slate-400">
                    {remaining < 0 ? "Overtime" : "Time remaining"}
                  </p>

                  <div
                    className={`flex items-center justify-end gap-3 text-4xl font-bold tabular-nums ${
                      remaining < 0 ? "text-rose-300" : "text-white"
                    }`}
                  >
                    <Clock3 size={24} />
                    {formatTime(remaining)}
                  </div>

                  {!currentMeeting.timer_initialized && (
                    <p className="mt-2 text-xs text-amber-300">
                      Live timer not initialized
                    </p>
                  )}
                </div>
              </div>

              <div className="mt-8 grid gap-3 md:grid-cols-3">
                {AGENDA.map((item, index) => {
                  const active = item.id === currentMeeting.section;

                  const complete = index < currentAgendaIndex;

                  return (
                    <div
                      key={item.id}
                      className={`rounded-xl border p-4 ${
                        active
                          ? "border-indigo-300 bg-indigo-400/20"
                          : "border-white/10 bg-white/5"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-bold">{item.title}</span>

                        {complete ? (
                          <CheckCircle2
                            size={17}
                            className="text-emerald-300"
                          />
                        ) : (
                          <span className="text-xs text-slate-300">
                            {item.minutes} min
                          </span>
                        )}
                      </div>

                      <p className="mt-2 text-xs text-slate-300">
                        {item.description}
                      </p>
                    </div>
                  );
                })}
              </div>
            </section>

            {/* Workspace + attendees */}
            <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_290px]">
              <section className="min-w-0 space-y-5">
                <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                  <p className="text-xs font-bold uppercase tracking-widest text-indigo-500">
                    Current agenda
                  </p>

                  <h3 className="mt-2 text-xl font-bold">
                    {AGENDA[currentAgendaIndex]?.title}
                  </h3>
                </div>

                {contextQuery.isPending ? (
                  <div className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500">
                    Loading team data...
                  </div>
                ) : contextQuery.isError ? (
                  <div className="rounded-2xl border border-red-200 bg-white p-6 text-sm text-red-600">
                    {errorMessage(contextQuery.error)}
                  </div>
                ) : user && contextQuery.data ? (
                  <>
                    {/* Scorecard */}
                    {currentMeeting.section === "scorecard" && (
                      <Scorecard
                        teamId={teamId}
                        userId={user.id}
                        context={contextQuery.data}
                        onOpenIssue={(issueId) => {
                          setFocusedIssueId(issueId);
                        }}
                      />
                    )}

                    {currentMeeting.section === "scorecard" &&
                      focusedIssueId && (
                        <div className="rounded-xl border border-indigo-200 bg-indigo-50 p-4 text-sm text-indigo-800">
                          Issue selected. It will be highlighted in IDS.
                        </div>
                      )}

                    {/* Interactive IDS */}
                    {currentMeeting.section === "ids" && (
                      <MeetingIDS
                        key={`${teamId}-${currentMeeting.id}`}
                        teamId={teamId}
                        userId={user.id}
                        context={contextQuery.data}
                        initialIssueId={focusedIssueId}
                        sharedIssueId={currentMeeting.current_issue_id}
                        canControlSharedIssue={
                          currentMeeting.can_facilitate &&
                          isAttendee &&
                          !meetingMutation.isPending
                        }
                        isSharedIssueSaving={sharedIssueMutation.isPending}
                        onSharedIssueSelect={(issueId) => {
                          if (
                            !currentMeeting.can_facilitate ||
                            !isAttendee ||
                            sharedIssueMutation.isPending ||
                            meetingMutation.isPending
                          )
                            return;
                          setActionError("");
                          sharedIssueMutation.mutate(issueId);
                        }}
                      />
                    )}

                    {/* Conclude */}
                    {currentMeeting.section === "conclude" && (
                      <div className="space-y-5">
                        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                          <h4 className="text-lg font-bold">
                            Review commitments
                          </h4>

                          <p className="mt-2 text-sm text-slate-500">
                            Review To-Dos before ending the meeting.
                          </p>
                        </div>

                        <Todos
                          teamId={teamId}
                          userId={user.id}
                          context={contextQuery.data}
                          selectedTodoId={selectedTodoId}
                          onSelectTodo={setSelectedTodoId}
                          onOpenIssue={setFocusedIssueId}
                        />

                        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                          <h4 className="text-lg font-bold">
                            Rate this meeting
                          </h4>

                          {canRate ? (
                            <>
                              <div className="mt-4 flex flex-wrap gap-2">
                                {Array.from(
                                  { length: 10 },
                                  (_, index) => index + 1,
                                ).map((value) => (
                                  <button
                                    key={value}
                                    type="button"
                                    onClick={() => setRating(value)}
                                    className={`h-10 w-10 rounded-lg border text-sm font-bold ${
                                      (rating ?? myRating) === value
                                        ? "border-indigo-600 bg-indigo-600 text-white"
                                        : "border-slate-200 bg-white text-slate-600"
                                    }`}
                                  >
                                    {value}
                                  </button>
                                ))}
                              </div>

                              <button
                                type="button"
                                disabled={
                                  meetingMutation.isPending || rating === null
                                }
                                onClick={() => {
                                  if (rating === null) return;

                                  perform(() =>
                                    meetingApi.rate(
                                      teamId,
                                      currentMeeting.id,
                                      rating,
                                    ),
                                  );
                                }}
                                className="mt-4 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-bold text-white disabled:opacity-40"
                              >
                                {myRating ? "Update rating" : "Submit rating"}
                              </button>
                            </>
                          ) : (
                            <p className="mt-3 text-sm text-slate-500">
                              {isAttendee
                                ? "Your role cannot submit ratings."
                                : "Join the meeting to rate it."}
                            </p>
                          )}

                          <p className="mt-5 text-sm text-slate-600">
                            Meeting average:{" "}
                            <strong>
                              {currentMeeting.rating_average ?? "Not rated"}
                            </strong>
                          </p>
                        </div>
                      </div>
                    )}
                  </>
                ) : null}

                {/* Actions */}
                <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                  {!isAttendee ? (
                    <button
                      type="button"
                      disabled={meetingMutation.isPending}
                      onClick={() =>
                        perform(() =>
                          meetingApi.join(teamId, currentMeeting.id),
                        )
                      }
                      className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-bold text-white disabled:opacity-50"
                    >
                      <Users size={17} />
                      Join Meeting
                    </button>
                  ) : currentMeeting.can_facilitate ? (
                    <div className="flex flex-wrap gap-3">
                      {currentMeeting.section !== "conclude" && (
                        <button
                          type="button"
                          disabled={meetingMutation.isPending}
                          onClick={() =>
                            perform(() =>
                              meetingApi.advance(teamId, currentMeeting.id),
                            )
                          }
                          className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-bold text-white disabled:opacity-50"
                        >
                          Next section
                          <ArrowRight size={17} />
                        </button>
                      )}

                      <button
                        type="button"
                        disabled={meetingMutation.isPending}
                        onClick={() => {
                          if (
                            !window.confirm(
                              "End this meeting and save its summary?",
                            )
                          )
                            return;

                          perform(() =>
                            meetingApi.end(teamId, currentMeeting.id),
                          );
                        }}
                        className="inline-flex items-center gap-2 rounded-xl border border-red-200 px-5 py-3 text-sm font-bold text-red-600 hover:bg-red-50 disabled:opacity-50"
                      >
                        <Square size={15} />
                        End Meeting
                      </button>
                    </div>
                  ) : (
                    <p className="text-sm text-slate-500">
                      You&apos;ve joined the meeting. Only the facilitator
                      controls the agenda.
                    </p>
                  )}
                </div>
              </section>

              {/* Attendees sidebar */}
              <aside className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="mb-5 flex items-center gap-3">
                  <Users size={19} className="text-indigo-600" />

                  <h3 className="font-bold">Attendees</h3>

                  <span className="ml-auto rounded-full bg-slate-100 px-2.5 py-1 text-xs font-bold">
                    {currentMeeting.attendees.length}
                  </span>
                </div>

                <div className="space-y-4">
                  {currentMeeting.attendees.map((attendee) => {
                    const name = attendeeName(attendee.user_id);

                    const facilitator =
                      attendee.user_id === currentMeeting.facilitator_id;

                    const rated = currentMeeting.ratings.some(
                      (entry) => entry.user_id === attendee.user_id,
                    );

                    return (
                      <div
                        key={attendee.user_id}
                        className="flex items-center gap-3"
                      >
                        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-xs font-bold text-indigo-700">
                          {initials(name)}
                        </div>

                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-semibold">
                            {name}
                          </p>

                          <p className="text-xs text-slate-400">
                            {facilitator ? "Facilitator" : "Attendee"}
                          </p>
                        </div>

                        {rated && (
                          <CheckCircle2
                            size={16}
                            className="text-emerald-500"
                          />
                        )}
                      </div>
                    );
                  })}
                </div>

                <p className="mt-6 border-t border-slate-100 pt-5 text-xs leading-5 text-slate-500">
                  Meeting updates are synchronized automatically through SSE.
                </p>
              </aside>
            </div>
          </div>
        )}

        {(meetingMutation.isPending || sharedIssueMutation.isPending) && (
          <div className="fixed bottom-6 right-6 flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-3 text-sm font-semibold text-white shadow-lg">
            <LoaderCircle size={16} className="animate-spin" />
            Saving changes...
          </div>
        )}
      </div>
    </main>
  );
}
