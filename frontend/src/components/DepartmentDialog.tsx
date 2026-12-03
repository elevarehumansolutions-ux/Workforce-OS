"use client";

import { FormEvent, useState } from "react";
import Modal from "@/components/Modal";
import { ApiError } from "@/lib/api";
import type { DepartmentFields } from "@/lib/departments";

interface DepartmentDialogProps {
  title: string;
  // What the boxes start with.
  start: DepartmentFields;
  // Saves; if the server refuses, it throws and the message is shown in the window.
  onSave: (fields: DepartmentFields) => Promise<void>;
  onClose: () => void;
}

// An empty box means "not set". Otherwise it must be a number from 0 to 100.
function isPercentage(text: string): boolean {
  if (text === "") return true;
  const value = Number(text);
  return !Number.isNaN(value) && value >= 0 && value <= 100;
}

export default function DepartmentDialog(props: DepartmentDialogProps) {
  const [name, setName] = useState(props.start.name);
  const [critical, setCritical] = useState(props.start.is_critical);
  const [revenue, setRevenue] = useState(props.start.revenue_allocation_percentage || "");
  const [margin, setMargin] = useState(props.start.profit_margin_percentage || "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (name.trim() === "") {
      setError("Give the department a name.");
      return;
    }
    if (!isPercentage(revenue.trim()) || !isPercentage(margin.trim())) {
      setError("Revenue share and profit margin must be numbers from 0 to 100, or empty.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      await props.onSave({
        name: name.trim(),
        is_critical: critical,
        revenue_allocation_percentage: revenue.trim() === "" ? null : revenue.trim(),
        profit_margin_percentage: margin.trim() === "" ? null : margin.trim(),
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't save. Check your connection and try again.");
      setSaving(false);
    }
  }

  const fieldClass =
    "w-full rounded-lg border border-white/10 bg-[#05070f] px-3 py-2 text-sm text-white outline-none focus:border-indigo-500";

  return (
    <Modal title={props.title} onClose={props.onClose}>
      <form onSubmit={submit} className="space-y-4">
        <label className="block text-sm text-gray-300">
          Name
          <input autoFocus value={name} onChange={function (e) { setName(e.target.value); }} className={fieldClass + " mt-1"} />
        </label>
        <label className="flex items-center gap-2 text-sm text-gray-300">
          <input type="checkbox" checked={critical} onChange={function (e) { setCritical(e.target.checked); }} />
          This is a critical department
        </label>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block text-sm text-gray-300">
            Revenue share % <span className="text-gray-500">(optional)</span>
            <input inputMode="decimal" value={revenue} onChange={function (e) { setRevenue(e.target.value); }} className={fieldClass + " mt-1"} />
          </label>
          <label className="block text-sm text-gray-300">
            Profit margin % <span className="text-gray-500">(optional)</span>
            <input inputMode="decimal" value={margin} onChange={function (e) { setMargin(e.target.value); }} className={fieldClass + " mt-1"} />
          </label>
        </div>
        {error ? <p className="text-sm text-red-300">{error}</p> : null}
        <div className="flex justify-end gap-3">
          <button type="button" onClick={props.onClose} className="rounded-lg border border-white/15 px-4 py-2 text-sm text-gray-300 hover:bg-white/5">
            Cancel
          </button>
          <button type="submit" disabled={saving} className="rounded-lg bg-indigo-500 px-5 py-2 text-sm font-semibold text-white hover:bg-indigo-600 disabled:opacity-60">
            {saving ? "Saving…" : "Save"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
