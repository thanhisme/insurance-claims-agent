import { expect, test, type Page } from "@playwright/test";

const JUNIOR = "A01";
const OTHER_JUNIOR = "A04";
const MANAGER = "A03";
const RUN_CLAIM = "CL-1019"; // owned by the junior; the fake model's proposal for it is accepted
const OPEN_CLAIM = "CL-1007"; // owned by the junior; only read
const COLLEAGUE_CLAIM = "CL-1015"; // owned by the junior A01, so the other junior may not see it
const FRAUD_CLAIM = "CL-034";

/** Open the app, pick an account and open the assistant. */
async function signInAndOpenAssistant(page: Page, accountId: string) {
  await page.goto("/");
  await page.getByLabel("Signed in as").selectOption(accountId);
  await page.getByRole("button", { name: "Assistant", exact: true }).click();
}

/** Type a question and press Enter, as a person does. */
async function typeQuestion(page: Page, question: string) {
  await page.getByLabel("Question for the assistant").fill(question);
  await page.keyboard.press("Enter");
}

test("the assistant names the claim that has waited longest for approval, from the real queue", async ({ page }) => {
  await signInAndOpenAssistant(page, JUNIOR);
  await page.getByRole("row").filter({ hasText: RUN_CLAIM }).getByRole("button", { name: "Run agent" }).click();
  await expect(page.getByText("The proposal was sent.")).toBeVisible();
  await page.getByRole("button", { name: "Which claim has waited longest for approval?" }).click();
  await expect(page.getByText(new RegExp(`${RUN_CLAIM} has waited longest`))).toBeVisible();
});

test("a question typed and sent with Enter is answered, and the box empties", async ({ page }) => {
  await signInAndOpenAssistant(page, JUNIOR);
  await expect(page.getByRole("button", { name: "Send" })).toBeDisabled();
  await typeQuestion(page, `Summarize ${OPEN_CLAIM}`);
  await expect(page.getByText(new RegExp(`${OPEN_CLAIM} is \\w+, assigned to ${JUNIOR}`))).toBeVisible();
  await expect(page.getByLabel("Question for the assistant")).toHaveValue("");
});

test("with a claim open, the assistant knows which one 'this claim' means", async ({ page }) => {
  await signInAndOpenAssistant(page, JUNIOR);
  await page.getByRole("row").filter({ hasText: OPEN_CLAIM }).getByRole("button", { name: OPEN_CLAIM }).click();
  await expect(page.getByText(`Open claim: ${OPEN_CLAIM}`)).toBeVisible();
  await page.getByRole("button", { name: "Summarize this claim" }).click();
  await expect(page.getByText(new RegExp(`${OPEN_CLAIM} is \\w+, assigned to ${JUNIOR}`))).toBeVisible();
});

test("asked to filter, the assistant puts the matching claims on the page, and each opens its claim", async ({ page }) => {
  await signInAndOpenAssistant(page, MANAGER);
  await page.getByRole("button", { name: "Filter the claims flagged as fraud" }).click();
  await expect(page.getByText(/\d+ claims flagged as fraud are on the page/)).toBeVisible();
  const shown = page.locator("section.card").filter({ has: page.getByRole("heading", { name: /^Flagged as fraud/ }) });
  await expect(shown).toBeVisible();
  await shown.getByRole("button", { name: FRAUD_CLAIM }).click();
  await expect(page.getByText("Nothing can be paid.")).toBeVisible();
  await page.getByRole("button", { name: "Reports" }).click();
  await shown.getByRole("button", { name: "Clear" }).click();
  await expect(shown).toHaveCount(0);
});

test("asked about a claim of a colleague, the assistant is told nothing about it", async ({ page }) => {
  await signInAndOpenAssistant(page, OTHER_JUNIOR);
  await typeQuestion(page, `Summarize ${COLLEAGUE_CLAIM}`);
  await expect(page.getByText(/The tool said: BLOCKED/)).toBeVisible();
  await expect(page.getByText(/assigned to/)).toHaveCount(0);
});

test("a failed question shows a message in the chat and on the page, and the next question still works", async ({ page }) => {
  await signInAndOpenAssistant(page, JUNIOR);
  await page.route("**/copilot/ask", (route) =>
    route.fulfill({ status: 500, contentType: "application/json", body: JSON.stringify({ message: "The request failed (ModelOutage). Try again in a moment." }) }),
  );
  await typeQuestion(page, `Summarize ${OPEN_CLAIM}`);
  await expect(page.getByText("The question could not be answered.")).toBeVisible();
  await expect(page.getByText(/The request failed \(ModelOutage\)/)).toBeVisible();
  await page.unroute("**/copilot/ask");
  await typeQuestion(page, `Summarize ${OPEN_CLAIM}`);
  await expect(page.getByText(new RegExp(`${OPEN_CLAIM} is \\w+, assigned to`))).toBeVisible();
});

test("closing the assistant keeps the conversation, and switching account clears it", async ({ page }) => {
  await signInAndOpenAssistant(page, JUNIOR);
  await typeQuestion(page, `Summarize ${OPEN_CLAIM}`);
  await expect(page.getByText(new RegExp(`${OPEN_CLAIM} is \\w+`))).toBeVisible();
  await page.getByRole("button", { name: "Assistant", exact: true }).click();
  await expect(page.getByLabel("Question for the assistant")).toBeHidden();
  await page.getByRole("button", { name: "Assistant", exact: true }).click();
  await expect(page.getByText(`Summarize ${OPEN_CLAIM}`)).toBeVisible();
  await page.getByLabel("Signed in as").selectOption(OTHER_JUNIOR);
  await expect(page.getByText(`Summarize ${OPEN_CLAIM}`)).toHaveCount(0);
});
