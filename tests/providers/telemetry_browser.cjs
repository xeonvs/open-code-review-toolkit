// Offline acceptance against the synthetic wheel fixture reports.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright-core");

async function inspect(browser, directory, width) {
  const report = JSON.parse(fs.readFileSync(path.join(directory, "report.json")));
  const page = await browser.newPage({offline: true, viewport: {width, height: 900}});
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", request => { if (!request.url().startsWith("file:")) errors.push("network"); });
  try {
    await page.goto(pathToFileURL(path.join(directory, "report.html")).href);
    await page.locator('nav [href="#process"]').click();
    assert.equal(new URL(page.url()).hash, "#process");
    await page.locator('nav [href="#technical"]').click();
    const day = page.locator(".activity-grid rect.level4").first();
    const out = page.locator(".activity-readout");
    await day.hover();
    assert(await out.isVisible());
    assert((await out.innerText()).includes("2020-11-01"));
    await day.focus();
    await page.keyboard.press("ArrowDown");
    assert(await out.isVisible());
    assert((await out.innerText()).includes("2020-11-02"));
    await page.keyboard.press("Escape");
    assert(await out.isHidden());
    const trend = page.locator("#technical figure.trend").first();
    await trend.locator("svg").focus();
    await page.keyboard.press("End");
    assert(await trend.locator("output").isVisible());
    assert((await trend.locator("output").innerText()).includes(report.trends.weekly.at(-1).week_start));
    if (!report.scope.anonymized) {
      const details = page.locator("#technical details").filter({has: page.locator('a[rel="noreferrer"]')}).first();
      await details.locator("summary").first().click();
      assert(await details.locator('a[rel="noreferrer"]').first().isVisible());
    }
    await page.locator('nav [href="#process"]').click();
    const timeline = page.locator("#process .quality-process").first();
    await timeline.locator("summary").first().click();
    const table = timeline.locator("table").first();
    const button = table.locator("thead button").first();
    const stages = table.locator("tbody tr td:first-child");
    const initial = await stages.allTextContents();
    assert(new Set(initial).size > 1);
    const lang = await page.locator("html").getAttribute("lang");
    const ascending = [...initial].sort(new Intl.Collator(lang, {numeric:true}).compare);
    await button.click();
    assert.deepEqual(await stages.allTextContents(), ascending);
    await button.click();
    assert.deepEqual(await stages.allTextContents(), ascending.reverse());
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    assert.deepEqual(errors, []);
    console.log(width, await page.locator("html").getAttribute("lang"), report.scope.anonymized, "passed");
  } finally { await page.close(); }
}

(async () => {
  const root = process.argv[2];
  const reports = fs.readdirSync(root).filter(name => /^report-(en|ru)-[a-f0-9]{32}$/.test(name));
  assert.equal(reports.length, 4);
  const browser = await chromium.launch({channel: "chrome"});
  try {
    for (const name of reports)
      for (const width of [1024, 1280, 1440]) await inspect(browser, path.join(root,name), width);
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
