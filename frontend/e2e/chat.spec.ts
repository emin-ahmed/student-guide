import { expect, test, type Page } from "@playwright/test";

const AR_BANNER = "نموذج أولي — ليست خدمة رسمية";
const FR_BANNER = "Prototype — ce n'est pas un service officiel";

async function mockChat(page: Page, status: number, body: unknown) {
  await page.route("**/api/chat", (route) =>
    route.fulfill({
      status,
      contentType: "application/json",
      headers: { "access-control-allow-origin": "*" },
      body: JSON.stringify(body),
    }),
  );
}

test("/ar has rtl and banner", async ({ page }) => {
  await page.goto("/ar");
  await expect(page.locator("html[dir=rtl][lang=ar]")).toHaveCount(1);
  await expect(page.getByText(AR_BANNER)).toBeVisible();
});

test("/fr has ltr and banner", async ({ page }) => {
  await page.goto("/fr");
  await expect(page.locator("html[dir=ltr][lang=fr]")).toHaveCount(1);
  await expect(page.getByText(FR_BANNER)).toBeVisible();
});

test("/ redirects to /ar and unknown locale is 404", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/ar$/);
  const res = await page.goto("/de");
  expect(res?.status()).toBe(404);
});

test("chat shows reply with sources and badges", async ({ page }) => {
  let request: { session_id: string; message: string; lang: string } | undefined;
  await page.route("**/api/chat", (route) => {
    request = route.request().postDataJSON();
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      headers: { "access-control-allow-origin": "*" },
      body: JSON.stringify({
        reply: "Ligne un\nLigne <b>deux</b>",
        sources: [
          { title: "Frais ENS", url: "https://example.org/frais", status: "estimate", verified_on: "2025-01-15" },
          { title: "Bad", url: "javascript:alert(1)", status: "official", verified_on: null },
        ],
      }),
    });
  });
  await page.goto("/fr");
  await page.getByRole("textbox").fill("Quels sont les frais ?");
  await page.getByRole("button", { name: "Envoyer" }).click();

  await expect(page.getByText("Ligne un")).toBeVisible();
  await expect(page.getByText("<b>deux</b>", { exact: false })).toBeVisible(); // escaped, not injected
  await expect(page.getByText("Estimation")).toBeVisible();
  await expect(page.getByText("Vérifié le 2025-01-15")).toBeVisible();
  const link = page.getByRole("link", { name: "Frais ENS" });
  await expect(link).toHaveAttribute("href", "https://example.org/frais");
  await expect(link).toHaveAttribute("target", "_blank");
  await expect(link).toHaveAttribute("rel", /noopener/);
  await expect(page.getByRole("link", { name: "Bad" })).toHaveCount(0);
  expect(request?.lang).toBe("fr");
  expect(request?.session_id.length).toBeGreaterThanOrEqual(8);
});

test("chat shows unavailable message on 503", async ({ page }) => {
  await mockChat(page, 503, { detail: "الخدمة غير متاحة مؤقتًا. حاول مرة أخرى بعد قليل." });
  await page.goto("/ar");
  await page.getByRole("textbox").fill("مرحبا");
  await page.getByRole("button", { name: "إرسال" }).click();
  await expect(page.locator("[data-chat-error]")).toHaveText("الخدمة غير متاحة مؤقتًا. حاول مرة أخرى بعد قليل.");
});

test("chat shows network error text when fetch fails", async ({ page }) => {
  await page.route("**/api/chat", (route) => route.abort());
  await page.goto("/fr");
  await page.getByRole("textbox").fill("Bonjour");
  await page.getByRole("button", { name: "Envoyer" }).click();
  await expect(page.locator("[data-chat-error]")).toContainText("Impossible de joindre le serveur");
});

test("locale switch keeps page", async ({ page }) => {
  await page.goto("/ar/orientation");
  await page.getByRole("link", { name: "Français" }).click();
  await expect(page).toHaveURL(/\/fr\/orientation$/);
  await expect(page.locator("html[dir=ltr][lang=fr]")).toHaveCount(1);
});
