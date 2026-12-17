/**
 * The market features, in a browser.
 *
 * Covers the four gaps closed in migration 0017:
 *
 * - posting trust checks, cover-letter drafting from a posting, and reporting;
 * - tracker pipeline analytics with a stored, editable, downloadable cover letter;
 * - self-service employer registration and a posting that stays out of the public
 *   board until an administrator publishes it;
 * - the administrator's moderation surfaces (skipped without credentials, like
 *   the other administrator specs).
 *
 * The specs clean up what they create where the product allows it, but a few
 * records are intentionally left behind: a candidate can report a posting only
 * once, so the report test accepts either a fresh confirmation or the API's
 * duplicate-report guard on a re-run.
 */
import { expect, test } from "@playwright/test";
import { ADMIN, adminShellAvailable, signIn, waitForPageReady } from "./helpers";

function uniqueSuffix(): string {
  return `${Date.now()}-${Math.floor(Math.random() * 10_000)}`;
}

test.describe("posting trust, cover letter and reporting", () => {
  test("shows transparent checks, drafts a cover letter and accepts a report", async ({
    page,
  }) => {
    await page.goto("/jobs");
    await waitForPageReady(page);

    const firstJob = page.locator('a[href^="/jobs/"]').first();
    await expect(firstJob).toBeVisible({ timeout: 15_000 });
    const href = await firstJob.getAttribute("href");
    expect(href).toMatch(/^\/jobs\/\d+$/);
    await page.goto(href as string);
    await waitForPageReady(page);

    // Transparent posting checks: deterministic, per-field, no opaque score.
    await expect(page.getByText("Posting checks", { exact: true })).toBeVisible();
    await expect(page.getByText(/\d+ passed, \d+ warning/)).toBeVisible();
    await expect(
      page.getByText(/not a guarantee and not an opaque score/i),
    ).toBeVisible();

    // Draft a truth-bounded cover letter from the posting page.
    const draftButton = page.getByRole("button", {
      name: /draft cover letter|regenerate draft/i,
    });
    await draftButton.click();
    await expect(page.getByText(/Stored on your tracker entry/i).first()).toBeVisible({
      timeout: 15_000,
    });
    const preview = page.locator("pre").first();
    await expect(preview).toContainText("Dear");
    await expect(preview).toContainText("Hiring Team");

    // Flag the posting. Re-runs get the server's duplicate-report message.
    await page.getByRole("button", { name: /report this posting/i }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog.getByText("Report this posting", { exact: true })).toBeVisible();
    await dialog
      .getByLabel("Details (optional)")
      .fill(`E2E check ${uniqueSuffix()}: salary or link looks off.`);
    await dialog.getByRole("button", { name: /submit report/i }).click();

    const received = dialog.getByText(/Report received/i);
    const duplicate = dialog.getByText(/already reported this posting/i);
    await expect(received.or(duplicate)).toBeVisible({ timeout: 15_000 });
    if (await received.isVisible().catch(() => false)) {
      await dialog.getByRole("button", { name: "Close", exact: true }).first().click();
    } else {
      await dialog.getByRole("button", { name: "Cancel" }).click();
    }
    await expect(dialog).toBeHidden();
  });

  test("tracker analytics and stored cover-letter editing", async ({ page }) => {
    const title = `Market E2E Role ${uniqueSuffix()}`;
    const company = "E2E Hiring Co";

    await page.goto("/tracker");
    await waitForPageReady(page);

    // Pipeline analytics render before any entry exists, from real tracker rows.
    const analyticsHeading = page.getByRole("heading", { name: "Pipeline analytics" });
    await expect(analyticsHeading).toBeVisible();
    await expect(page.getByText("Tracked jobs", { exact: true })).toBeVisible();

    await page.getByLabel("Job title").fill(title);
    await page.getByLabel("Company", { exact: true }).fill(company);
    await page.getByRole("button", { name: /add to tracker/i }).click();

    const card = page
      .locator("div.rounded-xl")
      .filter({ has: page.getByText(title, { exact: true }) });
    await expect(card).toBeVisible({ timeout: 15_000 });
    await card.getByRole("button", { name: /^cover letter$/i }).click();

    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: /generate cover letter/i }).click();

    const textarea = dialog.locator("textarea");
    await expect(textarea).toHaveValue(/Dear .* Hiring Team/, { timeout: 15_000 });
    const original = await textarea.inputValue();
    await textarea.fill(`${original}\n\nEdited by the browser suite.`);
    await dialog.getByRole("button", { name: /save changes/i }).click();
    await expect(page.getByText("Cover letter saved")).toBeVisible({ timeout: 15_000 });

    // The stored version downloads through the authenticated file helper.
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      dialog.getByRole("button", { name: "Markdown" }).click(),
    ]);
    expect(download.suggestedFilename()).toMatch(/cover-letter\.md$/);

    await dialog.getByRole("button", { name: "Close", exact: true }).click();
    await expect(dialog).toBeHidden();
    await expect(card.getByText("Cover letter stored")).toBeVisible();

    // Remove the test row so repeat runs stay small.
    await card.getByRole("button", { name: /^remove$/i }).click();
    const confirm = page.getByRole("alertdialog");
    await expect(confirm).toBeVisible();
    await confirm.getByRole("button", { name: /remove from tracker/i }).click();
    await expect(card).toHaveCount(0, { timeout: 15_000 });
  });
});

