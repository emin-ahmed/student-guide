"use client";

import { useEffect, useRef, useState } from "react";
import type { Locale, Messages } from "@/i18n";
import { api, ApiError, ApiTimeoutError, getSessionId, type OrientationResponse } from "@/lib/api";
import ResultCard, { seriesLabel } from "./ResultCard";

export default function OrientationForm({ locale, messages }: { locale: Locale; messages: Messages }) {
  const t = messages.orientation;
  const [seriesList, setSeriesList] = useState<string[] | null>(null); // null until loaded
  const [series, setSeries] = useState("");
  const [rank, setRank] = useState("");
  const [interests, setInterests] = useState("");
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [response, setResponse] = useState<OrientationResponse | null>(null);

  // Bumped on every input change and submit: a response is applied only if its id is still current.
  const submitId = useRef(0);

  useEffect(() => {
    api.bacSeries().then(setSeriesList).catch(() => setLoadError(true));
  }, []);

  function invalidate() {
    submitId.current++;
    setResponse(null);
    setError(null);
    setLoading(false);
  }

  function chooseSeries(code: string) {
    invalidate();
    setSeries(code);
  }

  function changeRank(value: string) {
    invalidate();
    setRank(value);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (loading || !series || rank.trim() === "") return;
    const id = ++submitId.current;
    setLoading(true);
    setError(null);
    try {
      const res = await api.orientation(getSessionId(), series, rank.trim(), interests.trim(), locale);
      if (submitId.current === id) setResponse(res);
    } catch (err) {
      if (submitId.current !== id) return;
      setResponse(null);
      setError(
        err instanceof ApiTimeoutError
          ? t.unavailable
          : err instanceof ApiError
            ? (err.detail ?? t.genericError)
            : t.networkError,
      );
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
            {(seriesList ?? []).map((s) => (
              <option key={s} value={s}>
                {seriesLabel(s, messages)}
              </option>
            ))}
          </select>
        </label>
        {loadError && (
          <p role="alert" className="text-sm text-gray-800">
            {t.loadError}
          </p>
        )}
        {seriesList?.length === 0 && (
          <p data-no-series className="text-sm text-gray-800">
            {t.noSeries}
          </p>
        )}
        <div className="flex flex-col gap-1">
          <label className="flex flex-col gap-1">
            <span className="font-medium">{t.rank}</span>
            <input
              data-rank
              type="text"
              inputMode="numeric"
              dir="ltr"
              value={rank}
              aria-describedby="rank-hint"
              onChange={(e) => changeRank(e.target.value)}
              className="w-32 rounded border border-gray-300 px-3 py-2"
            />
          </label>
          <p id="rank-hint" className="text-sm text-gray-600">
            {t.rankHint}
          </p>
          {error && (
            <p role="alert" className="rounded bg-amber-50 px-3 py-2 text-sm text-amber-900">
              {error}
            </p>
          )}
        </div>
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
          disabled={loading || !series || rank.trim() === ""}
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
