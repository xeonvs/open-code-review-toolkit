// Exercise the actual offline CLI outputs from scripts/telemetry_demo.py.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright-core");

async function evaluateSample(page, otherLanguage) {
  await page.locator("#assessment summary").click();
  const finding = page.locator('select[data-assess-group="findings"]').first();
  const clean = page.locator('select[data-assess-group="no-findings"]').first();
  const status = page.locator("[data-assess-status]");
  const breakdown = page.locator("[data-mr-breakdown]");
  const sample = page.locator('select[data-assess-group="findings"]');
  const keys = await sample.evaluateAll(items =>
    items.map(item => item.closest("li").dataset.assessMr));
  const key = keys.find(k => keys.filter(v => v === k).length === 3);
  assert(key, "demo must include three observations on one MR");
  const same = page.locator('[data-assess-mr="' + key + '"] select[data-assess-group="findings"]');
  assert(await breakdown.isHidden());
  await same.nth(0).selectOption("false-positive");
  await same.nth(1).selectOption("duplicate");
  assert.equal(await breakdown.locator("li").count(), 1);
  assert.match(await breakdown.locator("li").textContent(), /1 \/ 2 \(50\s*%\).* 1$/);
  await same.nth(0).selectOption("unknown");
  assert.match(await breakdown.locator("li").textContent(), /0 \/ 1 \(0\s*%\).* 2$/);
  await same.nth(1).selectOption("unknown");
  assert(await breakdown.isHidden());
  await finding.selectOption("useful");
  await clean.selectOption("manual-issue");
  assert.equal(await page.locator('[data-assess-count="useful"]').textContent(), "1");
  const pending = page.waitForEvent("download");
  await page.locator("[data-assess-export]").click();
  const download = await pending;
  const buffer = fs.readFileSync(await download.path());
  const data = JSON.parse(buffer);
  assert.deepEqual(data, ["ocr.telemetry.assessment/v1",
    await page.locator("#assessment").getAttribute("data-assess-sample"),
    ["useful", ...Array(23).fill("unknown")], ["manual-issue", ...Array(11).fill("unknown")]]);
  assert(!buffer.includes("example/") && !buffer.includes("https:"));
  await page.reload();
  await page.locator("#assessment summary").click();
  assert.equal(await finding.inputValue(), "unknown");
  const input = page.locator("[data-assess-file]");
  const payload = {name:"synthetic.json", mimeType:"application/json", buffer};
  await input.evaluate(element => {
    element.addEventListener("change", () => {
      const file = element.files[0];
      const read = file.text.bind(file);
      file.text = () => new Promise(resolve => { window.resumeRead = () => resolve(read()); });
    }, {once:true, capture:true});
  });
  await input.setInputFiles(payload);
  await page.waitForFunction(() => !!window.resumeRead);
  assert(await finding.isDisabled() && await clean.isDisabled());
  assert(await page.locator("[data-assess-export]").isDisabled());
  await page.evaluate(() => window.resumeRead());
  await page.waitForFunction(() => {
    const s = document.querySelector("[data-assess-status]");
    return s.textContent === s.dataset.loaded;
  });
  assert.equal(await finding.inputValue(), "useful");
  assert.match(await breakdown.locator("li").textContent(), /0 \/ 1 \(0\s*%\)/);
  assert.equal(await clean.inputValue(), "manual-issue");
  assert(await finding.isEnabled() && await page.locator("[data-assess-export]").isEnabled());
  data[1] = "0".repeat(64);
  data[2][0] = "unknown";
  await input.setInputFiles({...payload, buffer:Buffer.from(JSON.stringify(data))});
  await page.waitForFunction(() => {
    const s = document.querySelector("[data-assess-status]");
    return s.textContent === s.dataset.invalid;
  });
  assert.equal(await finding.inputValue(), "useful");
  assert(await status.isVisible());
  if (otherLanguage) {
    await page.goto(pathToFileURL(otherLanguage).href + "#process");
    await page.locator("#assessment summary").click();
    assert.equal(await finding.inputValue(), "unknown");
    await input.setInputFiles(payload);
    await page.waitForFunction(() => {
      const s = document.querySelector("[data-assess-status]");
      return s.textContent === s.dataset.loaded;
    });
    assert.equal(await finding.inputValue(), "useful");
    assert.equal(await clean.inputValue(), "manual-issue");
  }
}

