"use client";

import { useCallback, useState } from "react";
import {
  ArrowDown,
  CheckCircle2,
  ListTodo,
  LockKeyhole,
  MessagesSquare,
} from "lucide-react";

import Issues from "@/components/issues";
import Todos from "@/components/todos";
import type { TeamContext } from "@/lib/api";

interface MeetingIDSProps {
  teamId: string;
  userId: string;
  context: TeamContext;
  initialIssueId?: string | null;
  // The parent will supply these in Step 2C.
  // Keeping them optional preserves compatibility with the current Meeting Page.
  sharedIssueId?: string | null;
  canControlSharedIssue?: boolean;
  isSharedIssueSaving?: boolean;
  onSharedIssueSelect?: (issueId: string | null) => void;
}

export default function MeetingIDS({
  teamId,
  userId,
  context,
  initialIssueId = null,
  sharedIssueId,
  canControlSharedIssue = false,
  isSharedIssueSaving = false,
  onSharedIssueSelect,
}: MeetingIDSProps) {
  const [localIssueId, setLocalIssueId] = useState<string | null>(
    initialIssueId,
  );
  const [selectedTodoId, setSelectedTodoId] = useState<string | null>(null);
  const [showTodos, setShowTodos] = useState(false);

  const isSharedMode = onSharedIssueSelect !== undefined;
  const selectedIssueId = isSharedMode ? (sharedIssueId ?? null) : localIssueId;

  const selectIssue = useCallback(
    (issueId: string | null) => {
      if (!isSharedMode) {
        setLocalIssueId(issueId);
        return;
      }

      // Other participants follow the facilitator's focus. They can still
      // create, solve, and edit Issues as authorized, but cannot move focus.
      if (!canControlSharedIssue || isSharedIssueSaving) return;
      onSharedIssueSelect(issueId);
    },
    [
      isSharedMode,
      canControlSharedIssue,
      isSharedIssueSaving,
      onSharedIssueSelect,
    ],
  );

  const openTodo = useCallback((todoId: string) => {
    setSelectedTodoId(todoId);
    setShowTodos(true);

    window.setTimeout(() => {
      document.getElementById("meeting-followups")?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    }, 50);
  }, []);

  const openIssue = useCallback(
    (issueId: string) => {
      selectIssue(issueId);

      window.setTimeout(() => {
        document.getElementById("meeting-issues")?.scrollIntoView({
          behavior: "smooth",
          block: "start",
        });
      }, 50);
    },
    [selectIssue],
  );

  return (
    <div className="space-y-5">
      <div className="rounded-2xl border border-indigo-100 bg-indigo-50/60 p-5">
        <div className="flex items-start gap-3">
          <div className="rounded-xl bg-white p-2.5 text-indigo-600">
            <MessagesSquare size={19} />
          </div>

          <div>
            <h3 className="text-sm font-bold text-slate-900">
              Identify, Discuss, Solve
            </h3>

            <p className="mt-1 text-xs leading-5 text-slate-600">
              Work through prioritized Issues, record solutions, and create
              clear follow-up commitments.
            </p>
          </div>
        </div>

        {isSharedMode && (
          <div className="mt-4 flex items-start gap-2 rounded-xl border border-indigo-100 bg-white/80 p-3 text-xs leading-5 text-slate-600">
            {canControlSharedIssue ? (
              <MessagesSquare
                size={16}
                className="mt-0.5 shrink-0 text-indigo-600"
              />
            ) : (
              <LockKeyhole
                size={16}
                className="mt-0.5 shrink-0 text-indigo-600"
              />
            )}
            <div>
              <p className="font-semibold text-slate-800">
                {canControlSharedIssue
                  ? "You control the team's current Issue"
                  : "Following the facilitator's selected Issue"}
              </p>
              <p>
                {isSharedIssueSaving
                  ? "Updating shared Issue selection..."
                  : selectedIssueId
                    ? "The highlighted Issue is shared across meeting participants."
                    : "No Issue is currently selected for discussion."}
              </p>
            </div>
          </div>
        )}
      </div>

      <div id="meeting-issues" className="min-w-0 scroll-mt-6">
        <Issues
          teamId={teamId}
          userId={userId}
          context={context}
          selectedIssueId={selectedIssueId}
          onSelectIssue={selectIssue}
          onTodoCreated={openTodo}
        />
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <button
          type="button"
          onClick={() => setShowTodos((value) => !value)}
          className="flex w-full items-center justify-between gap-3 text-left"
          aria-expanded={showTodos}
        >
          <div className="flex items-center gap-3">
            <div className="rounded-lg bg-emerald-50 p-2 text-emerald-600">
              <ListTodo size={18} />
            </div>

            <div>
              <p className="text-sm font-bold text-slate-900">
                Follow-up To-Dos
              </p>

              <p className="mt-1 text-xs text-slate-500">
                Review commitments created from Issues.
              </p>
            </div>
          </div>

          <ArrowDown
            size={17}
            className={`text-slate-400 transition-transform ${
              showTodos ? "rotate-180" : ""
            }`}
          />
        </button>
      </div>

      {showTodos && (
        <div id="meeting-followups" className="min-w-0 scroll-mt-6">
          <Todos
            teamId={teamId}
            userId={userId}
            context={context}
            selectedTodoId={selectedTodoId}
            onSelectTodo={setSelectedTodoId}
            onOpenIssue={openIssue}
          />
        </div>
      )}

      <div className="flex items-start gap-2 rounded-xl bg-slate-100 p-4 text-xs leading-5 text-slate-600">
        <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-emerald-600" />

        <span>
          Issue and To-Do changes are saved through the existing authorized Team
          API. During a live meeting, the facilitator&apos;s selected Issue is
          synchronized through the meeting API and SSE.
        </span>
      </div>
    </div>
  );
}