test.describe("employer registration and review gate", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("an employer registers, submits a posting for review and cannot reach admin", async ({
    page,
  }) => {
    const suffix = uniqueSuffix();
    const email = `employer-${suffix}@example.com`;
    const password = "Str0ngPassw0rd";
    const title = `Platform Engineer ${suffix}`;

    await page.goto("/register");
    await page.getByLabel("Full name", { exact: true }).fill("E2E Employer");
    await page.getByLabel("Email", { exact: true }).fill(email);

    await page.locator("#account-type").click();
    await page
      .getByRole("option", { name: /employer — post jobs and manage applicants/i })
      .click();
    await expect(page.locator("#education")).toHaveCount(0);

    await page.locator("#password").fill(password);
    await page.locator("#confirmPassword").fill(password);
    await page.locator("#terms").click();
    await page.getByRole("button", { name: /^create account$/i }).click();

    await page.waitForURL(/\/employer$/, { timeout: 20_000 });
    await expect(
      page.getByRole("heading", { level: 1, name: /my job postings/i }),
    ).toBeVisible({ timeout: 20_000 });

    await page.goto("/employer/new");
    await waitForPageReady(page);
    await expect(
      page.getByRole("heading", { level: 1, name: /new job posting/i }),
    ).toBeVisible();

    await page.locator("#posting-title").fill(title);
    await page.locator("#posting-company").fill("E2E Employer Co");
    await page.locator("#posting-location").fill("Dhaka");
    await page
      .locator("#posting-description")
      .fill(
        "Build and operate the platform that serves candidates and employers. " +
          "This is a browser-suite test posting submitted for administrator review.",
      );
    await page.getByRole("button", { name: /submit posting for review/i }).click();

    await page.waitForURL(/\/employer\/postings\/\d+$/, { timeout: 20_000 });
    const postingId = Number(page.url().match(/\/employer\/postings\/(\d+)$/)?.[1]);
    expect(Number.isFinite(postingId)).toBe(true);

    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByText("Pending review", { exact: true }).first()).toBeVisible();
    await expect(page.getByText(/awaiting administrator review/i)).toBeVisible();

    // Pending submissions are not publicly visible.
    await page.goto(`/jobs/${postingId}`);
    await expect(page.getByText("Job not found").first()).toBeVisible({
      timeout: 15_000,
    });

    // An employer account is not an administrator.
    await page.goto("/admin");
    await expect(page).toHaveURL(/\/dashboard$/, { timeout: 15_000 });

    // Clean up the test posting.
    await page.goto(`/employer/postings/${postingId}`);
    await waitForPageReady(page);
    await page.getByRole("button", { name: /^delete posting$/i }).click();
    const confirm = page.getByRole("alertdialog");
    await expect(confirm).toBeVisible();
    await confirm.getByRole("button", { name: /^delete posting$/i }).click();
    await page.waitForURL(/\/employer$/, { timeout: 15_000 });
    await expect(page.getByText(title, { exact: true })).toHaveCount(0);
  });
});

test.describe("administrator moderation", () => {
  test.use({ storageState: { cookies: [], origins: [] } });

  test("the reports queue and review filters render", async ({ page }) => {
    test.skip(!adminShellAvailable(), "no administrator credentials were supplied");
    await signIn(page, ADMIN);

    await page.goto("/admin/reports");
    await waitForPageReady(page);
    await expect(
      page.getByRole("heading", { level: 1, name: /posting reports/i }),
    ).toBeVisible();
    await expect(page.getByLabel("Filter by status")).toBeVisible();

    await page.goto("/admin/postings");
    await waitForPageReady(page);
    await expect(
      page.getByRole("heading", { level: 1, name: /job postings/i }),
    ).toBeVisible();
    // The review filter is a dropdown, so its "Pending review" option is only
    // in the DOM once opened. Previously this asserted the text on the page,
    // which passed only while a pending posting happened to exist — the
    // employer spec cleans its posting up before this test runs.
    await page.getByLabel("Filter by posting status").click();
    await expect(
      page.getByRole("option", { name: "Pending review" }),
    ).toBeVisible();
    await page.keyboard.press("Escape");
  });
});