async function checkRatings(page, view, quality) {
  const lang = await page.locator("html").getAttribute("lang");
  const labels = lang === "ru" ? [
    "Полностью подтверждённые", "Подтверждённые хотя бы частично", "Спорные",
    "Как реагировали на замечания по категориям", "Как реагировали на замечания по уровню серьёзности",
  ] : [
    "Fully confirmed", "At least partly confirmed", "Disputed",
    "Feedback and applications by category", "Feedback and applications by severity",
  ];
  const rates = ["fully_confirmed_rating", "at_least_partly_confirmed_rating", "disputed_rating"];
  const fraction = rate => rate.denominator ? `(${rate.numerator}/${rate.denominator})` : "—";
  const scope = view === "overview" ? page.locator("#overview") : page.locator(".quality-signals");
  for (const [index, rate] of rates.entries()) {
    const label = scope.getByText(labels[index], {exact:true});
    assert(await label.isVisible());
    assert((await label.locator("..").textContent()).endsWith(fraction(quality[rate])));
  }
  if (view === "process") {
    for (const [index, group] of ["by_category", "by_severity"].entries()) {
      const summary = page.getByText(labels[3 + index], {exact:true});
      await summary.click();
      const table = summary.locator("..").locator("table");
      assert(await table.isVisible());
      for (const [column, rate] of rates.entries()) {
        const cells = await table.locator(`tbody tr td:nth-child(${3 + column})`).allTextContents();
        const actual = cells.map(cell => cell === "—" ? cell : cell.slice(cell.lastIndexOf("(")));
        assert.deepEqual(actual.sort(), Object.values(quality[group]).map(row => fraction(row[rate])).sort());
      }
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await summary.click();
    }
  }
}

