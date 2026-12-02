"use client";

import { useState } from "react";
import { useAdmin } from "@/components/admin/AdminShell";
import SourceLink from "@/components/admin/SourceLink";
import StatusPill from "@/components/admin/StatusPill";
import { useEntries } from "@/components/admin/useEntries";
import { adminApi, adminErrorMessage, isUnauthorized, STATUS_LABELS, type AdminPatch, type AdminRow } from "@/lib/adminApi";

function parseScore(text: string): number | null {
  const t = text.trim().replace(",", ".");
  if (!/^\d+(\.\d+)?$/.test(t)) return null;
  const n = Number(t);
  return n >= 0 && n <= 20 ? n : null;
}

function CutoffRow({ row, onChange }: { row: AdminRow; onChange: (r: AdminRow) => void }) {
  const { adminKey, invalidate } = useAdmin();
  const [score, setScore] = useState(String(row.last_admitted_score ?? "").replace(".", ","));
  const [status, setStatus] = useState(row.status);
  const [basis, setBasis] = useState(row.basis ?? "");
  const [sourceUrl, setSourceUrl] = useState(row.source_url ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function save() {
    const body: AdminPatch = {};
    const originalScore = String(row.last_admitted_score ?? "").replace(".", ",");
    if (score.trim() !== originalScore) {
      const n = parseScore(score);
      if (n === null) {
        setError("Score invalide (nombre entre 0 et 20).");
        return;
      }
      body.last_admitted_score = n;
    }
    if (status !== row.status) body.status = status as AdminPatch["status"];
    const trimmedBasis = basis.trim();
    if (trimmedBasis !== (row.basis ?? "")) body.basis = trimmedBasis;
    if (sourceUrl.trim() !== (row.source_url ?? "")) body.source_url = sourceUrl.trim();
    if (status === "estimate" && !trimmedBasis) {
      setError("Une estimation doit indiquer sa base (d'où vient le chiffre).");
      return;
    }
    if (Object.keys(body).length === 0) {
      setError("Aucune modification.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const out = await adminApi.patch(adminKey, "cutoffs", row.id, body);
      onChange(out);
      setScore(String(out.last_admitted_score ?? "").replace(".", ","));
      setStatus(out.status);
      setBasis(out.basis ?? "");
      setSourceUrl(out.source_url ?? "");
    } catch (e) {
      if (isUnauthorized(e)) invalidate();
      else setError(adminErrorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  const id = `cutoff-${row.id}`;
  return (
    <li className="flex flex-col gap-2 rounded border p-3">
      <div className="flex flex-wrap items-center gap-3">
        <span className="font-semibold">{row.label}</span>
        <StatusPill status={row.status} />
        <SourceLink url={row.source_url} />
        {row.verified_on && <span className="text-sm text-gray-600">Vérifié le {row.verified_on}</span>}
      </div>
      {row.basis && <p className="text-sm">Base : {row.basis}</p>}
      {row.blocked_by.length > 0 && (
        <p className="text-sm text-amber-800">
          Masqué pour les étudiants tant que ces éléments ne sont pas approuvés : {row.blocked_by.join(", ")}
        </p>
      )}
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col text-sm" htmlFor={`${id}-score`}>
          Score
          <input
            id={`${id}-score`}
            inputMode="decimal"
            value={score}
            onChange={(e) => setScore(e.target.value)}
            className="w-24 rounded border px-2 py-1"
          />
        </label>
        <label className="flex flex-col text-sm" htmlFor={`${id}-status`}>
          Statut
          <select
            id={`${id}-status`}
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="rounded border px-2 py-1"
          >
            {Object.entries(STATUS_LABELS).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col text-sm" htmlFor={`${id}-basis`}>
          Base
          <input
            id={`${id}-basis`}
            value={basis}
            onChange={(e) => setBasis(e.target.value)}
            className="w-56 rounded border px-2 py-1"
          />
        </label>
        <label className="flex flex-col text-sm" htmlFor={`${id}-src`}>
          Lien source
          <input
            id={`${id}-src`}
            value={sourceUrl}
            onChange={(e) => setSourceUrl(e.target.value)}
            className="w-56 rounded border px-2 py-1"
          />
        </label>
        <button type="button" disabled={busy} onClick={save} className="rounded bg-gray-900 px-3 py-1.5 text-sm text-white disabled:opacity-50">
          Enregistrer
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

export default function CutoffsPage() {
  const { rows, error, replace } = useEntries("cutoffs", "");
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-bold">Seuils d&apos;admission</h1>
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
      {rows === null && !error && <p className="text-sm text-gray-600">Chargement…</p>}
      {rows?.length === 0 && <p className="text-sm text-gray-600">Aucune entrée.</p>}
      <ul className="flex flex-col gap-3">
        {rows?.map((r) => (
          <CutoffRow key={r.id} row={r} onChange={replace} />
        ))}
      </ul>
    </div>
  );
}
