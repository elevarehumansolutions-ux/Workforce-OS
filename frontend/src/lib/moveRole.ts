import { apiFetch } from "@/lib/api";
import type { MoveRole } from "@/components/MovePersonDialog";

// What a finished role move changed, kept so it can be undone.
export interface RoleMove {
  roleId: string;
  roleTitle: string;
  oldDepartmentId: string;
  oldReportsToId: string | null;
  // The old department's head, if that person moved with the role (otherwise null).
  oldHeadId: string | null;
}

// Changes who a role reports to. null puts it at the top of the chart.
export function setReportsTo(roleId: string, bossRoleId: string | null) {
  return apiFetch("/positions/" + roleId, { method: "PATCH", body: { reports_to_position_id: bossRoleId } });
}

// Puts the role back where it was: department first, then boss, then the old department's head.
export async function undoRoleMove(move: RoleMove) {
  await apiFetch("/positions/" + move.roleId + "/move", { method: "POST", body: { department_id: move.oldDepartmentId } });
  await setReportsTo(move.roleId, move.oldReportsToId);
  if (move.oldHeadId) {
    await apiFetch("/departments/" + move.oldDepartmentId, { method: "PATCH", body: { head_employee_id: move.oldHeadId } });
  }
}

// The ids of every role below this one on the chart. A role cannot report to any of them
// (that would be a loop), so they are not offered as its new boss.
export function rolesBelow(roles: MoveRole[], roleId: string): string[] {
  const below: string[] = [];
  const toCheck = [roleId];
  while (toCheck.length > 0) {
    const bossId = toCheck.pop();
    for (const role of roles) {
      if (role.reports_to_position_id === bossId && role.id !== roleId && !below.includes(role.id)) {
        below.push(role.id);
        toCheck.push(role.id);
      }
    }
  }
  return below;
}
