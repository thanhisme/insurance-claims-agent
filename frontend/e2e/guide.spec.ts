import { expect, test } from "@playwright/test";

test("the guide page opens without signing in and lists who can approve what", async ({ page }) => {
  await page.goto("/guide");
  await expect(page.getByRole("heading").first()).toBeVisible();
  await expect(page.getByText(/junior/i).first()).toBeVisible();
});
