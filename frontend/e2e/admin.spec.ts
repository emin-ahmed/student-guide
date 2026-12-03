import { expect, test, type Page } from "@playwright/test";

const CORS = { "access-control-allow-origin": "*", "access-control-allow-headers": "*", "access-control-allow-methods": "*" };

type Row = Record<string, unknown>;

function row(over: Row = {}): Row {
  return {
    id: 1,
    label: "ESP",
    status: "draft",
    source_url: "https://example.org/esp",
    verified_on: null,
    basis: null,
    blocked_by: [],
    ...over,
  };
}

async function json(page: Page, pattern: string, handler: (req: { method: string; url: string; headers: Record<string, string>; body: unknown }) => { status: number; body: unknown }) {
  await page.route(pattern, (route) => {
    const r = route.request();
    if (r.method() === "OPTIONS") return route.fulfill({ status: 204, headers: CORS });
    const out = handler({ method: r.method(), url: r.url(), headers: r.headers(), body: r.postData() ? r.postDataJSON() : null });
    return route.fulfill({ status: out.status, contentType: "application/json", headers: CORS, body: JSON.stringify(out.body) });
  });
}

async function login(page: Page, path = "/admin") {
  await page.goto(path);
  await page.getByLabel("Clé d'administration").fill("secret");
  await page.getByRole("button", { name: "Entrer" }).click();
}

test("asks for key and lists drafts", async ({ page }) => {
  const seen: string[] = [];
  await json(page, "**/api/admin/entries**", (req) => {
    seen.push(`${req.url}|${req.headers["x-admin-key"]}`);
    return { status: 200, body: [row({ label: "ESP" }), row({ id: 2, label: "SupNum" })] };
  });
  await page.goto("/admin");
  await expect(page.locator("html[lang=fr]")).toHaveCount(1);
  await expect(page.getByLabel("Clé d'administration")).toBeVisible();
  await page.getByLabel("Clé d'administration").fill("secret");
  await page.getByRole("button", { name: "Entrer" }).click();
  await expect(page.getByText("SupNum")).toBeVisible();
  await expect(page.getByText("ESP", { exact: true })).toBeVisible();
  expect(seen[0]).toContain("table=institutions");
  expect(seen[0]).toContain("status=draft");
  expect(seen[0]).toContain("|secret");
  expect(await page.evaluate(() => sessionStorage.getItem("admin-key"))).toBe("secret");
  await page.getByRole("button", { name: "Se déconnecter" }).click();
  await expect(page.getByLabel("Clé d'administration")).toBeVisible();
  expect(await page.evaluate(() => sessionStorage.getItem("admin-key"))).toBeNull();
});

test("approve as estimate requires basis", async ({ page }) => {
  let patch: { url: string; body: unknown } | undefined;
  await json(page, "**/api/admin/**", (req) => {
    if (req.method === "PATCH") {
      patch = { url: req.url, body: req.body };
      return { status: 200, body: row({ status: "estimate", basis: "Circulaire 2024", verified_on: "2026-12-02" }) };
    }
    return { status: 200, body: [row()] };
  });
  await login(page);
  const estimate = page.getByRole("button", { name: "Approuver (estimation)" });
  await expect(estimate).toBeDisabled();
  await page.getByLabel("Base de l'estimation").fill("   ");
  await expect(estimate).toBeDisabled();
  await page.getByLabel("Base de l'estimation").fill("Circulaire 2024");
  await expect(estimate).toBeEnabled();
  await estimate.click();
  expect(patch?.url).toContain("/api/admin/institutions/1");
  expect(patch?.body).toMatchObject({ status: "estimate", basis: "Circulaire 2024" });
  await expect(page.getByText("Estimation", { exact: true })).toBeVisible();
  await expect(page.getByText("Vérifié le 2026-12-02")).toBeVisible();
});

test("approve as official sends status", async ({ page }) => {
  let body: unknown;
  await json(page, "**/api/admin/**", (req) => {
    if (req.method === "PATCH") {
      body = req.body;
      return { status: 200, body: row({ status: "official" }) };
    }
    return { status: 200, body: [row()] };
  });
  await login(page);
  await page.getByRole("button", { name: "Approuver (officiel)" }).click();
  await expect(page.getByText("Officiel", { exact: true })).toBeVisible();
  expect(body).toMatchObject({ status: "official" });
});

