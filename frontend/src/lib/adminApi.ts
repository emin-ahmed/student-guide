import { ApiError, request } from "@/lib/api";

export const TABLES = [
  { id: "institutions", label: "Établissements" },
  { id: "programs", label: "Formations" },
  { id: "admission_rules", label: "Règles d'admission" },
  { id: "cutoffs", label: "Seuils" },
  { id: "procedures", label: "Procédures" },
  { id: "documents", label: "Documents" },
] as const;
export type TableId = (typeof TABLES)[number]["id"];

export type AdminRow = {
  id: number;
  label: string;
  status: string;
  source_url: string | null;
  verified_on: string | null;
  basis: string | null;
  blocked_by: string[];
  last_admitted_rank?: number | null;
  first_admitted_rank?: number | null;
  capacity?: number | null;
  is_full?: boolean | null; // null = fill unknown (capacity not published)
  /** /entries returns every column of the table (names, fees, steps, series...). */
  [column: string]: unknown;
};

export type AdminPatch = {
  status?: "draft" | "official" | "estimate";
  basis?: string;
  source_url?: string;
  last_admitted_rank?: number;
  first_admitted_rank?: number | null;
  capacity?: number | null;
  is_full?: boolean;
};

const headers = (key: string) => ({ "X-Admin-Key": key });

export const adminApi = {
  entries: (key: string, table: TableId, status?: string) =>
    request<AdminRow[]>(
      `/api/admin/entries?table=${table}${status ? `&status=${status}` : ""}`,
      { headers: headers(key) },
    ),
  patch: (key: string, table: TableId, id: number, body: AdminPatch) =>
    request<AdminRow>(`/api/admin/${table}/${id}`, {
      method: "PATCH",
      headers: { ...headers(key), "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
};

const FR_DETAILS: Record<string, string> = {
  "An estimate needs a basis (where the figure comes from).":
    "Une estimation doit indiquer sa base (d'où vient le chiffre).",
  "An approved entry needs a source link (http or https).":
    "Une entrée approuvée doit avoir un lien source (http ou https).",
  "first_admitted_rank cannot be greater than last_admitted_rank":
    "Le premier rang admis ne peut pas dépasser le dernier rang admis.",
};

export function isUnauthorized(e: unknown): boolean {
  return e instanceof ApiError && e.status === 401;
}

export function adminErrorMessage(e: unknown): string {
  if (e instanceof ApiError) {
    return e.detail ? (FR_DETAILS[e.detail] ?? e.detail) : "Une erreur est survenue. Veuillez réessayer.";
  }
  return "Impossible de joindre le serveur. Veuillez réessayer.";
}

export function safeHttpUrl(url: string | null | undefined): string | null {
  const u = url?.trim();
  return u && /^https?:\/\//i.test(u) ? u : null;
}

export const STATUS_LABELS: Record<string, string> = {
  draft: "Brouillon",
  official: "Officiel",
  estimate: "Estimation",
};
