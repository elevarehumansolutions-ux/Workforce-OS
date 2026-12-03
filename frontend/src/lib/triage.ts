import { apiFetch } from "@/lib/api";

// One person the server suggests for a task, with the reasons in plain words.
export interface SuggestedOwner {
  employee_id: string;
  name: string;
  position_title: string | null;
  is_department_head: boolean;
  clocked_in: boolean;
  // When they clocked in (UTC text), or null if they are not clocked in.
  clocked_in_at: string | null;
  reasons: string[];
}

export interface Suggestions {
  suggestions: SuggestedOwner[];
  // Honest caveats, e.g. "Leave and skills are not known yet."
  notes: string[];
}

// The ids that decide who fits. Only the department is required; the rest sharpen the ranking.
export interface SuggestionQuery {
  departmentId: string;
  kpiId: string;
  workflowStepId: string;
  // The task's id when it already exists, so its current owner is left out of the list.
  taskId: string;
  // The deadline (UTC text), or "" when none. Due within 24 hours puts clocked-in people first.
  dueIso: string;
}

export function loadSuggestions(query: SuggestionQuery) {
  let path = "/triage/suggestions?department_id=" + query.departmentId;
  if (query.kpiId) path = path + "&kpi_id=" + query.kpiId;
  if (query.workflowStepId) path = path + "&workflow_step_id=" + query.workflowStepId;
  if (query.taskId) path = path + "&task_id=" + query.taskId;
  // Encoded because a time can contain "+", which would otherwise arrive as a space.
  if (query.dueIso) path = path + "&due_at=" + encodeURIComponent(query.dueIso);
  return apiFetch<Suggestions>(path);
}

// Tells the server who was shown and who the manager picked, so later slices can learn from it.
// This is bookkeeping: a failure here must never get in the way of the assignment, so errors
// are swallowed on purpose.
export async function recordChoice(taskId: string, shown: SuggestedOwner[], chosenEmployeeId: string) {
  try {
    await apiFetch("/triage/choices", {
      method: "POST",
      body: {
        task_id: taskId,
        shown: shown.map(function (s) {
          return s.employee_id;
        }),
        chosen_employee_id: chosenEmployeeId,
      },
    });
  } catch {
    // Deliberately ignored, see above.
  }
}

// "Clocked in since 09:12" in the viewer's own time zone (the server sends UTC).
export function clockedInText(person: SuggestedOwner): string {
  if (!person.clocked_in || !person.clocked_in_at) return "Not clocked in";
  const time = new Date(person.clocked_in_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return "Clocked in since " + time;
}
