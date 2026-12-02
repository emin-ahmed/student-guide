import { expect, test, type Page } from "@playwright/test";

const CORS = { "access-control-allow-origin": "*" };
const DISCLAIMER_FR =
  "Basé sur les résultats de 2023–2025. Le score de cette année dépend des choix des étudiants de cette année.";

function json(body: unknown, status = 200) {
  return { status, contentType: "application/json", headers: CORS, body: JSON.stringify(body) };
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
    score: 14.5,
    years_used: [2023, 2024, 2025],
    cutoff_min: 12,
    cutoff_max: 14,
    cutoff_status: "estimate",
    missing_grades: [],
    cutoffs: [
      { year: 2025, score: 14, status: "estimate", source_url: "https://example.org/c25", verified_on: "2025-06-01" },
      { year: 2024, score: 13, status: "official", source_url: "javascript:alert(1)", verified_on: "2024-07-02" },
    ],
    institution_contact: null,
    reason: "Votre moyenne dépasse les seuils récents.",
    ...over,
  };
}

async function setup(page: Page, opts: { orientation?: unknown; status?: number; required?: string[] } = {}) {
  await page.route("**/api/bac-series", (r) => r.fulfill(json(["C", "D"])));
  await page.route("**/api/required-grades**", (r) => r.fulfill(json(opts.required ?? ["moyenne", "math", "svt"])));
  const captured: { body?: Record<string, unknown> } = {};
  await page.route("**/api/orientation", (r) => {
    captured.body = r.request().postDataJSON();
    return r.fulfill(json(opts.orientation ?? { results: [], explanation_available: true, disclaimer: "" }, opts.status ?? 200));
  });
  return captured;
}

async function fillAndSubmit(page: Page, locale: "fr" | "ar" = "fr") {
  await page.goto(`/${locale}/orientation`);
  await page.getByRole("combobox").selectOption("D");
  await page.getByLabel(locale === "fr" ? "Moyenne générale" : "المعدل العام").fill("13,5");
  await page.getByRole("button", { name: locale === "fr" ? "Voir mes options" : "اعرض الخيارات" }).click();
}

test("form asks only required grades", async ({ page }) => {
  await setup(page);
  await page.goto("/fr/orientation");
  await page.getByRole("combobox").selectOption("D");
  await expect(page.locator("input[data-grade]")).toHaveCount(3);
  await expect(page.getByLabel("Moyenne générale")).toBeVisible();
  await expect(page.getByLabel("Mathématiques")).toBeVisible();
  await expect(page.getByLabel("Sciences naturelles")).toBeVisible();
});