test("401 clears key and shows Clé invalide", async ({ page }) => {
  await json(page, "**/api/admin/**", () => ({ status: 401, body: { detail: "Invalid admin key" } }));
  await login(page);
  await expect(page.getByText("Clé invalide")).toBeVisible();
  await expect(page.getByLabel("Clé d'administration")).toBeVisible();
  expect(await page.evaluate(() => sessionStorage.getItem("admin-key"))).toBeNull();
});

test("backend 422 messages are shown in French", async ({ page }) => {
  let detail = "An estimate needs a basis (where the figure comes from).";
  await json(page, "**/api/admin/**", (req) =>
    req.method === "PATCH" ? { status: 422, body: { detail } } : { status: 200, body: [row()] },
  );
  await login(page);
  await page.getByLabel("Base de l'estimation").fill("x");
  await page.getByRole("button", { name: "Approuver (estimation)" }).click();
  await expect(page.locator("p[role=alert]")).toHaveText("Une estimation doit indiquer sa base (d'où vient le chiffre).");
  detail = "An approved entry needs a source link (http or https).";
  await page.getByRole("button", { name: "Approuver (officiel)" }).click();
  await expect(page.locator("p[role=alert]")).toHaveText("Une entrée approuvée doit avoir un lien source (http ou https).");
  detail = "Autre message";
  await page.getByRole("button", { name: "Approuver (officiel)" }).click();
  await expect(page.locator("p[role=alert]")).toHaveText("Autre message");
});

test("blocked_by message renders and unsafe source is not a link", async ({ page }) => {
  await json(page, "**/api/admin/**", () => ({
    status: 200,
    body: [row({ label: "P1", blocked_by: ["ESP", "SUPNUM"], source_url: "javascript:alert(1)" })],
  }));
  await login(page);
  await expect(
    page.getByText("Masqué pour les étudiants tant que ces éléments ne sont pas approuvés : ESP, SUPNUM"),
  ).toBeVisible();
  await expect(page.locator("a[href^='javascript']")).toHaveCount(0);
});

test("edit cutoff sends PATCH with only changed rank fields and status", async ({ page }) => {
  let patch: { url: string; body: unknown } | undefined;
  const cutoff = row({ id: 7, label: "ESP-INFO 2024 M", status: "estimate", basis: "Estimation", last_admitted_rank: 120, first_admitted_rank: 3, capacity: 40, is_full: true, year: 2024 });
  await json(page, "**/api/admin/**", (req) => {
    if (req.method === "PATCH") {
      patch = { url: req.url, body: req.body };
      return { status: 200, body: { ...cutoff, status: "official", last_admitted_rank: 125, first_admitted_rank: null, capacity: 40, is_full: false, verified_on: "2026-12-02" } };
    }
    return { status: 200, body: [cutoff] };
  });
  await login(page, "/admin/cutoffs");
  await expect(page.getByText("ESP-INFO 2024 M")).toBeVisible();
  await expect(page.getByLabel("Dernier rang admis")).toHaveValue("120");
  await expect(page.getByLabel("Premier rang admis")).toHaveValue("3");
  await expect(page.getByLabel("Capacité")).toHaveValue("40");
  await expect(page.getByLabel("Places remplies (complet)")).toHaveValue("true");
  await expect(page.getByLabel("Places remplies (complet)").locator("option")).toHaveText(["oui", "non"]);
  await page.getByLabel("Dernier rang admis").fill("abc");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.locator("p[role=alert]")).toHaveText("Dernier rang admis invalide (entier supérieur ou égal à 1).");
  await page.getByLabel("Dernier rang admis").fill("0");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.locator("p[role=alert]")).toContainText("invalide");
  expect(patch).toBeUndefined();
  await page.getByLabel("Dernier rang admis").fill("125");
  await page.getByLabel("Premier rang admis").fill("");
  await page.getByLabel("Places remplies (complet)").selectOption("false");
  await page.getByLabel("Statut").selectOption("official");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByText("Vérifié le 2026-12-02")).toBeVisible();
  expect(patch?.url).toContain("/api/admin/cutoffs/7");
  expect(patch?.body).toEqual({ status: "official", last_admitted_rank: 125, first_admitted_rank: null, is_full: false });
  expect(JSON.stringify(patch?.body)).not.toContain("score");
  await expect(page.getByLabel("Premier rang admis")).toHaveValue("");
  await expect(page.getByLabel("Places remplies (complet)")).toHaveValue("false");
});