async function inspect(browser, file, width, anonymous, output, otherLanguage) {
  const page = await browser.newPage({offline:true,viewport:{width,height:900}});
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", r => {if (/^https?:/.test(r.url())) errors.push("network");});
  try {
    await page.goto(pathToFileURL(file).href);
    const data = JSON.parse(fs.readFileSync(path.join(path.dirname(file),"report.json"),"utf8"));
    assert.equal(await page.locator("nav a").count(), 4);
    for (const id of ["overview","technical","results","process"]) {
      await page.locator('nav a[href="#' + id + '"]').press("Enter");
      await page.locator("#" + id).waitFor({state:"visible"});
      assert.equal(await page.locator("main > section:visible").count(),1);
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), id);
      if (id === "overview" || id === "process") await checkRatings(page, id, data.quality);
      if (id === "overview" && width === 1280) {
        const totals = data.projects.map(row => row.technical.counts.tokens?.total ?? null);
        const known = totals.filter(n => n !== null).sort((a,b) => a-b);
        assert(known[0] < 1000000 && known.at(-1) >= 1000000 && known.length < totals.length);
        const projects = page.locator("#overview details > .table-wrap > table")
          .filter({has:page.locator("thead th:nth-child(8):last-child")}).first();
        const summary = projects.locator("xpath=ancestor::details[1]/summary");
        await summary.click();
        for (const sequence of [known, [...known].reverse()]) {
          await projects.locator("thead th button").last().click();
          const keys = await projects.locator("tbody tr td:last-child").evaluateAll(cells =>
            cells.map(cell => cell.textContent === "—" ? null : Number(cell.querySelector("[data-sort]").dataset.sort)));
          assert.deepEqual(keys, sequence.concat(totals.filter(n => n === null)));
        }
        await summary.click();
      }
      if (id === "technical") {
        const trace = page.locator(".ops-trace-timings");
        await trace.locator("details > summary").click();
        const lang = await page.locator("html").getAttribute("lang");
        const label = lang === "ru" ? "Чтение хранилищ MCP" : "Evidence MCP store read";
        const row = trace.getByRole("row").filter({hasText:label});
        assert(await row.isVisible());
        const timings = data.delivery.job_timings;
        const read = timings.durations.store_read;
        assert.equal(await row.locator("td").nth(1).textContent(),
          read.count + " / " + timings.coverage.denominator);
        for (const [index, seconds] of [[2,read.p50_seconds], [3,read.p90_seconds]]) {
          const text = await row.locator("td").nth(index).textContent();
          assert(text.startsWith(seconds.toLocaleString(lang, {minimumFractionDigits:2,
            maximumFractionDigits:2}) + " "), text);
        }
        const spend = page.locator(".ops-review-spend");
        assert(await spend.isVisible());
        const labels = lang === "ru" ? ["В публикации отказано", "Ревью остановлено"] :
          ["Publication refused", "Stopped during review"];
        for (const [index, group] of data.delivery.review_spend.entries()) {
          const cells = await spend.getByRole("row").filter({hasText:labels[index]}).locator("td").allTextContents();
          assert.equal(cells.length, 5);
          assert.deepEqual(cells.slice(2).map(text => text.replace(/[,\s]/g, "")), [
            String(group.attempts), String(group.attempts_with_tokens),
            group.tokens === null ? "—" : String(group.tokens),
          ]);
        }
      }
      if (output && (width === 1280 || width === 390)) {
        await page.screenshot({path:path.join(output,id+"-"+width+".png")});
      }
    }
    if (anonymous) {
      assert.equal(await page.locator('#assessment, a[href^="https:"]').count(),0);
      await page.locator('nav a[href="#results"]').click();
      const table = page.locator("#results table").filter({has:page.locator("[data-res-item]")});
      const rows = table.locator("[data-res-item]");
      assert(await rows.count() > 40);
      for (let i=0; i<2; ++i) {
        await table.locator("th button").last().click();
        const order = await table.locator("th[aria-sort]").getAttribute("aria-sort");
        assert.equal(order, i === 0 ? "ascending" : "descending");
        const counts = await rows.evaluateAll(items =>
          items.map(el => Number(el.lastElementChild.textContent.replace(/\s/g,""))));
        assert(new Set(counts).size > 1);
        assert(counts.every((v,n) => Number.isFinite(v) &&
          (!n || (i === 0 ? v >= counts[n-1] : v <= counts[n-1]))));
        assert(await rows.evaluateAll(items => items.every((el, n) => el.hidden === (n >= 40))));
      }
      await page.locator(".res-more").click();
      assert(await rows.evaluateAll(items => items.every((el,n) => el.hidden === (n >= 80))));
      assert(await rows.nth(40).evaluate(el => el === document.activeElement));
      for (const artifact of [file,path.join(path.dirname(file),"report.json")]) {
        const contents = fs.readFileSync(artifact,"utf8");
        assert(!/example\/|example-dev-|#note_[0-9]+|"(?:note_id|source_note_id)"/.test(contents));
      }
    } else {
      const cell = page.locator('.quality-matrix a[href="#results?severity=high&category=bug"]');
      const matches = Number(await cell.innerText());
      await cell.press("Enter");
      await page.locator("#results").waitFor({state:"visible"});
      const items = page.locator("[data-res-item]:visible");
      assert.equal(await items.count(), matches);
      assert(await items.evaluateAll(rows => rows.every(el =>
        el.dataset.severity === "high" && el.dataset.category === "bug")));
      await page.locator('nav a[href="#overview"]').click();
      await page.locator('nav a[href="#results"]').click();
      await page.locator("#results").waitFor({state:"visible"});
      assert.equal(await page.locator('select[name="severity"]').inputValue(), "");
      assert.equal(await items.count(), 40);
      await page.goBack();
      await page.locator("#overview").waitFor({state:"visible"});
      await page.goBack();
      await page.locator("#results").waitFor({state:"visible"});
      assert.equal(await items.count(), matches);
      await page.locator(".res-reset").click();
      assert.equal(await items.count(), 40);
      const allRows = page.locator("[data-res-item]");
      assert(await allRows.count() > 80);
      await page.locator(".res-more").click();
      assert.equal(await items.count(), 80);
      assert(await allRows.nth(80).isHidden());
      assert(await items.nth(40).evaluate(el => el === document.activeElement));
      await page.evaluate(() => { location.hash = 'results?project=retired-project&severity=high&category=bug'; });
      await page.waitForFunction(() => document.querySelector('select[name="severity"]').value === "high");
      assert.equal(await page.locator('select[name="category"]').inputValue(), "bug");
      assert.equal(await items.count(), matches);
      assert.equal(await page.locator('select[name="project"]').inputValue(), "");
      await page.locator('nav a[href="#process"]').click();
      const projectLink = page.locator('#process a[href^="#results?project="]').first();
      const query = (await projectLink.getAttribute("href")).split("?")[1];
      const project = new URLSearchParams(query).get("project");
      const expected = await allRows.evaluateAll((rows, key) =>
        rows.filter(row => row.dataset.project === key).length, project);
      assert(expected > 0 && expected < await allRows.count());
      await projectLink.evaluate(el => el.click());
      await page.locator("#results").waitFor({state:"visible"});
      assert.equal(await items.count(), Math.min(40, expected));
      assert(await items.evaluateAll((rows,key) => rows.every(el => el.dataset.project === key), project));
      await page.locator('nav a[href="#process"]').click();
      await evaluateSample(page, otherLanguage);
    }
    await page.locator('nav a[href="#overview"]').click();
    await page.locator("#overview").waitFor({state:"visible"});
    await page.emulateMedia({media:"print"});
    assert(await page.locator("#overview").isVisible());
    assert.equal(await page.locator("main > section:visible").count(),1);
    if (width === 1280) {
      const pdf = await page.pdf({path:output ? path.join(output,"impact.pdf") : undefined,preferCSSPageSize:true,printBackground:true});
      const pages = pdf.toString("latin1").match(/\/Type \/Page\b/g);
      assert(pages && pages.length <= 2);
    }
    assert.deepEqual(errors,[]);
    console.log(path.basename(file), width, "passed");
  } finally { await page.close(); }
}

(async () => {
  const [ru, en, anonymous, screenshots] = process.argv.slice(2);
  const browser = await chromium.launch({channel:"chrome"});
  try {
    for (const file of [ru,en,anonymous])
      for (const width of [390,768,1280,1440,1920])
        await inspect(browser,file,width,file === anonymous,file === ru && screenshots,
          width === 1280 ? (file === ru ? en : ru) : null);
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
