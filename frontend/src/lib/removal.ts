import { apiFetch } from "@/lib/api";

// Everything attached to a department, by name (from GET /removal/departments/{id}).
export interface DepartmentAttachments {
  roles_with_people: string[];
  empty_roles: string[];
  open_tasks: string[];
  kpis: string[];
  workflow_templates: string[];
  running_cases: string[];
  pending_recommendations: number;
}

export interface DepartmentChoices {
  move_to_department_id: string | null;
  open_tasks: "move" | "cancel";
}

export interface RoleAttachments {
  people: string[];
  roles_reporting_to_it: string[];
  pending_recommendations: number;
}

export function loadDepartmentAttachments(departmentId: string) {
  return apiFetch<DepartmentAttachments>("/removal/departments/" + departmentId);
}

// The confirmed delete: also deals with everything attached.
export function removeDepartmentAndAttached(departmentId: string, choices: DepartmentChoices) {
  return apiFetch("/removal/departments/" + departmentId, { method: "POST", body: choices });
}

export function loadRoleAttachments(positionId: string) {
  return apiFetch<RoleAttachments>("/removal/positions/" + positionId);
}

export function removeRoleAndAttached(positionId: string, movePeopleTo: string | null) {
  return apiFetch("/removal/positions/" + positionId, {
    method: "POST",
    body: { move_people_to_position_id: movePeopleTo },
  });
}

// Workflows, steps, objectives and key results share one window. Each kind below is the last
// part of its address: GET lists what is attached, POST deletes.
export type RemovalKind = "workflow-templates" | "workflow-steps" | "objectives" | "key-results";

// One heading in the window with the names under it.
export interface AttachedGroup {
  heading: string;
  names: string[];
}

// The server sends different lists for each kind; this gives each list its heading.
export async function loadAttachedGroups(kind: RemovalKind, id: string): Promise<AttachedGroup[]> {
  const found = await apiFetch<Record<string, string[]>>("/removal/" + kind + "/" + id);
  const headings: Record<string, string> = {
    running_cases: "Running cases that will be cancelled",
    open_tasks: kind === "workflow-steps" ? "Open tasks that will be cancelled; their cases move on" : "Their open tasks, cancelled with them",
    key_results: "Key results deleted with it",
    kpis: "KPIs that stay, but no longer measure it",
  };
  return Object.keys(found).map(function (name) {
    return { heading: headings[name], names: found[name] };
  });
}

export function removeAndAttached(kind: RemovalKind, id: string) {
  return apiFetch("/removal/" + kind + "/" + id, { method: "POST" });
}

export function hasAttachments(found: DepartmentAttachments): boolean {
  const names =
    found.roles_with_people.length +
    found.empty_roles.length +
    found.open_tasks.length +
    found.kpis.length +
    found.workflow_templates.length +
    found.running_cases.length;
  return names + found.pending_recommendations > 0;
}
