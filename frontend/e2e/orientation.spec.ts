import { expect, test, type Page } from "@playwright/test";

const CORS = { "access-control-allow-origin": "*" };
const DISCLAIMER_FR =
  "Basé sur les résultats de 2023–2025. Le seuil de cette année dépend des choix des étudiants de cette année.";
const DISCLAIMER_AR = "استنادًا إلى نتائج 2023–2025. تعتمد عتبة هذا العام على اختيارات طلاب هذا العام.";

function json(body: unknown, status = 200) {
  return { status, contentType: "application/json", headers: CORS, body: JSON.stringify(body) };
}

function cutoff(over: Record<string, unknown>) {
  return { year: 2025, last_rank: 120, first_rank: 3, capacity: 40, is_full: true, status: "estimate", source_url: "https://example.org/c25", verified_on: "2025-06-01", ...over };
}

function result(over: Record<string, unknown>) {
  return {
    code: "P1",
    institution_code: "I1",
    institution_name_fr: "Faculté de Médecine",
    institution_name_ar: "كلية الطب",
    name_fr: "Médecine générale",
    name_ar: "الطب العام",
    degree_level: null,
    duration_years: null,
    teaching_language: null,
    annual_fee_mru: null,
    places: null,
    description_fr: null,
    description_ar: null,
    program_source_url: "https://example.org/prog",
    verified_on: "2025-01-10",
    status: "official",
    band: "likely",
    rank: 100,
    years_used: [2023, 2024, 2025],
    filled_years: [2025, 2024],
    unfilled_years: [2023],
    unknown_fill_years: [],
    rank_best: 110,
    rank_worst: 120,
    cutoff_status: "estimate",
    cutoffs: [
      cutoff({}),
      cutoff({ year: 2024, last_rank: 110, status: "official", source_url: "javascript:alert(1)", verified_on: "2024-07-02" }),
      cutoff({ year: 2023, last_rank: 90, is_full: false, status: "official", source_url: "https://example.org/c23", verified_on: "2023-07-02" }),
    ],
    institution_contact: null,
    reason: "Votre rang est meilleur que les derniers admis récents.",
    ...over,
  };
}

async function setup(page: Page, opts: { orientation?: unknown; status?: number } = {}) {
  await page.route("**/api/bac-series", (r) => r.fulfill(json(["M", "SN", "LA"])));
  let requiredGradesCalled = false;
  await page.route("**/api/required-grades**", (r) => {
    requiredGradesCalled = true;
    return r.fulfill(json([]));
  });
  const captured: { body?: Record<string, unknown>; requiredGradesCalled: () => boolean } = {
    requiredGradesCalled: () => requiredGradesCalled,
  };
  await page.route("**/api/orientation", (r) => {
    captured.body = r.request().postDataJSON();
    return r.fulfill(json(opts.orientation ?? { results: [], explanation_available: true, disclaimer: "" }, opts.status ?? 200));
  });
  return captured;
}

async function fillAndSubmit(page: Page, locale: "fr" | "ar" = "fr", rank = "150") {
  await page.goto(`/${locale}/orientation`);
  await page.getByRole("combobox").selectOption("M");
  await page.locator("input[data-rank]").fill(rank);
  await page.getByRole("button", { name: locale === "fr" ? "Voir mes options" : "اعرض الخيارات" }).click();
}