test("unknown fill shows as inconnu and can be set to filled", async ({ page }) => {
  const bodies: unknown[] = [];
  const cutoff = row({ id: 11, label: "UNA-FST-MI 2025 SN", status: "draft", last_admitted_rank: 2444, first_admitted_rank: 503, capacity: null, is_full: null, basis: "capacité non publiée (0 dans la source) ; remplissage inconnu" });
  await json(page, "**/api/admin/**", (req) => {
    if (req.method === "PATCH") {
      bodies.push(req.body);
      const b = req.body as Row;
      return { status: 200, body: { ...cutoff, ...b } };
    }
    return { status: 200, body: [cutoff] };
  });
  await login(page, "/admin/cutoffs");
  const fill = page.getByLabel("Places remplies (complet)");
  await expect(fill).toHaveValue("unknown");
  await expect(fill.locator("option:checked")).toHaveText("inconnu (capacité non publiée)");
  await expect(page.getByLabel("Capacité", { exact: true })).toHaveValue("");
  // leaving it unknown sends no is_full
  await page.getByLabel("Base", { exact: true }).fill("vérifié");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect.poll(() => bodies.length).toBe(1);
  expect(bodies[0]).toEqual({ basis: "vérifié" });
  await fill.selectOption("true");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect.poll(() => bodies.length).toBe(2);
  expect(bodies[1]).toEqual({ is_full: true });
  await expect(fill).toHaveValue("true");
  await expect(fill.locator("option")).toHaveText(["oui", "non"]);
});

test("cutoff 422 for first rank above last rank is shown in French", async ({ page }) => {
  const cutoff = row({ id: 7, label: "X", last_admitted_rank: 100, first_admitted_rank: null, capacity: null, is_full: true });
  await json(page, "**/api/admin/**", (req) =>
    req.method === "PATCH"
      ? { status: 422, body: { detail: "first_admitted_rank cannot be greater than last_admitted_rank" } }
      : { status: 200, body: [cutoff] },
  );
  await login(page, "/admin/cutoffs");
  await page.getByLabel("Premier rang admis").fill("200");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.locator("p[role=alert]")).toHaveText("Le premier rang admis ne peut pas dépasser le dernier rang admis.");
});

test("nav links between admin pages", async ({ page }) => {
  await json(page, "**/api/admin/**", () => ({ status: 200, body: [] }));
  await login(page);
  await page.getByRole("link", { name: "Seuils" }).click();
  await expect(page).toHaveURL(/\/admin\/cutoffs$/);
});

test("cutoff with null optional ranks can change status without typing any rank", async ({ page }) => {
  let body: unknown;
  const cutoff = row({ id: 9, label: "X 2024 all", status: "draft", last_admitted_rank: 50, first_admitted_rank: null, capacity: null, is_full: false });
  await json(page, "**/api/admin/**", (req) => {
    if (req.method === "PATCH") {
      body = req.body;
      return { status: 200, body: { ...cutoff, status: "official" } };
    }
    return { status: 200, body: [cutoff] };
  });
  await login(page, "/admin/cutoffs");
  await page.getByLabel("Statut").selectOption("official");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByText("Officiel", { exact: true }).first()).toBeVisible();
  expect(body).toEqual({ status: "official" });
});

test("estimate cutoff with blank basis shows French error without API call", async ({ page }) => {
  let patched = false;
  await json(page, "**/api/admin/**", (req) => {
    if (req.method === "PATCH") patched = true;
    return { status: 200, body: [row({ id: 9, label: "X", last_admitted_rank: 10, first_admitted_rank: null, capacity: null, is_full: true })] };
  });
  await login(page, "/admin/cutoffs");
  await page.getByLabel("Statut").selectOption("estimate");
  await page.getByLabel("Base", { exact: true }).fill("   ");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.locator("p[role=alert]")).toHaveText("Une estimation doit indiquer sa base (d'où vient le chiffre).");
  expect(patched).toBe(false);
});

