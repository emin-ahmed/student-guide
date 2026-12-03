"use client";

import { useEffect, useRef, useState } from "react";
import type { Locale, Messages } from "@/i18n";
import { api, ApiError, ApiTimeoutError, getSessionId, type Source } from "@/lib/api";
import SourceList from "./SourceList";

type Turn = { role: "user" | "assistant"; text: string; sources?: Source[]; error?: boolean };

export default function ChatWindow({ locale, messages }: { locale: Locale; messages: Messages }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const t = messages.chat;

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "end" });
  }, [turns, loading]);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    const message = input.trim();
    if (!message || loading) return;
    const sessionId = getSessionId();
    setTurns((prev) => [...prev, { role: "user", text: message }]);
    setLoading(true);
    try {
      const res = await api.chat(sessionId, message, locale);
      setInput("");
      setTurns((prev) => [...prev, { role: "assistant", text: res.reply, sources: res.sources }]);
    } catch (err) {
      const text =
        err instanceof ApiTimeoutError
          ? t.unavailable
          : err instanceof ApiError
            ? (err.detail ?? t.genericError)
            : t.networkError;
      setTurns((prev) => [...prev, { role: "assistant", text, error: true }]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">{t.heading}</h1>
      <div className="flex min-h-64 flex-col gap-3" aria-live="polite">
        {turns.map((turn, i) => (
          <div
            key={i}
            data-role={turn.role}
            data-chat-error={turn.error ? "" : undefined}
            role={turn.error ? "alert" : undefined}
            className={`max-w-[85%] rounded-lg px-3 py-2 ${
              turn.role === "user"
                ? "self-start bg-blue-600 text-white"
                : turn.error
                  ? "self-end bg-red-50 text-red-800"
                  : "self-end bg-gray-100 text-gray-900"
            }`}
          >
            <p className="whitespace-pre-wrap">{turn.text}</p>
            {turn.sources && <SourceList sources={turn.sources} messages={messages.sources} />}
          </div>
        ))}
        {loading && <p className="text-sm text-gray-500">{t.loading}</p>}
        <div ref={endRef} />
      </div>
      <form onSubmit={send} className="flex gap-2">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={t.placeholder}
          maxLength={2000}
          aria-label={t.placeholder}
          className="min-w-0 flex-1 rounded border border-gray-300 px-3 py-2"
        />
        <button
          type="submit"
          disabled={loading || !input.trim()}
          className="rounded bg-blue-600 px-4 py-2 text-white disabled:opacity-50"
        >
          {t.send}
        </button>
      </form>
    </section>
  );
}
