"use client";

import { useCallback, useEffect, useState } from "react";
import { useAdmin } from "@/components/admin/AdminShell";
import { adminApi, adminErrorMessage, isUnauthorized, type AdminRow, type TableId } from "@/lib/adminApi";

/** Loads rows for a table/status; a 401 invalidates the key. Rows can be replaced in place. */
export function useEntries(table: TableId, status: string) {
  const { adminKey, invalidate } = useAdmin();
  const [loaded, setLoaded] = useState<{ table: TableId; status: string; rows: AdminRow[] } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stale = false;
    setError(null);
    adminApi
      .entries(adminKey, table, status || undefined)
      .then((r) => !stale && setLoaded({ table, status, rows: r }))
      .catch((e) => {
        if (stale) return;
        if (isUnauthorized(e)) invalidate();
        else setError(adminErrorMessage(e));
      });
    return () => {
      stale = true;
    };
  }, [adminKey, table, status, invalidate]);

  const replace = useCallback(
    (row: AdminRow) =>
      setLoaded((l) => l && { ...l, rows: l.rows.map((r) => (r.id === row.id ? row : r)) }),
    [],
  );
  // Rows from a previous table/status are never shown for the current selection.
  const rows = loaded && loaded.table === table && loaded.status === status ? loaded.rows : null;
  return { rows, error, replace };
}
