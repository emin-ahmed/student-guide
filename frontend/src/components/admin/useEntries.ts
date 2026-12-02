"use client";

import { useCallback, useEffect, useState } from "react";
import { useAdmin } from "@/components/admin/AdminShell";
import { adminApi, adminErrorMessage, isUnauthorized, type AdminRow, type TableId } from "@/lib/adminApi";

/** Loads rows for a table/status; a 401 invalidates the key. Rows can be replaced in place. */
export function useEntries(table: TableId, status: string) {
  const { adminKey, invalidate } = useAdmin();
  const [rows, setRows] = useState<AdminRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stale = false;
    setRows(null);
    setError(null);
    adminApi
      .entries(adminKey, table, status || undefined)
      .then((r) => !stale && setRows(r))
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
    (row: AdminRow) => setRows((rs) => rs && rs.map((r) => (r.id === row.id ? row : r))),
    [],
  );
  return { rows, error, replace };
}
