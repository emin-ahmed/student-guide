import type { Locale, Messages } from "@/i18n";
import type { ResultOut } from "@/lib/api";
import StatusBadge from "./StatusBadge";

const isHttp = (url: string | null): url is string => !!url && /^https?:\/\//i.test(url);

export function subjectLabel(key: string, messages: Messages): string {
  const subjects = messages.orientation.subjects as Record<string, string>;
  return subjects[key] ?? key;
}

function formatYears(years: number[]): string {
  const ys = [...years].sort((a, b) => a - b);
  const contiguous = ys.every((y, i) => i === 0 || y === ys[i - 1] + 1);
  return ys.length > 1 && contiguous ? `${ys[0]}–${ys[ys.length - 1]}` : ys.join(", ");
}

const TONE: Record<string, string> = {
  likely: "bg-green-100 text-green-900",
  borderline: "bg-amber-100 text-amber-900",
  unlikely: "bg-gray-200 text-gray-800",
};

export default function ResultCard({ result, locale, messages }: { result: ResultOut; locale: Locale; messages: Messages }) {
  const t = messages.orientation;
  const bands = t.bands as Record<string, string>;
  const ar = locale === "ar";
  const name = (ar ? result.name_ar : result.name_fr) ?? result.name_fr ?? result.name_ar ?? result.code;
  const institution = (ar ? result.institution_name_ar : result.institution_name_fr) ?? result.institution_name_fr;
  const band = result.band;

  let chip: React.ReactNode = null;
  if (band === "missing_grades") {
    chip = (
      <p className="rounded bg-gray-100 px-2 py-1 text-sm font-medium text-gray-800">
        {bands.missing_grades}
        {ar ? ": " : " : "}
        {result.missing_grades.map((k) => subjectLabel(k, messages)).join(ar ? "، " : ", ")}
      </p>
    );
  } else if (bands[band]) {
    const cls = TONE[band] ?? "bg-gray-100 text-gray-800";
    chip = <p className={`inline-block rounded px-2 py-1 text-sm font-semibold ${cls}`}>{bands[band]}</p>;
  }

  const hasCutoffs = result.score !== null && result.cutoff_min !== null && result.cutoff_max !== null;
  const range =
    result.cutoff_min === result.cutoff_max ? `${result.cutoff_min}` : `${result.cutoff_min}–${result.cutoff_max}`;
  const cutoffRows = [...result.cutoffs].sort((a, b) => b.year - a.year);
  const links = [
    ...(isHttp(result.program_source_url) ? [result.program_source_url] : []),
    ...result.cutoffs.map((c) => c.source_url).filter(isHttp),
  ].filter((u, i, all) => all.indexOf(u) === i);

  return (
    <li data-result-card data-band={band} className="rounded-lg border border-gray-200 bg-white p-4 shadow-sm">
      <h3 className="text-lg font-bold">{name}</h3>
      <p className="text-sm text-gray-700">{institution}</p>
      <div className="mt-2">{chip}</div>
      {hasCutoffs && (
        <p className="mt-2 text-sm">
          {t.yourScore}
          {ar ? ": " : " : "}
          <bdi dir="ltr">{result.score} / 20</bdi> — {t.pastResults}
          {ar ? ": " : " : "}
          <bdi dir="ltr">{range}</bdi>
        </p>
      )}
      {result.years_used.length > 0 && (
        <p className="text-sm text-gray-700">
          {t.yearsUsed}
          {ar ? ": " : " : "}
          <bdi dir="ltr">{formatYears(result.years_used)}</bdi>
        </p>
      )}
      {cutoffRows.length > 0 && (
        <ul className="mt-2 space-y-1 text-sm">
          {cutoffRows.map((c) => (
            <li key={c.year} data-cutoff-row={c.year} className="flex flex-wrap items-center gap-2">
              <bdi dir="ltr" className="font-medium">
                {c.year}
              </bdi>
              <bdi dir="ltr">{c.score} / 20</bdi>
              <StatusBadge status={c.status} verifiedOn={c.verified_on} messages={messages.sources} />
            </li>
          ))}
        </ul>
      )}
      {result.reason && (
        <p data-reason className="mt-2 text-sm text-gray-900">
          {result.reason}
        </p>
      )}
      {links.length > 0 && (
        <div className="mt-3 border-t border-gray-200 pt-2 text-sm">
          <h4 className="mb-1 font-semibold">{messages.sources.heading}</h4>
          <ul className="space-y-1">
            {links.map((u) => (
              <li key={u} className="break-all">
                <a href={u} target="_blank" rel="noopener noreferrer" className="text-blue-700 underline">
                  {u}
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}
    </li>
  );
}
