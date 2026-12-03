import type { Locale } from "@/i18n";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Source = {
  title: string;
  url: string;
  status: string;
  verified_on: string | null;
};
export type ChatResponse = { reply: string; sources: Source[] };

export type CutoffOut = {
  year: number;
  last_rank: number;
  first_rank: number | null;
  capacity: number | null;
  /** null = fill unknown: the ministry did not publish the capacity that year. */
  is_full: boolean | null;
  status: string;
  source_url: string | null;
  verified_on: string | null;
};

export type ResultOut = {
  code: string;
  institution_code: string;
  institution_name_fr: string;
  institution_name_ar: string | null;
  name_fr: string | null;
  name_ar: string | null;
  degree_level: string | null;
  duration_years: number | null;
  teaching_language: string | null;
  annual_fee_mru: number | null;
  places: number | null;
  description_fr: string | null;
  description_ar: string | null;
  program_source_url: string | null;
  verified_on: string | null;
  status: string;
  band: string;
  rank: number | null;
  years_used: number[];
  filled_years: number[];
  unfilled_years: number[];
  unknown_fill_years: number[];
  rank_best: number | null;
  rank_worst: number | null;
  cutoff_status: string | null;
  cutoffs: CutoffOut[];
  institution_contact: Record<string, unknown> | null;
  reason: string | null;
};

export type OrientationResponse = {
  results: ResultOut[];
  explanation_available: boolean;
  disclaimer: string;
};

/** HTTP error; `detail` is set only when the backend sent a string `detail` (already localized). */
export class ApiError extends Error {
  constructor(
    public status: number,
    public detail?: string,
  ) {
    super(detail ?? `HTTP ${status}`);
  }
}

/** No answer within REQUEST_TIMEOUT_MS: the caller shows the localized "service unavailable". */
export class ApiTimeoutError extends Error {
  constructor() {
    super("request timed out");
  }
}

/** A little above the backend's 60 s chat deadline (which answers 503 itself). */
export const REQUEST_TIMEOUT_MS = 70_000;

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const res = await fetch(`${API_URL}${path}`, { ...init, signal: controller.signal }); // TypeError on network failure
    return await readResponse<T>(res);
  } catch (err) {
    if (controller.signal.aborted) throw new ApiTimeoutError();
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

async function readResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail: string | undefined;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* keep generic message */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

function post<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export const api = {
  chat: (sessionId: string, message: string, lang: Locale) =>
    post<ChatResponse>("/api/chat", { session_id: sessionId, message, lang }),
  orientation: (
    sessionId: string,
    bacSeries: string,
    rank: string,
    interests: string,
    lang: Locale,
  ) =>
    post<OrientationResponse>("/api/orientation", {
      session_id: sessionId,
      bac_series: bacSeries,
      rank,
      interests,
      lang,
    }),
  bacSeries: () => request<string[]>("/api/bac-series"),
};

/** Stable per-tab session id (8..64 chars as the backend requires). */
let memoryId: string | null = null;

function newId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const bytes = new Uint8Array(16);
  if (typeof crypto !== "undefined" && typeof crypto.getRandomValues === "function") {
    crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
  }
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

export function getSessionId(): string {
  try {
    let id = sessionStorage.getItem("sessionId");
    if (!id) {
      id = newId();
      sessionStorage.setItem("sessionId", id);
    }
    return id;
  } catch {
    // sessionStorage unavailable: keep an id for the page lifetime
    return (memoryId ??= newId());
  }
}
