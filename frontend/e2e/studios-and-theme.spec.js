const { test, expect } = require("./fixtures");

const theme = (page) => page.evaluate(() => ({
  attr: document.documentElement.getAttribute("data-theme"),
  darkClass: document.documentElement.classList.contains("dark"),
  stored: window.localStorage.getItem("writewise.theme"),
}));

const pressed = (page, name) => page.getByRole("button", { name }).getAttribute("aria-pressed");

test("Writing Studio is the default workspace and the first option", async ({ page }) => {
  await page.goto("/");
  const options = page.getByRole("group", { name: "Workspace" }).getByRole("button");
  await expect(options).toHaveText(["Writing Studio", "Conversation Studio"]);
  await expect(page.getByRole("button", { name: "Writing Studio" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("button", { name: "Conversation Studio" })).toHaveAttribute("aria-pressed", "false");
  await expect(page.getByTestId("studio-panel-writing")).toBeVisible();
  await expect(page.getByTestId("studio-panel-conversation")).toBeHidden();
});

test("a refresh returns to Writing Studio and nothing about the studio is stored", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("studio-conversation").click();
  await page.getByTestId("cs-intent-input").fill("Synthetic text that must not survive a reload.");
  await page.reload();
  expect(await pressed(page, "Writing Studio")).toBe("true");
  await page.getByTestId("studio-conversation").click();
  await expect(page.getByTestId("cs-intent-input")).toHaveValue("");
  const stored = await page.evaluate(() => Object.keys(window.localStorage));
  expect(stored.filter((key) => key !== "writewise.theme" && key !== "writewise.profile")).toEqual([]);
});

test("studio switch works from the keyboard, in visual order, and is linked to its panels", async ({ page }) => {
  await page.goto("/");
  const writing = page.getByRole("button", { name: "Writing Studio" });
  const conversation = page.getByRole("button", { name: "Conversation Studio" });
  await expect(conversation).toHaveAttribute("aria-controls", "studio-panel-conversation");
  await writing.focus();
  await page.keyboard.press("Tab");
  await expect(conversation).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(conversation).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("studio-panel-conversation")).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("radio", { name: "Light theme" })).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Shift+Tab");
  await expect(writing).toBeFocused();
  await page.keyboard.press("Space");
  await expect(page.getByTestId("studio-panel-writing")).toBeVisible();
});

test("both studios keep their text and the active studio across switching, theme and resizing", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("main-input").fill("A draft paragraph to improve.");
  await page.getByTestId("studio-conversation").click();
  await page.getByTestId("cs-intent-input").fill("Ask for a Monday extension.");
  await page.getByTestId("theme-dark").click();
  await page.setViewportSize({ width: 390, height: 800 });
  await page.getByTestId("theme-system").click();
  await page.setViewportSize({ width: 1440, height: 900 });
  expect(await pressed(page, "Conversation Studio")).toBe("true");
  await expect(page.getByTestId("cs-intent-input")).toHaveValue("Ask for a Monday extension.");
  await page.getByTestId("studio-writing").click();
  await expect(page.getByTestId("main-input")).toHaveValue("A draft paragraph to improve.");
});

test("Light is the first-time default and nothing is stored until a choice is made", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");
  expect(await theme(page)).toEqual({ attr: "light", darkClass: false, stored: null });
  await expect(page.getByTestId("theme-light")).toHaveAttribute("aria-checked", "true");
});

test("Dark and Light selections apply and persist across reloads", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("radio", { name: "Dark theme" }).click();
  expect(await theme(page)).toEqual({ attr: "dark", darkClass: true, stored: "dark" });
  await page.reload();
  expect(await theme(page)).toEqual({ attr: "dark", darkClass: true, stored: "dark" });
  await expect(page.getByTestId("theme-dark")).toHaveAttribute("aria-checked", "true");
  await page.getByRole("radio", { name: "Light theme" }).click();
  await page.reload();
  expect(await theme(page)).toEqual({ attr: "light", darkClass: false, stored: "light" });
});

test("System follows the operating system, live and after reload", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/");
  await page.getByRole("radio", { name: "Match system theme" }).click();
  expect(await theme(page)).toEqual({ attr: "light", darkClass: false, stored: "system" });
  await page.emulateMedia({ colorScheme: "dark" });
  await expect.poll(async () => (await theme(page)).attr).toBe("dark");
  await page.reload();
  expect(await theme(page)).toEqual({ attr: "dark", darkClass: true, stored: "system" });
  await page.emulateMedia({ colorScheme: "light" });
  await expect.poll(async () => (await theme(page)).attr).toBe("light");
});

test("theme selector is a keyboard radio group", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("radio", { name: "Light theme" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("radio", { name: "Dark theme" })).toBeFocused();
  await expect(page.getByRole("radio", { name: "Dark theme" })).toHaveAttribute("aria-checked", "true");
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByRole("radio", { name: "Light theme" })).toHaveAttribute("aria-checked", "true");
});

test("keyboard focus is visible on header controls in both themes, also on phones", async ({ page }) => {
  for (const width of [1440, 375]) {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/");
    for (const choice of ["light", "dark"]) {
      await page.getByTestId(`theme-${choice}`).click();
      await page.getByRole("button", { name: "Writing Studio" }).focus();
      for (const step of ["Tab", "Tab"]) {
        await page.keyboard.press(step);
        const outline = await page.evaluate(() => {
          const style = getComputedStyle(document.activeElement);
          return { style: style.outlineStyle, width: parseFloat(style.outlineWidth) };
        });
        expect(outline.style).not.toBe("none");
        expect(outline.width).toBeGreaterThanOrEqual(2);
      }
    }
  }
});
