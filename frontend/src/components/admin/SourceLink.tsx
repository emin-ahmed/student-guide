import { safeHttpUrl } from "@/lib/adminApi";

export default function SourceLink({ url }: { url: string | null }) {
  const href = safeHttpUrl(url);
  if (!href) return <span className="text-gray-500">{url ?? "Aucune source"}</span>;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="break-all text-blue-700 underline">
      Source
    </a>
  );
}
