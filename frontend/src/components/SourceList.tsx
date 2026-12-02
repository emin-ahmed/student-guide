import type { Source } from "@/lib/api";
import type { Messages } from "@/i18n";
import StatusBadge from "./StatusBadge";

const isHttp = (url: string) => /^https?:\/\//i.test(url);

export default function SourceList({ sources, messages }: { sources: Source[]; messages: Messages["sources"] }) {
  if (sources.length === 0) return null;
  return (
    <div className="mt-3 border-t border-gray-200 pt-2 text-sm">
      <h3 className="mb-1 font-semibold">{messages.heading}</h3>
      <ul className="space-y-1">
        {sources.map((s, i) => (
          <li key={`${s.url}-${i}`} className="flex flex-wrap items-center gap-2">
            {isHttp(s.url) ? (
              <a
                href={s.url}
                target="_blank"
                rel="noopener noreferrer"
                className="text-blue-700 underline"
              >
                {s.title}
              </a>
            ) : (
              <span>{s.title}</span>
            )}
            <StatusBadge status={s.status} verifiedOn={s.verified_on} messages={messages} />
          </li>
        ))}
      </ul>
    </div>
  );
}
