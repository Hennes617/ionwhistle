import { chromium } from "playwright";
import { spawn } from "node:child_process";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { once } from "node:events";
import { join } from "node:path";
import assert from "node:assert/strict";
import { setTimeout as delay } from "node:timers/promises";
const temp = await mkdtemp(join(tmpdir(), "ionwhistle-"));
const server = spawn(
  "python",
  [
    "-m",
    "uvicorn",
    "app:factory",
    "--factory",
    "--host",
    "127.0.0.1",
    "--port",
    "0",
    "--no-access-log",
  ],
  {
    env: {
      ...process.env,
      STATION_DB: join(temp, "station.db"),
      STATION_PASSWORD: "",
    },
  },
);
let browser, url;
server.stderr.on("data", (data) => {
  const m = data.toString().match(/http:\/\/127\.0\.0\.1:\d+/);
  if (m) url = m[0];
  else process.stderr.write(data);
});
try {
  for (let i = 0; i < 200 && !url; i++) await delay(100);
  assert(url);
  browser = await chromium.launch(
    process.env.CHROME ? { channel: "chrome" } : {},
  );
  for (const width of [1440, 820, 390]) {
    const page = await browser.newPage({
        viewport: { width, height: 900 },
        colorScheme: width === 820 ? "light" : "dark",
      }),
      errors = [];
    page.setDefaultTimeout(15000);
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("response", (r) => {
      if (r.status() >= 400) errors.push(r.url() + " " + r.status());
    });
    await page.goto(url);
    if (width === 1440) {
      await page.getByText("Try demo").click();
      await page.waitForSelector("canvas");
      await page.locator("nav button").last().click();
      await page.getByText("Restart setup").click();
      await page.locator("select").first().selectOption("de");
      for (let i = 0; i < 7; i++)
        await page.getByRole("button", { name: "Weiter" }).click();
      await page.getByText("Beobachtung starten").click();
      await page.getByText("Synthetische Demo").waitFor();
    }
    await page.waitForSelector("canvas");
    for (const i of [0, 1, 2, 3, 4, 5]) {
      await page.locator("nav button").nth(i).click();
      await delay(320);
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
        "overflow " + width + " " + i,
      );
      if (i === 1) {
        await page.getByTitle("Anzeige pausieren").click();
        await page.getByTitle("Fortsetzen").click();
      }
      if (i === 2) {
        await page.locator("tbody button").first().click();
        await page.locator("textarea").fill("Perseid test");
        await page.locator("[name=review]").selectOption("Possible Meteor");
        await page.getByText("Bewertung speichern").click();
        await page.locator("dialog").waitFor({ state: "hidden" });
        const exportResult = await page.request.get(
          url + "/api/v1/events?format=json",
        );
        assert(
          (await exportResult.json()).some(
            (e) => e.notes === "Perseid test" && e.review === "Possible Meteor",
          ),
        );
      }
      if (i === 5) {
        await page.getByPlaceholder("Profilname").fill("Test");
        await page.getByText("Im Browser speichern", { exact: true }).click();
        await page.getByText("Entwurf laden", { exact: true }).waitFor();
        await page.locator("select").nth(2).selectOption("tcp");
        await page.locator('input[value="localhost"]').waitFor();
        await page.getByText("Entwurf laden", { exact: true }).click();
        await page
          .locator('input[value="localhost"]')
          .waitFor({ state: "detached" });
        assert.equal(await page.locator("select").nth(2).inputValue(), "demo");
      }
    }
    assert.deepEqual(errors, []);
    await page.close();
    console.log(width + "px passed");
  }
} finally {
  await browser?.close();
  if (server.exitCode === null) {
    const exited = once(server, "exit");
    server.kill();
    await exited;
  }
  await rm(temp, { recursive: true, force: true });
}