test("form has series (with labels), rank and hint, and no grade inputs", async ({ page }) => {
  const cap = await setup(page);
  await page.goto("/fr/orientation");
  const select = page.getByRole("combobox");
  await expect(select.locator("option")).toHaveText(["Choisir une série", "Mathématiques", "Sciences naturelles", "Langues"]);
  await select.selectOption("SN");
  await expect(page.locator("input[data-rank]")).toBeVisible();
  await expect(page.getByText("Votre rang dans votre série, tel qu'affiché sur la plateforme d'orientation du ministère.")).toBeVisible();
  await expect(page.locator("input[data-grade]")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Voir mes options" })).toBeDisabled();
  expect(cap.requiredGradesCalled()).toBe(false);
});

test("arabic form is RTL with arabic hint and labels", async ({ page }) => {
  await setup(page);
  await page.goto("/ar/orientation");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(page.getByText("رتبتك في شعبتك كما تظهر في منصة التوجيه التابعة للوزارة.")).toBeVisible();
  await expect(page.getByRole("combobox").locator("option")).toHaveText(["اختر الشعبة", "الرياضيات", "العلوم الطبيعية", "اللغات"]);
});

test("results render bands, per-year rows and disclaimer", async ({ page }) => {
  const cap = await setup(page, {
    orientation: {
      results: [
        result({}),
        result({ code: "P2", name_fr: "Concours ENS", band: "eligible_to_apply", rank: null, years_used: [], filled_years: [], unfilled_years: [], rank_best: null, rank_worst: null, cutoff_status: null, cutoffs: [], reason: null }),
      ],
      explanation_available: true,
      disclaimer: DISCLAIMER_FR,
    },
  });
  await fillAndSubmit(page);
  await expect(page.getByText(DISCLAIMER_FR)).toBeVisible();
  const cards = page.locator("[data-result-card]");
  await expect(cards).toHaveCount(2);
  const likely = cards.nth(0);
  await expect(likely.getByText("Médecine générale")).toBeVisible();
  await expect(likely.getByText("Faculté de Médecine")).toBeVisible();
  await expect(likely.getByText("Admission probable")).toBeVisible();
  await expect(likely.getByText("Votre rang : 100 — derniers admis : 110–120")).toBeVisible();
  await expect(likely.locator("[data-cutoff-row]")).toHaveCount(3);
  const row25 = likely.locator('[data-cutoff-row="2025"]');
  await expect(row25).toContainText("2025 : dernier admis au rang 120 (complet)");
  await expect(row25.getByText("Estimation", { exact: true })).toBeVisible();
  await expect(row25.getByText("Vérifié le 2025-06-01")).toBeVisible();
  await expect(row25.getByRole("link", { name: "https://example.org/c25" })).toHaveAttribute("rel", /noopener/);
  const row24 = likely.locator('[data-cutoff-row="2024"]');
  await expect(row24.getByText("Officiel", { exact: true })).toBeVisible();
  await expect(row24.getByText("Vérifié le 2024-07-02")).toBeVisible();
  await expect(row24.getByRole("link")).toHaveCount(0); // unsafe url is not a link
  const row23 = likely.locator('[data-cutoff-row="2023"]');
  await expect(row23).toContainText("2023 : places non remplies — tous les candidats de la série admis");
  await expect(row23.getByRole("link", { name: "https://example.org/c23" })).toBeVisible();
  await expect(likely.getByText("Votre rang est meilleur que les derniers admis récents.")).toBeVisible();
  await expect(likely.getByRole("link", { name: "https://example.org/prog" })).toHaveAttribute("target", "_blank");
  await expect(likely.locator('a[href^="javascript"]')).toHaveCount(0);
  const eligible = cards.nth(1);
  await expect(eligible.getByText("Éligible au concours / dossier")).toBeVisible();
  await expect(eligible.getByText(/Admission (probable|incertaine|peu probable)/)).toHaveCount(0);
  expect(cap.body).toEqual({ session_id: expect.any(String), bac_series: "M", rank: "150", interests: "", lang: "fr" });
});

test("arabic disclaimer renders", async ({ page }) => {
  await setup(page, {
    orientation: { results: [result({})], explanation_available: true, disclaimer: DISCLAIMER_AR },
  });
  await fillAndSubmit(page, "ar");
  await expect(page.getByText(DISCLAIMER_AR)).toBeVisible();
});

test("eligible_no_history band label", async ({ page }) => {
  await setup(page, {
    orientation: { results: [result({ band: "eligible_no_history", rank: 5, cutoffs: [], years_used: [], rank_best: null, rank_worst: null, reason: null })], explanation_available: true, disclaimer: "" },
  });
  await fillAndSubmit(page);
  await expect(page.getByText("Pas de résultats passés")).toBeVisible();
});

test("invalid rank shows the localized 422 detail under the field", async ({ page }) => {
  await setup(page, { status: 422, orientation: { detail: "Le rang doit être un nombre entier supérieur ou égal à 1." } });
  await fillAndSubmit(page, "fr", "abc");
  await expect(page.locator("p[role=alert]")).toHaveText("Le rang doit être un nombre entier supérieur ou égal à 1.");
  await expect(page.locator("[data-result-card]")).toHaveCount(0);
});

test("results without explanation still render", async ({ page }) => {
  await setup(page, {
    orientation: { results: [result({ reason: null }), result({ code: "P3", reason: null })], explanation_available: false, disclaimer: DISCLAIMER_FR },
  });
  await fillAndSubmit(page);
  await expect(page.locator("[data-result-card]")).toHaveCount(2);
  await expect(page.locator("[data-reason]")).toHaveCount(0);
});

test("empty results show localized empty state (ar)", async ({ page }) => {
  await setup(page);
  await fillAndSubmit(page, "ar");
  await expect(page.getByText("لا يوجد تخصص يناسب شعبتك في البيانات الحالية.")).toBeVisible();
});

test("arabic card uses arabic names, chip and year rows in RTL", async ({ page }) => {
  await setup(page, {
    orientation: { results: [result({ band: "borderline", rank_best: 130, rank_worst: 130 })], explanation_available: true, disclaimer: "" },
  });
  await fillAndSubmit(page, "ar");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  const card = page.locator("[data-result-card]");
  await expect(card.getByText("الطب العام")).toBeVisible();
  await expect(card.getByText("كلية الطب")).toBeVisible();
  await expect(card.getByText("قبول غير مؤكد")).toBeVisible();
  await expect(card.getByText("رتبتك: 100 — آخر المقبولين: 130")).toBeVisible();
  await expect(card.locator('[data-cutoff-row="2025"]')).toContainText("2025: آخر مقبول في الرتبة 120 (مكتمل)");
  await expect(card.locator('[data-cutoff-row="2023"]')).toContainText("2023: لم تكتمل المقاعد — قُبل جميع مترشحي الشعبة");
});

// Spec amendment 2026-12-03b (R19): a year whose capacity was not published has is_full null.
function unknownFillResult() {
  return result({
    band: "borderline",
    rank: 3000,
    years_used: [2025, 2026],
    filled_years: [],
    unfilled_years: [2026],
    unknown_fill_years: [2025],
    rank_best: 2444,
    rank_worst: null,
    cutoff_status: "draft",
    cutoffs: [
      cutoff({ year: 2025, first_rank: 503, last_rank: 2444, capacity: null, is_full: null, status: "draft", source_url: "https://etudiants-mesrs.app/affectations-stats", verified_on: "2026-12-03" }),
      cutoff({ year: 2026, first_rank: 400, last_rank: 3251, capacity: 300, is_full: false, status: "draft", source_url: "https://etudiants-mesrs.app/affectations-stats", verified_on: "2026-12-03" }),
    ],
  });
}

test("unknown-fill year row (fr)", async ({ page }) => {
  await setup(page, { orientation: { results: [unknownFillResult()], explanation_available: true, disclaimer: "" } });
  await fillAndSubmit(page);
  const card = page.locator("[data-result-card]");
  const row25 = card.locator('[data-cutoff-row="2025"]');
  await expect(row25).toHaveAttribute("data-fill", "unknown");
  await expect(row25).toContainText("2025 : dernier admis au rang 2444 (remplissage non publié)");
  await expect(row25).not.toContainText("complet");
  await expect(card.locator('[data-cutoff-row="2026"]')).toContainText("2026 : places non remplies — tous les candidats de la série admis");
  await expect(card.getByText("Admission incertaine")).toBeVisible();
});

test("unknown-fill year row (ar)", async ({ page }) => {
  await setup(page, { orientation: { results: [unknownFillResult()], explanation_available: true, disclaimer: "" } });
  await fillAndSubmit(page, "ar");
  const card = page.locator("[data-result-card]");
  const row25 = card.locator('[data-cutoff-row="2025"]');
  await expect(row25).toHaveAttribute("data-fill", "unknown");
  await expect(row25).toContainText("2025: آخر مقبول في الرتبة 2444 (لم يُنشر اكتمال المقاعد)");
  await expect(row25).not.toContainText("(مكتمل)");
  await expect(card.locator('[data-cutoff-row="2026"]')).toContainText("2026: لم تكتمل المقاعد — قُبل جميع مترشحي الشعبة");
});

test("network failure shows localized error", async ({ page }) => {
  await setup(page);
  await page.route("**/api/orientation", (r) => r.abort());
  await fillAndSubmit(page);
  await expect(page.locator("p[role=alert]")).toContainText("Impossible de joindre le serveur");
});

test("stale response is dropped after changing series or rank", async ({ page }) => {
  await page.route("**/api/bac-series", (r) => r.fulfill(json(["M", "SN"])));
  await page.route("**/api/orientation", async (r) => {
    await new Promise((res) => setTimeout(res, 1200));
    return r.fulfill(json({ results: [result({})], explanation_available: true, disclaimer: "" }));
  });
  await page.goto("/fr/orientation");
  await page.getByRole("combobox").selectOption("M");
  await page.locator("input[data-rank]").fill("150");
  await page.getByRole("button", { name: "Voir mes options" }).click();
  await page.locator("input[data-rank]").fill("151");
  await page.waitForTimeout(1800);
  await expect(page.locator("[data-result-card]")).toHaveCount(0);
});

for (const [locale, line] of [
  ["fr", "Aucune donnée d'orientation validée pour le moment."],
  ["ar", "لا توجد بيانات توجيه معتمدة حاليًا."],
] as const) {
  test(`no approved series shows a localized line instead of an empty list (${locale})`, async ({ page }) => {
    await page.route("**/api/bac-series", (r) => r.fulfill(json([])));
    await page.goto(`/${locale}/orientation`);
    await expect(page.locator("[data-no-series]")).toHaveText(line);
    await expect(page.getByRole("combobox").locator("option")).toHaveCount(1); // the placeholder only
  });
}

test("series list loaded shows no empty-data line", async ({ page }) => {
  await setup(page);
  await page.goto("/fr/orientation");
  await expect(page.getByRole("combobox").locator("option")).toHaveCount(4);
  await expect(page.locator("[data-no-series]")).toHaveCount(0);
});

test("orientation request without answer in 70 s shows unavailable (fr)", async ({ page }) => {
  await page.clock.install();
  await page.route("**/api/bac-series", (r) => r.fulfill(json(["M", "SN"])));
  await page.route("**/api/orientation", () => {}); // never answers
  await fillAndSubmit(page);
  await page.clock.fastForward(71_000);
  await expect(page.locator("p[role=alert]")).toHaveText(
    "Le service est momentanément indisponible. Réessayez dans quelques instants.",
  );
});
