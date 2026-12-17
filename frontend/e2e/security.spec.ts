/**
 * Security headers.
 *
 * `next.config.ts` sets a Content Security Policy and the baseline browser
 * headers for every route. The policy is only useful if it is actually served
 * and if it does not block the application's own scripts, so this checks both:
 * the response carries the headers, and the landing page hydrates without a
 * CSP violation in the console.
 */
import { expect, test } from "@playwright/test";

test("security headers are served and the landing page loads without CSP violations", async ({
  page,
  request,
}) => {
  const response = await request.get("/");
  expect(response.ok()).toBeTruthy();

  const headers = response.headers();
  const csp = headers["content-security-policy"] ?? "";
  expect(csp).toContain("default-src 'self'");
  expect(csp).toContain("connect-src 'self'");
  expect(csp).toContain("object-src 'none'");
  expect(csp).toContain("frame-ancestors 'none'");
  expect(headers["x-content-type-options"]).toBe("nosniff");
  expect(headers["x-frame-options"]).toBe("DENY");
  expect(headers["referrer-policy"]).toBe("strict-origin-when-cross-origin");
  expect(headers["permissions-policy"]).toContain("camera=()");

  const violations: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error" && /content security policy/i.test(message.text())) {
      violations.push(message.text());
    }
  });

  await page.goto("/");
  await expect(page.locator("h1").first()).toBeVisible();
  expect(violations).toEqual([]);
});
