"use client";

import { useState } from "react";
import Modal from "@/components/Modal";
import { ApiError } from "@/lib/api";

interface DeleteDepartmentDialogProps {
  name: string;
  // Deletes; if the server refuses, it throws and the reason stays in the window.
  onDelete: () => Promise<void>;
  onClose: () => void;
}

export default function DeleteDepartmentDialog(props: DeleteDepartmentDialogProps) {
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState("");

  async function confirmDelete() {
    setDeleting(true);
    setError("");
    try {
      await props.onDelete();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't delete. Check your connection and try again.");
      setDeleting(false);
    }
  }

  return (
    <Modal title={"Delete " + props.name + "?"} onClose={props.onClose}>
      <p className="text-sm text-gray-300">
        A department can only be deleted when no roles, open tasks, KPIs or workflow templates and steps are attached
        to it. You can undo this while you stay on this page.
      </p>
      {error ? <p className="mt-3 text-sm text-red-300">{error}</p> : null}
      <div className="mt-5 flex justify-end gap-3">
        <button type="button" onClick={props.onClose} className="rounded-lg border border-white/15 px-4 py-2 text-sm text-gray-300 hover:bg-white/5">
          Cancel
        </button>
        <button type="button" disabled={deleting} onClick={confirmDelete} className="rounded-lg bg-red-500 px-5 py-2 text-sm font-semibold text-white hover:bg-red-600 disabled:opacity-60">
          {deleting ? "Deleting…" : "Delete department"}
        </button>
      </div>
    </Modal>
  );
}
