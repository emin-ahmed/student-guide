import type { Messages } from "@/i18n";

type Props = {
  status: string;
  verifiedOn?: string | null;
  messages: Messages["sources"];
};

export default function StatusBadge({ status, verifiedOn, messages }: Props) {
  const official = status === "official";
  const label = official ? messages.official : messages.estimate;
  return (
    <span className="inline-flex items-center gap-1 text-xs">
      <span
        className={`rounded px-1.5 py-0.5 font-semibold ${
          official ? "bg-green-100 text-green-800" : "bg-orange-100 text-orange-800"
        }`}
      >
        {label}
      </span>
      {verifiedOn && (
        <span className="text-gray-600">
          {messages.verifiedOn} {verifiedOn}
        </span>
      )}
    </span>
  );
}
