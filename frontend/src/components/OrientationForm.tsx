"use client";

import { useEffect, useRef, useState } from "react";
import type { Locale, Messages } from "@/i18n";
import { api, ApiError, getSessionId, type OrientationResponse } from "@/lib/api";
import ResultCard, { subjectLabel } from "./ResultCard";

export default function OrientationForm({ locale, messages }: { locale: Locale; messages: Messages }) {
  const t = messages.orientation;
  const [seriesList, setSeriesList] = useState<string[]>([]);
  const [series, setSeries] = useState("");
  const [required, setRequired] = useState<string[]>([]);
  const [grades, setGrades] = useState<Record<string, string>>({});
  const [interests, setInterests] = useState("");
  const [loading, setLoading] = useState(false);
  const [loadingGrades, setLoadingGrades] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [response, setResponse] = useState<OrientationResponse | null>(null);

  const seriesRef = useRef("");
  const submitId = useRef(0);

  useEffect(() => {
    api.bacSeries().then(setSeriesList).catch(() => setLoadError(true));
  }, []);

  async function chooseSeries(code: string) {
    seriesRef.current = code;
    submitId.current++;
    setSeries(code);
    setGrades({});
    setRequired([]);
    setResponse(null);
    setError(null);
    setLoadError(false);
    if (!code) return;
    setLoadingGrades(true);
    try {
      const keys = await api.requiredGrades(code);
      if (seriesRef.current !== code) return; // stale response
      setRequired([...keys].sort((a, b) => Number(b === "moyenne") - Number(a === "moyenne")));
    } catch {
      if (seriesRef.current === code) setLoadError(true);
    } finally {
      if (seriesRef.current === code) setLoadingGrades(false);
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (loading || !series) return;
    const id = ++submitId.current;
    const sent = Object.fromEntries(Object.entries(grades).filter(([, v]) => v.trim() !== ""));
    setLoading(true);
    setError(null);
    try {
      const res = await api.orientation(getSessionId(), series, sent, interests.trim(), locale);
      if (submitId.current === id) setResponse(res);
    } catch (err) {
      if (submitId.current !== id) return;
      setResponse(null);
      setError(err instanceof ApiError ? (err.detail ?? t.genericError) : t.networkError);
    } finally {
      if (submitId.current === id) setLoading(false);
    }
  }

  return (
    <section className="flex flex-col gap-5">
      <h1 className="text-xl font-bold">{t.heading}</h1>
      <form onSubmit={submit} className="flex flex-col gap-4">
        <label className="flex flex-col gap-1">
          <span className="font-medium">{t.series}</span>
          <select
            value={series}
            disabled={loading}
            onChange={(e) => chooseSeries(e.target.value)}
            className="rounded border border-gray-300 px-3 py-2"
          >
            <option value="">{t.seriesPlaceholder}</option>
            {seriesList.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
        {loadingGrades && <p className="text-sm text-gray-500">{t.loadingGrades}</p>}
        {loadError && (
          <p role="alert" className="text-sm text-gray-800">
            {t.loadError}
          </p>
        )}
        {required.length > 0 && (
          <fieldset className="flex flex-col gap-3">
            <legend className="mb-1 font-medium">{t.gradesHeading}</legend>
            {required.map((key) => (
              <label key={key} className="flex items-center justify-between gap-3">
                <span>{subjectLabel(key, messages)}</span>
                <input
                  data-grade={key}
                  type="text"
                  inputMode="decimal"
                  dir="ltr"
                  value={grades[key] ?? ""}
                  onChange={(e) => setGrades((g) => ({ ...g, [key]: e.target.value }))}
                  className="w-24 rounded border border-gray-300 px-3 py-2"
                />
              </label>
            ))}
            {error && (
              <p role="alert" className="rounded bg-amber-50 px-3 py-2 text-sm text-amber-900">
                {error}
              </p>
            )}
          </fieldset>
        )}
        <label className="flex flex-col gap-1">
          <span className="font-medium">{t.interests}</span>
          <input
            value={interests}
            onChange={(e) => setInterests(e.target.value)}
            maxLength={500}
            placeholder={t.interestsPlaceholder}
            className="rounded border border-gray-300 px-3 py-2"
          />
        </label>
        <button
          type="submit"
          disabled={loading || !series || required.length === 0}
          className="self-start rounded bg-blue-600 px-4 py-2 text-white disabled:opacity-50"
        >
          {t.submit}
        </button>
      </form>
      <div className="flex flex-col gap-3" aria-live="polite">
        {loading && <p className="text-sm text-gray-500">{t.loading}</p>}
        {response && (
          <>
            {response.disclaimer && (
              <p className="rounded border border-gray-200 bg-gray-50 px-3 py-2 text-sm text-gray-800">
                {response.disclaimer}
              </p>
            )}
            {response.results.length === 0 ? (
              <p>{t.empty}</p>
            ) : (
              <ul className="flex flex-col gap-3">
                {response.results.map((r) => (
                  <ResultCard key={r.code} result={r} locale={locale} messages={messages} />
                ))}
              </ul>
            )}
          </>
        )}
      </div>
    </section>
  );
}