test("results render bands, years and disclaimer", async ({ page }) => {
  const cap = await setup(page, {
    orientation: {
      results: [
        result({}),
        result({ code: "P2", name_fr: "Concours ENS", band: "eligible_to_apply", score: null, years_used: [], cutoff_min: null, cutoff_max: null, cutoff_status: null, cutoffs: [], reason: null }),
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
  await expect(likely.getByText("Votre score : 14.5 / 20 — résultats passés : 12–14")).toBeVisible();
  await expect(likely.getByText("2023–2025")).toBeVisible();
  const row25 = likely.locator('[data-cutoff-row="2025"]');
  await expect(row25.getByText("Estimation", { exact: true })).toBeVisible();
  await expect(row25.getByText("Vérifié le 2025-06-01")).toBeVisible();
  await expect(row25).toContainText("14 / 20");
  const row24 = likely.locator('[data-cutoff-row="2024"]');
  await expect(row24.getByText("Officiel", { exact: true })).toBeVisible();
  await expect(row24.getByText("Vérifié le 2024-07-02")).toBeVisible();
  await expect(row24).toContainText("13 / 20");
  await expect(likely.getByText("Votre moyenne dépasse les seuils récents.")).toBeVisible();
  const link = likely.getByRole("link", { name: "https://example.org/prog" });
  await expect(link).toHaveAttribute("target", "_blank");
  await expect(link).toHaveAttribute("rel", /noopener/);
  await expect(likely.locator('a[href^="javascript"]')).toHaveCount(0);
  const eligible = cards.nth(1);
  await expect(eligible.getByText("Éligible au concours / dossier")).toBeVisible();
  await expect(eligible.getByText(/Admission (probable|incertaine|peu probable)/)).toHaveCount(0);
  expect(cap.body).toMatchObject({ bac_series: "D", grades: { moyenne: "13,5" }, interests: "", lang: "fr" });
});

test("missing_grades card lists subjects", async ({ page }) => {
  await setup(page, {
    orientation: {
      results: [result({ band: "missing_grades", score: null, missing_grades: ["math", "pc"], years_used: [], cutoffs: [], cutoff_min: null, cutoff_max: null, cutoff_status: null, reason: null })],
      explanation_available: true,
      disclaimer: "",
    },
  });
  await fillAndSubmit(page);
  await expect(page.getByText("Notes manquantes : Mathématiques, Physique-chimie")).toBeVisible();
});

test("422 shows localized error under the field", async ({ page }) => {
  await setup(page, { status: 422, orientation: { detail: "Les notes doivent être des nombres entre 0 et 20." } });
  await fillAndSubmit(page);
  await expect(page.locator("fieldset [role=alert]")).toHaveText("Les notes doivent être des nombres entre 0 et 20.");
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
  await expect(page.getByText("لا يوجد تخصص يناسب شعبتك وعلاماتك في البيانات الحالية.")).toBeVisible();
});

test("arabic card uses arabic names and chip", async ({ page }) => {
  await setup(page, {
    orientation: { results: [result({ band: "borderline", cutoff_min: 13, cutoff_max: 13 })], explanation_available: true, disclaimer: "" },
  });
  await fillAndSubmit(page, "ar");
  const card = page.locator("[data-result-card]");
  await expect(card.getByText("الطب العام")).toBeVisible();
  await expect(card.getByText("كلية الطب")).toBeVisible();
  await expect(card.getByText("قبول غير مؤكد")).toBeVisible();
  await expect(card.getByText("نتيجتك: 14.5 / 20 — النتائج السابقة: 13")).toBeVisible();
});

test("network failure shows localized error", async ({ page }) => {
  await setup(page);
  await page.route("**/api/orientation", (r) => r.abort());
  await fillAndSubmit(page);
  await expect(page.locator("fieldset [role=alert]")).toContainText("Impossible de joindre le serveur");
});

test("stale required-grades response is dropped after switching series", async ({ page }) => {
  await page.route("**/api/bac-series", (r) => r.fulfill(json(["C", "D"])));
  await page.route("**/api/required-grades**", async (r) => {
    if (r.request().url().includes("bac_series=C")) {
      await new Promise((res) => setTimeout(res, 1500));
      return r.fulfill(json(["moyenne", "pc"]));
    }
    return r.fulfill(json(["moyenne", "math", "svt"]));
  });
  await page.goto("/fr/orientation");
  const select = page.getByRole("combobox");
  await select.selectOption("C");
  await select.selectOption("D");
  await expect(page.locator("input[data-grade]")).toHaveCount(3);
  await page.waitForTimeout(2000); // let C's late response arrive
  await expect(page.locator("input[data-grade]")).toHaveCount(3);
  await expect(page.getByLabel("Mathématiques")).toBeVisible();
  await expect(page.getByLabel("Physique-chimie")).toHaveCount(0);
});

test("emptied grade fields are not sent", async ({ page }) => {
  const cap = await setup(page);
  await page.goto("/fr/orientation");
  await page.getByRole("combobox").selectOption("D");
  await page.getByLabel("Moyenne générale").fill("12");
  await page.getByLabel("Mathématiques").fill("15");
  await page.getByLabel("Mathématiques").fill("");
  await page.getByRole("button", { name: "Voir mes options" }).click();
  await expect(page.getByText("Aucune formation")).toBeVisible();
  expect((cap.body as { grades: object }).grades).toEqual({ moyenne: "12" });
});
