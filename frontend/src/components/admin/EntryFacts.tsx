import type { AdminRow, TableId } from "@/lib/adminApi";

/** One fact to show the approver. `ar` fields render right-to-left; `list` splits on a separator. */
type Fact = { key: string; label: string; ar?: boolean; list?: string; unit?: string };

const NAMES: Fact[] = [
  { key: "name_fr", label: "Nom (FR)" },
  { key: "name_ar", label: "Nom (AR)", ar: true },
];

const FACTS: Record<TableId, Fact[]> = {
  institutions: [
    ...NAMES,
    { key: "city", label: "Ville" },
    { key: "website", label: "Site web" },
    { key: "contact_phone", label: "Téléphone" },
    { key: "contact_email", label: "E-mail" },
  ],
  programs: [
    ...NAMES,
    { key: "degree_level", label: "Niveau" },
    { key: "duration_years", label: "Durée", unit: "an(s)" },
    { key: "teaching_language", label: "Langue d'enseignement" },
    { key: "annual_fee_mru", label: "Frais annuels", unit: "MRU" },
    { key: "places", label: "Places" },
    { key: "description_fr", label: "Description (FR)" },
    { key: "description_ar", label: "Description (AR)", ar: true },
  ],
  admission_rules: [
    { key: "accepted_series", label: "Séries acceptées", list: ";" },
    { key: "selection_method", label: "Mode de sélection" },
    { key: "application_deadline", label: "Date limite" },
    { key: "exam_info_fr", label: "Concours / dossier (FR)" },
    { key: "exam_info_ar", label: "Concours / dossier (AR)", ar: true },
  ],
  cutoffs: [
    { key: "year", label: "Année" },
    { key: "bac_series", label: "Série" },
    { key: "first_admitted_rank", label: "Premier rang admis" },
    { key: "last_admitted_rank", label: "Dernier rang admis" },
    { key: "capacity", label: "Capacité" },
    { key: "is_full", label: "Complet" },
  ],
  procedures: [
    ...NAMES,
    { key: "steps_fr", label: "Étapes (FR)", list: "|" },
    { key: "steps_ar", label: "Étapes (AR)", ar: true, list: "|" },
    { key: "documents_fr", label: "Pièces (FR)", list: ";" },
    { key: "documents_ar", label: "Pièces (AR)", ar: true, list: ";" },
    { key: "deadline", label: "Date limite" },
    { key: "office_contact", label: "Bureau à contacter" },
  ],
  documents: [
    { key: "title", label: "Titre" },
    { key: "file", label: "Fichier" },
    { key: "language", label: "Langue" },
  ],
};

function display(fact: Fact, value: unknown): string | string[] | null {
  if (value === null || value === undefined || value === "") return null;
  if (typeof value === "boolean") return value ? "oui" : "non";
  if (fact.list && typeof value === "string") {
    const items = value.split(fact.list).map((s) => s.trim()).filter(Boolean);
    return items.length ? items : null;
  }
  return fact.unit ? `${value} ${fact.unit}` : String(value);
}

/** The row's facts, read-only, so the approver sees what they approve. Missing values show "—". */
export default function EntryFacts({ table, row }: { table: TableId; row: AdminRow }) {
  return (
    <dl data-facts className="grid grid-cols-[max-content_1fr] gap-x-3 gap-y-1 text-sm">
      {FACTS[table].map((fact) => {
        const value = display(fact, row[fact.key]);
        const dir = fact.ar ? "rtl" : undefined;
        const lang = fact.ar ? "ar" : undefined;
        return (
          <div key={fact.key} data-fact={fact.key} className="contents">
            <dt className="text-gray-600">{fact.label}</dt>
            <dd dir={dir} lang={lang} className={fact.ar ? "text-right" : undefined}>
              {value === null ? (
                <span className="text-gray-400">—</span>
              ) : Array.isArray(value) ? (
                <ol className={`list-decimal ${fact.ar ? "pr-5" : "pl-5"}`}>
                  {value.map((v, i) => (
                    <li key={i}>{v}</li>
                  ))}
                </ol>
              ) : (
                value
              )}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}
