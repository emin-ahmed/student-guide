"use client";

import Link from "next/link";
import { createContext, useCallback, useContext, useEffect, useState } from "react";

const STORAGE_KEY = "admin-key";

type AdminCtx = { adminKey: string; invalidate: () => void };
const Ctx = createContext<AdminCtx | null>(null);

export function useAdmin(): AdminCtx {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAdmin outside AdminShell");
  return ctx;
}

function store(key: string | null) {
  try {
    if (key) sessionStorage.setItem(STORAGE_KEY, key);
    else sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    /* sessionStorage unavailable: key lives in memory only */
  }
}

export default function AdminShell({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false);
  const [adminKey, setAdminKey] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [invalid, setInvalid] = useState(false);

  useEffect(() => {
    try {
      setAdminKey(sessionStorage.getItem(STORAGE_KEY));
    } catch {
      /* ignore */
    }
    setReady(true);
  }, []);

  const logout = useCallback(() => {
    store(null);
    setAdminKey(null);
  }, []);

  const invalidate = useCallback(() => {
    logout();
    setInvalid(true);
  }, [logout]);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const k = draft.trim();
    if (!k) return;
    store(k);
    setAdminKey(k);
    setInvalid(false);
    setDraft("");
  }

  return (
    <>
      <header className="border-b bg-gray-50">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-4 px-4 py-3">
          <div className="flex items-center gap-4">
            <span className="font-bold">Administration — prototype</span>
            {adminKey && (
              <nav className="flex gap-3 text-sm">
                <Link href="/admin" className="underline-offset-4 hover:underline">
                  Validation
                </Link>
                <Link href="/admin/cutoffs" className="underline-offset-4 hover:underline">
                  Seuils
                </Link>
              </nav>
            )}
          </div>
          {adminKey && (
            <button type="button" onClick={logout} className="rounded border px-2 py-1 text-sm">
              Se déconnecter
            </button>
          )}
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6">
        {!ready ? null : adminKey ? (
          <Ctx.Provider value={{ adminKey, invalidate }}>{children}</Ctx.Provider>
        ) : (
          <form onSubmit={submit} className="flex max-w-sm flex-col gap-3">
            <label htmlFor="admin-key" className="font-semibold">
              Clé d&apos;administration
            </label>
            <input
              id="admin-key"
              type="password"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              className="rounded border px-2 py-1"
              autoComplete="off"
            />
            {invalid && (
              <p role="alert" className="text-sm text-red-700">
                Clé invalide
              </p>
            )}
            <button type="submit" className="rounded bg-gray-900 px-3 py-1.5 text-white">
              Entrer
            </button>
          </form>
        )}
      </main>
    </>
  );
}
