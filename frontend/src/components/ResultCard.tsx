import type { Locale, Messages } from "@/i18n";
import type { CutoffOut, ResultOut } from "@/lib/api";
import StatusBadge from "./StatusBadge";

const isHttp = (url: string | null): url is string => !!url && /^https?:\/\//i.test(url);

export function seriesLabel(code: string, messages: Messages): string {
  const labels = messages.orientation.seriesLabels as Record<string, string>;
  return labels[code] ?? code;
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

  const cls = TONE[band] ?? "bg-gray-100 text-gray-800";
  const chip = bands[band] ? (
    <p className={`inline-block rounded px-2 py-1 text-sm font-semibold ${cls}`}>{bands[band]}</p>
  ) : null;

  const hasRange = result.rank !== null && result.rank_best !== null && result.rank_worst !== null;
  const range =
    result.rank_best === result.rank_worst ? `${result.rank_best}` : `${result.rank_best}–${result.rank_worst}`;
  const cutoffRows = [...result.cutoffs].sort((a, b) => b.year - a.year);
  const programLink = isHttp(result.program_source_url) ? result.program_source_url : null;
  const rowText = (c: CutoffOut) =>
    (c.is_full === null ? t.unknownFill : c.is_full ? t.filled : t.unfilled)
      .replace("{year}", String(c.year))
      .replace("{last_rank}", String(c.last_rank));

  return (
    <li data-result-card data-band={band} className="rounded-lg border border-gray-200 bg-white p-4 shadow-sm">
      <h3 className="text-lg font-bold">{name}</h3>
      <p className="text-sm text-gray-700">{institution}</p>
      <div className="mt-2">{chip}</div>
      {hasRange && (
        <p className="mt-2 text-sm">
          {t.yourRank}
          {ar ? ": " : " : "}
          <bdi dir="ltr">{result.rank}</bdi> — {t.pastResults}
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
            <li
              key={c.year}
              data-cutoff-row={c.year}
              data-fill={c.is_full === null ? "unknown" : c.is_full ? "filled" : "unfilled"}
              className="flex flex-wrap items-center gap-2"
            >
              <span>{rowText(c)}</span>
              <StatusBadge status={c.status} verifiedOn={c.verified_on} messages={messages.sources} />
              {isHttp(c.source_url) && (
                <a href={c.source_url} target="_blank" rel="noopener noreferrer" className="break-all text-blue-700 underline">
                  {c.source_url}
                </a>
              )}
            </li>
          ))}
        </ul>
      )}
      {result.reason && (
        <p data-reason className="mt-2 text-sm text-gray-900">
          {result.reason}
        </p>
      )}
      {programLink && (
        <div className="mt-3 border-t border-gray-200 pt-2 text-sm">
          <h4 className="mb-1 font-semibold">{messages.sources.heading}</h4>
          <a href={programLink} target="_blank" rel="noopener noreferrer" className="break-all text-blue-700 underline">
            {programLink}
          </a>
        </div>
      )}
    </li>
  );
}
