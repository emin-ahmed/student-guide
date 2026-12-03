"use client";

import { useState } from "react";
import { useAdmin } from "@/components/admin/AdminShell";
import EntryFacts from "@/components/admin/EntryFacts";
import SourceLink from "@/components/admin/SourceLink";
import StatusPill from "@/components/admin/StatusPill";
import { useEntries } from "@/components/admin/useEntries";
import {
  adminApi,
  adminErrorMessage,
  isUnauthorized,
  TABLES,
  type AdminPatch,
  type AdminRow,
  type TableId,
} from "@/lib/adminApi";

const FILTERS = [
  { value: "draft", label: "Brouillons" },
  { value: "official", label: "Officiels" },
  { value: "estimate", label: "Estimations" },
  { value: "", label: "Tous" },
];

function EntryRow({ table, row, onChange }: { table: TableId; row: AdminRow; onChange: (r: AdminRow) => void }) {
  const { adminKey, invalidate } = useAdmin();
  const [sourceUrl, setSourceUrl] = useState(row.source_url ?? "");
  const [basis, setBasis] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [approved, setApproved] = useState(false);

  const sourceEdited = sourceUrl.trim() !== (row.source_url ?? "");
  const officialDisabled = busy || (row.status === "official" && !sourceEdited);
  const estimateDisabled =
    busy || !basis.trim() || (row.status === "estimate" && basis.trim() === (row.basis ?? "") && !sourceEdited);

  async function approve(status: "official" | "estimate") {
    const body: AdminPatch = { status };
    if (status === "estimate") body.basis = basis.trim();
    if (sourceEdited) body.source_url = sourceUrl.trim();
    setBusy(true);
    setError(null);
    try {
      const out = await adminApi.patch(adminKey, table, row.id, body);
      onChange(out);
      setSourceUrl(out.source_url ?? "");
      setBasis(out.basis ?? "");
      setApproved(true);
    } catch (e) {
      if (isUnauthorized(e)) invalidate();
      else setError(adminErrorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  const id = `${table}-${row.id}`;
  return (
    <li className="flex flex-col gap-2 rounded border p-3">
      <div className="flex flex-wrap items-center gap-3">
        <span className="font-semibold">{row.label}</span>
        <StatusPill status={row.status} />
        {approved && <span className="text-sm font-semibold text-green-800">Approuvé</span>}
        <SourceLink url={row.source_url} />
        {row.verified_on && <span className="text-sm text-gray-600">Vérifié le {row.verified_on}</span>}
      </div>
      <EntryFacts table={table} row={row} />
      {row.basis && <p className="text-sm">Base : {row.basis}</p>}
      {row.blocked_by.length > 0 && (
        <p className="text-sm text-amber-800">
          Masqué pour les étudiants tant que ces éléments ne sont pas approuvés : {row.blocked_by.join(", ")}
        </p>
      )}
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col text-sm" htmlFor={`${id}-src`}>
          Lien source
          <input
            id={`${id}-src`}
            value={sourceUrl}
            onChange={(e) => {
              setSourceUrl(e.target.value);
              setApproved(false);
            }}
            className="w-72 rounded border px-2 py-1"
          />
        </label>
        <label className="flex flex-col text-sm" htmlFor={`${id}-basis`}>
          Base de l&apos;estimation
          <input
            id={`${id}-basis`}
            value={basis}
            onChange={(e) => {
              setBasis(e.target.value);
              setApproved(false);
            }}
            className="w-72 rounded border px-2 py-1"
          />
        </label>
        <button
          type="button"
          disabled={officialDisabled}
          onClick={() => approve("official")}
          className="rounded bg-green-700 px-3 py-1.5 text-sm text-white disabled:opacity-50"
        >
          Approuver (officiel)
        </button>
        <button
          type="button"
          disabled={estimateDisabled}
          onClick={() => approve("estimate")}
          className="rounded bg-orange-600 px-3 py-1.5 text-sm text-white disabled:opacity-50"
        >
          Approuver (estimation)
        </button>
      </div>
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
    </li>
  );
}

export default function AdminPage() {
  const [table, setTable] = useState<TableId>("institutions");
  const [status, setStatus] = useState("draft");
  const { rows, error, replace } = useEntries(table, status);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap gap-4">
        <label className="flex flex-col text-sm">
          Table
          <select value={table} onChange={(e) => setTable(e.target.value as TableId)} className="rounded border px-2 py-1">
            {TABLES.map((t) => (
              <option key={t.id} value={t.id}>
                {t.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col text-sm">
          Statut
          <select value={status} onChange={(e) => setStatus(e.target.value)} className="rounded border px-2 py-1">
            {FILTERS.map((f) => (
              <option key={f.value} value={f.value}>
                {f.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
      {rows === null && !error && <p className="text-sm text-gray-600">Chargement…</p>}
      {rows?.length === 0 && <p className="text-sm text-gray-600">Aucune entrée.</p>}
      <ul className="flex flex-col gap-3">
        {rows?.map((r) => (
          <EntryRow key={`${table}-${r.id}`} table={table} row={r} onChange={replace} />
        ))}
      </ul>
    </div>
  );
}