test("after approval the row is marked and buttons are disabled", async ({ page }) => {
  await json(page, "**/api/admin/**", (req) =>
    req.method === "PATCH"
      ? { status: 200, body: row({ status: "official", verified_on: "2026-12-02" }) }
      : { status: 200, body: [row()] },
  );
  await login(page);
  await page.getByRole("button", { name: "Approuver (officiel)" }).click();
  await expect(page.getByText("Approuvé", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Approuver (officiel)" })).toBeDisabled();
  await page.getByLabel("Base de l'estimation").fill("autre");
  await expect(page.getByRole("button", { name: "Approuver (estimation)" })).toBeEnabled();
});

test("switching tables never shows the previous table's rows", async ({ page }) => {
  await page.route("**/api/admin/entries**", async (route) => {
    const r = route.request();
    if (r.method() === "OPTIONS") return route.fulfill({ status: 204, headers: CORS });
    const programs = r.url().includes("table=programs");
    if (programs) await new Promise((res) => setTimeout(res, 1500));
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      headers: CORS,
      body: JSON.stringify([row({ label: programs ? "PROG-A" : "INST-A" })]),
    });
  });
  await login(page);
  await expect(page.getByText("INST-A")).toBeVisible();
  await page.getByLabel("Table").selectOption("programs");
  await expect(page.getByText("INST-A")).toHaveCount(0);
  await expect(page.getByText("PROG-A")).toBeVisible();
});

test("approver sees the facts of a program, in RTL for Arabic", async ({ page }) => {
  const program = row({
    id: 3, label: "SUPNUM-L-DSI", name_fr: "Licence DSI", name_ar: "إجازة تطوير الأنظمة", degree_level: "licence",
    duration_years: 3, teaching_language: "fr", annual_fee_mru: 15000, places: 60, description_fr: null, description_ar: null,
  });
  await json(page, "**/api/admin/entries**", (req) =>
    ({ status: 200, body: req.url.includes("table=programs") ? [program] : [] }));
  await login(page);
  await page.getByLabel("Table").selectOption("programs");
  const facts = page.locator("[data-facts]");
  await expect(facts.locator("[data-fact=name_fr] dd")).toHaveText("Licence DSI");
  const ar = facts.locator("[data-fact=name_ar] dd");
  await expect(ar).toHaveText("إجازة تطوير الأنظمة");
  await expect(ar).toHaveAttribute("dir", "rtl");
  await expect(facts.locator("[data-fact=annual_fee_mru] dd")).toHaveText("15000 MRU");
  await expect(facts.locator("[data-fact=places] dd")).toHaveText("60");
  await expect(facts.locator("[data-fact=duration_years] dd")).toHaveText("3 an(s)");
  await expect(facts.locator("[data-fact=degree_level] dd")).toHaveText("licence");
  await expect(facts.locator("[data-fact=teaching_language] dd")).toHaveText("fr");
  await expect(facts.locator("[data-fact=description_fr] dd")).toHaveText("—");
});

test("approver sees procedure steps, documents and deadline, and rule series and method", async ({ page }) => {
  const proc = row({
    id: 4, label: "UNA-INSCRIPTION", name_fr: "Inscription", name_ar: "التسجيل", steps_fr: "Créer un compte|Déposer le dossier",
    steps_ar: "إنشاء حساب|إيداع الملف", documents_fr: "Acte de naissance;Photo", documents_ar: "شهادة الميلاد;صورة",
    deadline: "2026-09-30", office_contact: "Scolarité",
  });
  const rule = row({ id: 5, label: "UNA-FST-MI", accepted_series: "M;SN", selection_method: "bac_ranking",
    application_deadline: null, exam_info_fr: null, exam_info_ar: null });
  await json(page, "**/api/admin/entries**", (req) => ({
    status: 200,
    body: req.url.includes("table=procedures") ? [proc] : req.url.includes("table=admission_rules") ? [rule] : [],
  }));
  await login(page);
  await page.getByLabel("Table").selectOption("procedures");
  const facts = page.locator("[data-facts]");
  await expect(facts.locator("[data-fact=steps_fr] li")).toHaveText(["Créer un compte", "Déposer le dossier"]);
  await expect(facts.locator("[data-fact=steps_ar] dd")).toHaveAttribute("dir", "rtl");
  await expect(facts.locator("[data-fact=steps_ar] li")).toHaveText(["إنشاء حساب", "إيداع الملف"]);
  await expect(facts.locator("[data-fact=documents_fr] li")).toHaveText(["Acte de naissance", "Photo"]);
  await expect(facts.locator("[data-fact=documents_ar] li")).toHaveText(["شهادة الميلاد", "صورة"]);
  await expect(facts.locator("[data-fact=deadline] dd")).toHaveText("2026-09-30");
  await page.getByLabel("Table").selectOption("admission_rules");
  await expect(facts.locator("[data-fact=accepted_series] li")).toHaveText(["M", "SN"]);
  await expect(facts.locator("[data-fact=selection_method] dd")).toHaveText("bac_ranking");
});
