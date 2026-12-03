"use client";

import { useLoad } from "@/lib/useLoad";
import { clockedInText, loadSuggestions } from "@/lib/triage";
import type { SuggestedOwner, SuggestionQuery } from "@/lib/triage";

interface SuggestedOwnersProps {
  query: SuggestionQuery;
  // The person currently chosen in the form, so their card can be highlighted.
  selectedId: string;
  // Called when the manager clicks a card. The manager still presses Assign themselves.
  onPick: (employeeId: string) => void;
  // Called with the list that was shown, so the screen can record it with the final choice.
  onShown: (shown: SuggestedOwner[]) => void;
  // A screen that stays open after giving someone work raises this number, to load fresh suggestions.
  refreshCount?: number;
}

// Up to three people who fit this task best, with the reasons. It only helps the manager choose:
// nothing is assigned until they press the screen's own Assign button.
export default function SuggestedOwners({ query, selectedId, onPick, onShown, refreshCount }: SuggestedOwnersProps) {
  // The key changes whenever the department, goal, step, task, deadline or refresh number changes, which
  // loads fresh suggestions.
  const key = [query.departmentId, query.kpiId, query.workflowStepId, query.taskId, query.dueIso, refreshCount].join("|");
  const state = useLoad(
    key,
    function () {
      // Setting state here is fine (it runs after the answer arrives). If two answers cross, the
      // recorded "shown" list can be the older one; that only affects bookkeeping, never the assignment.
      return loadSuggestions(query).then(function (answer) {
        onShown(answer.suggestions);
        return answer;
      });
    },
    "Couldn't load suggestions."
  );

  return (
    <div className="w-full rounded-xl border border-indigo-400/20 bg-indigo-500/5 p-3">
      <p className="text-xs font-semibold uppercase tracking-wide text-indigo-200">Suggested owners</p>

      {state.loading ? <p className="mt-2 text-xs text-gray-400">Finding the best fit…</p> : null}
      {state.error ? <p className="mt-2 text-xs text-gray-400">Couldn&apos;t load suggestions. You can still choose anyone below.</p> : null}

      {state.data && state.data.suggestions.length === 0 ? (
        <p className="mt-2 text-xs text-gray-400">
          No one in this department can be suggested yet (they need an active account). You can still choose below.
        </p>
      ) : null}

      {state.data
        ? state.data.suggestions.map(function (person, index) {
            const picked = person.employee_id === selectedId;
            return (
              <button
                key={person.employee_id}
                type="button"
                onClick={function () {
                  onPick(person.employee_id);
                }}
                className={
                  "mt-2 block w-full rounded-lg border px-3 py-2 text-left transition " +
                  (picked ? "border-indigo-400 bg-indigo-500/15" : "border-white/10 hover:border-indigo-400/50 hover:bg-white/5")
                }
              >
                <span className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-semibold text-white">
                    {index + 1}. {person.name}
                  </span>
                  {person.position_title ? <span className="text-xs text-gray-400">{person.position_title}</span> : null}
                  {person.is_department_head ? (
                    <span className="rounded-full bg-white/10 px-2 py-0.5 text-[10px] text-gray-300">Department head</span>
                  ) : null}
                  <span className={"text-xs " + (person.clocked_in ? "text-emerald-300" : "text-gray-500")}>
                    {clockedInText(person)}
                  </span>
                </span>
                {person.reasons.length > 0 ? (
                  <span className="mt-1 block text-xs text-gray-400">{person.reasons.join(" · ")}</span>
                ) : null}
              </button>
            );
          })
        : null}

      {state.data
        ? state.data.notes.map(function (note) {
            return (
              <p key={note} className="mt-2 text-[11px] text-gray-500">
                {note}
              </p>
            );
          })
        : null}
    </div>
  );
}
