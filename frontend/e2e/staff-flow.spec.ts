import { expect, test, type Page } from "@playwright/test";

const JUNIOR = "A01";
const OTHER_JUNIOR = "A04";
const MANAGER = "A03";
const APPROVE_CLAIM = "CL-1002"; // the fake model proposes 16,000,000 VND
const MODIFY_CLAIM = "CL-1003"; // proposes 5,000,000 VND
const REJECT_CLAIM = "CL-1001";
const LOST_PAYMENT_CLAIM = "CL-1012"; // the test server loses the connection at its first payment
const FRAUD_CLAIM = "CL-034"; // under fraud check in the sample data
const REASON_PLACEHOLDER = "reason for rejecting";

/** Open the app and pick an account, as the development picker offers. */
async function signInAs(page: Page, accountId: string) {
  await page.goto("/");
  await page.getByLabel("Signed in as").selectOption(accountId);
}

/** Show the claims of one status by pressing its card. */
async function showStatus(page: Page, label: string) {
  await page.getByRole("button", { name: new RegExp(`^${label} \\d+`) }).click();
}

/** The table row of a claim. */
function rowOf(page: Page, claimId: string) {
  return page.getByRole("row").filter({ hasText: claimId });
}

/** Let the agent handle a claim and open the tab that holds the decision. */
async function runAgentOn(page: Page, claimId: string) {
  await rowOf(page, claimId).getByRole("button", { name: "Run agent" }).click();
  await expect(page.getByText("The proposal was sent.")).toBeVisible();
  await page.getByRole("tab", { name: "Claim" }).click();
  await expect(page.getByText("Waiting for your decision")).toBeVisible();
}

test("a junior runs the agent on a claim and approves its proposal, and the claim is paid", async ({ page }) => {
  await signInAs(page, JUNIOR);
  await runAgentOn(page, APPROVE_CLAIM);
  await expect(page.locator("section.item", { hasText: "Waiting for your decision" })).toContainText("16,000,000 VND");
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await showStatus(page, "Paid");
  await expect(rowOf(page, APPROVE_CLAIM)).toContainText("16,000,000");
});

test("a junior changes the amount of a proposal, and the claim is paid the new amount", async ({ page }) => {
  await signInAs(page, JUNIOR);
  await runAgentOn(page, MODIFY_CLAIM);
  await page.getByPlaceholder("new amount").fill("4000000");
  await page.getByRole("button", { name: "Modify" }).click();
  await showStatus(page, "Paid");
  await expect(rowOf(page, MODIFY_CLAIM)).toContainText("4,000,000");
});

test("a junior rejects a proposal with a reason, and the claim is closed with nothing paid", async ({ page }) => {
  await signInAs(page, JUNIOR);
  await runAgentOn(page, REJECT_CLAIM);
  await page.getByPlaceholder(REASON_PLACEHOLDER).fill("The quote is too high");
  await page.getByRole("button", { name: "Reject", exact: true }).click();
  await showStatus(page, "Rejected");
  await expect(rowOf(page, REJECT_CLAIM)).toBeVisible();
  await showStatus(page, "Paid");
  await expect(rowOf(page, REJECT_CLAIM)).toHaveCount(0);
});

test("a manager rejects a claim under fraud check, which nobody can pay", async ({ page }) => {
  await signInAs(page, MANAGER);
  await showStatus(page, "Fraud check");
  await rowOf(page, FRAUD_CLAIM).getByRole("button", { name: FRAUD_CLAIM }).click();
  await expect(page.getByText("Nothing can be paid.")).toBeVisible();
  const reject = page.getByRole("button", { name: "Reject", exact: true });
  await expect(reject).toBeDisabled();
  await page.getByPlaceholder(REASON_PLACEHOLDER).fill("The story does not hold");
  await reject.click();
  await showStatus(page, "Rejected");
  await expect(rowOf(page, FRAUD_CLAIM)).toBeVisible();
});

test("a junior does not see the claims of a colleague, in any status", async ({ page }) => {
  await signInAs(page, OTHER_JUNIOR);
  for (const label of ["New", "Needs approval", "Paid", "Rejected"]) {
    await showStatus(page, label);
    await expect(rowOf(page, APPROVE_CLAIM)).toHaveCount(0);
  }
});

test("the history of a paid claim lists the decision and the payment", async ({ page }) => {
  await signInAs(page, JUNIOR);
  await showStatus(page, "Paid");
  await rowOf(page, APPROVE_CLAIM).getByRole("button", { name: APPROVE_CLAIM }).click();
  await page.getByRole("tab", { name: "History" }).click();
  await expect(page.getByText(/payment_issued|payment issued/i).first()).toBeVisible();
});

test("a payment that fails after the approval shows a message, and the claim can be paid by retrying", async ({ page }) => {
  await signInAs(page, JUNIOR);
  await runAgentOn(page, LOST_PAYMENT_CLAIM);
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(page.getByText(/The request failed \(ConnectionError\)/)).toBeVisible();
  await showStatus(page, "Awaiting payment");
  await rowOf(page, LOST_PAYMENT_CLAIM).click();
  await expect(page.getByText("Approved, not paid yet")).toBeVisible();
  await page.getByRole("button", { name: "Retry payment" }).click();
  await expect(page.getByText(/paid/).first()).toBeVisible();
  await showStatus(page, "Paid");
  await expect(rowOf(page, LOST_PAYMENT_CLAIM)).toBeVisible();
  await expect(page.getByText("Approved, not paid yet")).toHaveCount(0);
});
