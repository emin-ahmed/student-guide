"use client";

import { useState } from "react";
import { useAdmin } from "@/components/admin/AdminShell";
import SourceLink from "@/components/admin/SourceLink";
import StatusPill from "@/components/admin/StatusPill";
import { useEntries } from "@/components/admin/useEntries";
import { adminApi, adminErrorMessage, isUnauthorized, STATUS_LABELS, type AdminPatch, type AdminRow } from "@/lib/adminApi";

function parseInt1(text: string, min: number): number | null {
  const t = text.trim();
  if (!/^\d+$/.test(t)) return null;
  const n = Number(t);
  return Number.isSafeInteger(n) && n >= min ? n : null;
}

const str = (v: number | null | undefined) => (v === null || v === undefined ? "" : String(v));

/** is_full as a select value: null (fill unknown, capacity not published) is "unknown". */
type Fill = "true" | "false" | "unknown";
const fillOf = (v: boolean | null | undefined): Fill => (v === true ? "true" : v === false ? "false" : "unknown");

function CutoffRow({ row, onChange }: { row: AdminRow; onChange: (r: AdminRow) => void }) {
  const { adminKey, invalidate } = useAdmin();
  const [last, setLast] = useState(str(row.last_admitted_rank));
  const [first, setFirst] = useState(str(row.first_admitted_rank));
  const [capacity, setCapacity] = useState(str(row.capacity));
  const [fill, setFill] = useState<Fill>(fillOf(row.is_full));
  const [status, setStatus] = useState(row.status);
  const [basis, setBasis] = useState(row.basis ?? "");
  const [sourceUrl, setSourceUrl] = useState(row.source_url ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function save() {
    const body: AdminPatch = {};
    if (last.trim() !== str(row.last_admitted_rank)) {
      const n = parseInt1(last, 1);
      if (n === null) {
        setError("Dernier rang admis invalide (entier supérieur ou égal à 1).");
        return;
      }
      body.last_admitted_rank = n;
    }
    if (first.trim() !== str(row.first_admitted_rank)) {
      const n = first.trim() === "" ? null : parseInt1(first, 1);
      if (first.trim() !== "" && n === null) {
        setError("Premier rang admis invalide (entier supérieur ou égal à 1).");
        return;
      }
      body.first_admitted_rank = n; // null clears the value
    }
    if (capacity.trim() !== str(row.capacity)) {
      const n = capacity.trim() === "" ? null : parseInt1(capacity, 0);
      if (capacity.trim() !== "" && n === null) {
        setError("Capacité invalide (entier supérieur ou égal à 0).");
        return;
      }
      body.capacity = n;
    }
    // "unknown" is never sent: the API cannot reset is_full to unknown (null means "unchanged")
    if (fill !== fillOf(row.is_full) && fill !== "unknown") body.is_full = fill === "true";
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
      setLast(str(out.last_admitted_rank));
      setFirst(str(out.first_admitted_rank));
      setCapacity(str(out.capacity));
      setFill(fillOf(out.is_full));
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
        <label className="flex flex-col text-sm" htmlFor={`${id}-last`}>
          Dernier rang admis
          <input
            id={`${id}-last`}
            inputMode="numeric"
            value={last}
            onChange={(e) => setLast(e.target.value)}
            className="w-28 rounded border px-2 py-1"
          />
        </label>
        <label className="flex flex-col text-sm" htmlFor={`${id}-first`}>
          Premier rang admis
          <input
            id={`${id}-first`}
            inputMode="numeric"
            value={first}
            onChange={(e) => setFirst(e.target.value)}
            className="w-28 rounded border px-2 py-1"
          />
        </label>
        <label className="flex flex-col text-sm" htmlFor={`${id}-cap`}>
          Capacité
          <input
            id={`${id}-cap`}
            inputMode="numeric"
            value={capacity}
            onChange={(e) => setCapacity(e.target.value)}
            className="w-28 rounded border px-2 py-1"
          />
        </label>
        <label className="flex flex-col text-sm" htmlFor={`${id}-full`}>
          Places remplies (complet)
          <select
            id={`${id}-full`}
            value={fill}
            onChange={(e) => setFill(e.target.value as Fill)}
            className="rounded border px-2 py-1"
          >
            {fillOf(row.is_full) === "unknown" && <option value="unknown">inconnu (capacité non publiée)</option>}
            <option value="true">oui</option>
            <option value="false">non</option>
          </select>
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
      <h1 className="text-lg font-bold">Rangs d&apos;admission</h1>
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
