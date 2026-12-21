import { chromium } from "playwright";
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import assert from "node:assert/strict";
import { resolve, extname } from "node:path";
const server = createServer(async (req, res) => {
  const file = resolve(
    "docs",
    "." +
      new URL(req.url, "http://localhost").pathname.replace(
        /\/$/,
        "/index.html",
      ),
  );
  try {
    assert(file.startsWith(resolve("docs") + "/"));
    const content = await readFile(file);
    res.writeHead(200, {
      "content-type":
        {
          ".js": "application/javascript",
          ".html": "text/html",
          ".css": "text/css",
          ".svg": "image/svg+xml",
          ".png": "image/png",
          ".wav": "audio/wav",
          ".woff2": "font/woff2",
          ".json": "application/json",
        }[extname(file)] || "application/octet-stream",
    });
    res.end(content);
  } catch {
    res.writeHead(404);
    res.end();
  }
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const domain =
  process.env.DEMO_URL || "http://127.0.0.1:" + server.address().port;
const browser = await chromium.launch(
  process.env.CHROME ? { channel: "chrome" } : {},
);
try {
  for (const width of [1440, 390, 820]) {
    const p = await browser.newPage({
      viewport: { width, height: width === 390 ? 844 : 980 },
      colorScheme: width === 820 ? "light" : "dark",
    });
    p.setDefaultTimeout(10000);
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("websocket", (s) => errors.push(s.url()));
    p.on("request", (r) => {
      if (
        r.url().startsWith("http") &&
        (!r.url().startsWith(domain + "/demo/") || r.url().includes("/api/"))
      )
        errors.push(r.url());
    });
    p.on("response", (r) => {
      if (r.status() >= 400) errors.push(r.url());
    });
    await p.goto(domain + "/demo/");
    await p.locator("canvas").waitFor();
    await p.locator("tbody button").first().waitFor();
    await p.waitForTimeout(500);
    if (process.env.SHOTS)
      await p.screenshot({
        path: process.env.SHOTS + "/playground-" + width + ".png",
      });
    for (let i = 0; i < 6; i++) {
      await p.locator("nav button").nth(i).click();
      await p.waitForTimeout(275);
      assert(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
        "overflow " + width + " " + i,
      );
      if (i === 1) {
        await p.getByTitle("Pause display").click();
        await p.locator('[aria-label="Zoom"]').selectOption("2");
        await p.getByTitle("Resume").click();
      }
      if (i === 2) {
        await p
          .locator("tbody tr")
          .filter({ hasText: "Probable Meteor" })
          .first()
          .locator("button")
          .click();
        await p.locator("dialog .plot").waitFor();
        await p.waitForFunction(
          () =>
            document.querySelector("dialog .plot")?.naturalWidth > 0 &&
            document.querySelector("audio")?.duration > 0,
        );
        const dl = p.waitForEvent("download");
        await p.locator("dialog a[download]").click();
        assert.match((await dl).suggestedFilename(), /cf32$/);
        await p.locator("textarea").fill("My sample");
        await p.locator("[name=review]").selectOption("Possible Meteor");
        await p.locator("[name=favorite]").check();
        await p.getByText("Save review").click();
        await p.locator("dialog").waitFor({ state: "hidden" });
        await p.locator("input[type=search]").fill("My sample");
        await p
          .locator("tbody tr")
          .filter({ hasText: "Possible Meteor" })
          .first()
          .waitFor();
        const result = p.waitForEvent("download");
        await p.getByText("JSON", { exact: true }).click();
        const data = JSON.parse(
          await readFile(await (await result).path(), "utf8"),
        );
        assert.equal(data.length, 1);
        assert.equal(data[0].notes, "My sample");
      }
      if (i === 3) await p.locator(".heat").waitFor();
      if (i === 5) {
        await p.locator("select").nth(2).selectOption("usb");
        await p.getByText("Scan USB").click();
        await p.getByText(/Virtual RTL-SDR/).waitFor();
      }
    }
    await p.locator(".demo-strip").getByText("DE", { exact: true }).click();
    await p
      .locator(".demo-strip")
      .getByText("Einrichtung", { exact: true })
      .click();
    await p.getByText("Willkommen bei Ionwhistle").waitFor();
    await p.locator(".demo-strip").getByText("Demo zurücksetzen").click();
    await p.getByRole("heading", { name: "Overview", exact: true }).waitFor();
    assert.deepEqual(errors, []);
    await p.close();
    console.log(width, "OK");
  }
} finally {
  await browser.close();
  server.close();
}
