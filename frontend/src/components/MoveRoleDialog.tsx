"use client";

import { useState } from "react";
import Modal from "@/components/Modal";
import type { MoveDepartment, MoveRole } from "@/components/MovePersonDialog";
import { ApiError, apiFetch } from "@/lib/api";
import { rolesBelow, setReportsTo } from "@/lib/moveRole";
import type { RoleMove } from "@/lib/moveRole";
import { fullName } from "@/lib/tasks";
import type { Employee } from "@/lib/tasks";

interface MoveRoleDialogProps {
  role: MoveRole;
  // Every role on the chart, to choose who the moved role reports to.
  roles: MoveRole[];
  departments: MoveDepartment[];
  employees: Employee[];
  // Set when the role was dropped onto a department on the chart.
  startDepartmentId?: string;
  // The message is empty when the window was closed without moving. "moved" is given after a
  // move, so the page can highlight the role and offer Undo.
  onClose: (message: string, moved?: RoleMove) => void;
}

export default function MoveRoleDialog(props: MoveRoleDialogProps) {
  // The role of a department's head: the natural boss for a role arriving there. If there is no
  // such role (or it sits below the moved role), the current boss is kept.
  function suggestedBoss(newDepartmentId: string): string {
    const current = props.role.reports_to_position_id || "";
    const department = props.departments.find(function (d) { return d.id === newDepartmentId; });
    if (!department) return current;
    const head = props.employees.find(function (e) { return e.id === department.head_employee_id; });
    if (!head || !head.position_id || head.position_id === props.role.id) return current;
    if (rolesBelow(props.roles, props.role.id).includes(head.position_id)) return current;
    return head.position_id;
  }

  const [departmentId, setDepartmentId] = useState(props.startDepartmentId || "");
  // Empty means "nobody": the role sits at the top of the chart.
  const [bossId, setBossId] = useState(suggestedBoss(props.startDepartmentId || ""));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const oldDepartment = props.departments.find(function (d) { return d.id === props.role.department_id; });
  const newDepartment = props.departments.find(function (d) { return d.id === departmentId; });
  const holders = props.employees.filter(function (e) { return e.position_id === props.role.id && e.status === "active"; });
  const leavingHead = holders.find(function (e) { return oldDepartment !== undefined && oldDepartment.head_employee_id === e.id; });

  // The role itself and everything under it cannot be its boss.
  const notAllowed = rolesBelow(props.roles, props.role.id).concat(props.role.id);
  const bossChoices = props.roles.filter(function (r) { return !notAllowed.includes(r.id); });
  const boss = props.roles.find(function (r) { return r.id === bossId; });

  function chooseDepartment(newDepartmentId: string) {
    setDepartmentId(newDepartmentId);
    setBossId(suggestedBoss(newDepartmentId));
  }

  async function move() {
    if (!newDepartment) return;
    setBusy(true);
    setError("");
    const moved: RoleMove = {
      roleId: props.role.id,
      roleTitle: props.role.title,
      oldDepartmentId: props.role.department_id,
      oldReportsToId: props.role.reports_to_position_id,
      oldHeadId: leavingHead ? leavingHead.id : null,
    };
    const done = props.role.title + " is now in " + newDepartment.name + (boss ? ", reporting to " + boss.title : ", at the top of the chart") + ".";
    try {
      await apiFetch("/positions/" + props.role.id + "/move", { method: "POST", body: { department_id: newDepartment.id } });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't move that role. Try again.");
      setBusy(false);
      return;
    }
    // The role has moved. If changing the boss now fails, say so and still offer Undo.
    if ((bossId || null) !== props.role.reports_to_position_id) {
      try {
        await setReportsTo(props.role.id, bossId || null);
      } catch (err) {
        const reason = err instanceof ApiError ? err.message : "try again from Organization Structure";
        props.onClose(props.role.title + " is now in " + newDepartment.name + ", but who it reports to was not changed: " + reason, moved);
        return;
      }
    }
    props.onClose(done, moved);
  }

  return (
    <Modal title={"Move the role " + props.role.title} onClose={function () { props.onClose(""); }}>
      <div className="space-y-4 text-sm">
        <p className="text-gray-400">Now in {oldDepartment ? oldDepartment.name : "no department"}</p>

        <label className="block text-xs text-gray-400">
          Move to department
          <select
            value={departmentId}
            onChange={function (e) { chooseDepartment(e.target.value); }}
            className="mt-1 block w-full rounded-lg border border-white/10 bg-[#05070f] px-3 py-2 text-sm text-gray-200 outline-none focus:border-indigo-500"
          >
            <option value="">Choose a department</option>
            {props.departments
              .filter(function (d) { return d.id !== props.role.department_id; })
              .map(function (d) { return <option key={d.id} value={d.id}>{d.name}</option>; })}
          </select>
        </label>

        {newDepartment ? (
          <label className="block text-xs text-gray-400">
            Reports to (this decides where the box sits on the chart)
            <select
              value={bossId}
              onChange={function (e) { setBossId(e.target.value); }}
              className="mt-1 block w-full rounded-lg border border-white/10 bg-[#05070f] px-3 py-2 text-sm text-gray-200 outline-none focus:border-indigo-500"
            >
              <option value="">Nobody (top of the chart)</option>
              {bossChoices.map(function (r) {
                const inDepartment = props.departments.find(function (d) { return d.id === r.department_id; });
                return <option key={r.id} value={r.id}>{r.title + (inDepartment ? " (" + inDepartment.name + ")" : "")}</option>;
              })}
            </select>
          </label>
        ) : null}

        {newDepartment ? (
          <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-100">
            <p className="font-semibold">What will change</p>
            <ul className="mt-1 list-disc space-y-1 pl-4">
              <li>
                {holders.length === 0 ? "Nobody holds this role, so only the role moves." : "These people move with it: " + holders.map(fullName).join(", ") + "."}
              </li>
              {leavingHead && oldDepartment ? <li>{oldDepartment.name} will have no head, because {fullName(leavingHead)} is leaving it.</li> : null}
              <li>Roles under this one stay under it, in their own departments.</li>
              <li>Tasks, past scores, access levels and each person&apos;s recorded manager do not change.</li>
            </ul>
          </div>
        ) : null}

        {error ? <p className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">{error}</p> : null}

        <div className="flex justify-end gap-2">
          <button type="button" onClick={function () { props.onClose(""); }} className="rounded-lg border border-white/10 px-4 py-2 text-xs text-gray-300 hover:bg-white/5">
            Cancel
          </button>
          <button type="button" disabled={!newDepartment || busy} onClick={move} className="rounded-lg bg-indigo-500 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-600 disabled:opacity-50">
            {busy ? "Moving…" : newDepartment ? "Move to " + newDepartment.name : "Move"}
          </button>
        </div>
      </div>
    </Modal>
  );
}
