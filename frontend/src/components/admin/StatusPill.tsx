import { STATUS_LABELS } from "@/lib/adminApi";

const COLORS: Record<string, string> = {
  draft: "bg-gray-200 text-gray-800",
  official: "bg-green-100 text-green-800",
  estimate: "bg-orange-100 text-orange-800",
};

export default function StatusPill({ status }: { status: string }) {
  return (
    <span className={`rounded px-1.5 py-0.5 text-xs font-semibold ${COLORS[status] ?? COLORS.draft}`}>
      {STATUS_LABELS[status] ?? status}
    </span>
  );
}
