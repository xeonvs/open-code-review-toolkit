// Offline acceptance against the synthetic wheel fixture reports.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright-core");

// The installed CLI test checks the cost calculations. Here, check their rendering.
async function inspectSpend(page, cost, lang) {
  const panel = page.locator(".panel").filter({has: page.locator(".ops-cost-total")}).last();
  const total = panel.locator(".ops-cost-total");
  const coverage = panel.locator(".ops-cost-total + p");
  const capture = panel.locator(".price-capture");
  const {estimated_usd: amount, pricing_coverage, comparison: spend} = cost;
  const russian = lang === "ru";
  const format = (value, fractionDigits) => value.toLocaleString(lang, {
    minimumFractionDigits: fractionDigits,
    maximumFractionDigits: fractionDigits,
  }).replaceAll("\u00a0", "\u202f");
  const belowCent = amount > 0 && amount < 0.01;
  const expectedTotal = `${belowCent ? "< " : ""}$${format(belowCent ? 0.01 : amount, 2)}`;
  const priced = format(pricing_coverage.numerator, 0);
  const results = format(pricing_coverage.denominator, 0);
  const expectedCoverage = russian
    ? `Оценка по ${priced} из ${results} результатов ревью.`
    : `Estimated from ${priced} of ${results} review results.`;

  await total.waitFor({state:"visible"});
  assert.equal(await total.innerText(), expectedTotal);
  assert(await coverage.isVisible());
  assert((await coverage.innerText()).startsWith(expectedCoverage));
  assert(await capture.isVisible());
  const captureText = russian
    ? "Даты получения цен различаются по моделям." : "Rate capture dates vary by model.";
  assert.equal(await capture.innerText(), captureText);
  assert.equal(await panel.locator(".dot-strip circle").count(), spend.reviews.length);
  assert(spend.total_usd === null || Math.abs(
    spend.daily.reduce((sum, day) => sum + day.estimated_usd, 0) - spend.total_usd
  ) < 1e-8);
  for (const x of await panel.locator(".dot-strip circle").evaluateAll(nodes =>
    nodes.map(node => Number(node.getAttribute("cx"))))) {
    assert(x >= 6 && x <= 634);
  }
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth),
    false, "Technical view overflows at 375 px");
  await page.locator('nav [href="#overview"]').click();
  const overviewCapture = page.locator("#overview .price-capture");
  await overviewCapture.waitFor({state:"visible"});
  assert.equal(await overviewCapture.innerText(), captureText);
}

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
    const kpis = await page.locator(".ops-kpis dd").evaluateAll(nodes =>
      nodes.every(node => getComputedStyle(node).whiteSpace === "nowrap"));
    assert(kpis);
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
    const ratingCounts = Object.entries(report.quality.verdicts)
      .filter(([name, count]) => count > 0 && !["unknown", "unrated"].includes(name));
    assert.equal(await page.locator(".rating-ring circle").count(), ratingCounts.length);
    if (report.quality.findings) {
      const matrix = page.locator(".quality-matrix");
      assert.equal(await matrix.getAttribute("tabindex"), "0");
      assert(await page.locator(".matrix-scroll-note").isVisible());
    }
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
    await page.locator('nav [href="#technical"]').click();
    await page.locator("#technical .ops-trace-timings").waitFor({state:"visible"});
    await page.emulateMedia({media:"print"});
    assert(await page.locator("#technical .ops-trace-timings").isVisible());
    assert(await page.locator("#overview").isHidden());
    assert(await page.locator("#technical .table-wrap:visible").evaluateAll(nodes =>
      nodes.every(node => node.scrollWidth <= node.clientWidth + 1)));
    assert.deepEqual(errors, []);
    console.log(width, await page.locator("html").getAttribute("lang"), report.scope.anonymized, "passed");
  } finally { await page.close(); }
}

// The installed harness writes separate priced and rated fixture states.
async function inspectCharts(browser, directory, priced) {
  const report = JSON.parse(fs.readFileSync(path.join(directory, "report.json")));
  assert.equal(Boolean(report.technical.cost), priced, "Unexpected pricing data for fixture");
  const page = await browser.newPage({offline: true, viewport: {width: 375, height: 900}});
  try {
    await page.goto(pathToFileURL(path.join(directory, "report.html")).href);
    if (priced) {
      await page.locator('nav [href="#technical"]').click();
      assert.equal(report.scope.prices_at_status, "mixed");
      await inspectSpend(page, report.technical.cost,
        await page.locator("html").getAttribute("lang"));
    } else {
      await page.locator('nav [href="#process"]').click();
      await page.locator("#process").waitFor({state:"visible"});
      const {verdicts, by_category, by_severity} = report.quality;
      const rated = ["confirmed", "partly_confirmed", "wrong", "disputed", "legacy_mixed"];
      const segments = group => rated.filter(key => group[key] > 0).length;
      assert.equal(await page.locator(".rating-ring circle").count(), segments(verdicts));
      assert.equal(await page.locator(".rating-row .segment").count(),
        [...Object.values(by_category), ...Object.values(by_severity)]
          .reduce((sum, group) => sum + segments(group.verdicts), 0));
    }
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
  } finally { await page.close(); }
}

(async () => {
  const root = process.argv[2];
  const reports = fs.readdirSync(root).filter(name => /^report-(en|ru)-[a-f0-9]{32}$/.test(name));
  assert.equal(reports.length, 4);
  const browser = await chromium.launch({channel: "chrome"});
  try {
    for (const name of reports)
      for (const width of [375, 1024, 1440]) await inspect(browser, path.join(root,name), width);
    for (const [subdir, count] of [["priced-state", 4], ["rating-state", 2]]) {
      const sibling = path.join(path.dirname(root), subdir);
      const entries = fs.readdirSync(sibling).filter(name => /^report-(en|ru)-[a-f0-9]{32}$/.test(name));
      assert.equal(entries.length, count);
      for (const name of entries)
        await inspectCharts(browser, path.join(sibling, name), subdir === "priced-state");
    }
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
