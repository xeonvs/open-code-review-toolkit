// Exercise the actual offline CLI outputs from scripts/telemetry_demo.py.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright-core");

async function evaluateSample(page) {
  await page.locator("#assessment summary").click();
  const finding = page.locator('select[data-assess-group="findings"]').first();
  const clean = page.locator('select[data-assess-group="no-findings"]').first();
  const status = page.locator("[data-assess-status]");
  await finding.selectOption("useful");
  await clean.selectOption("manual-issue");
  assert.equal(await page.locator('[data-assess-count="useful"]').textContent(), "1");
  const pending = page.waitForEvent("download");
  await page.locator("[data-assess-export]").click();
  const download = await pending;
  const buffer = fs.readFileSync(await download.path());
  const data = JSON.parse(buffer);
  assert.equal(data[0], "ocr.telemetry.assessment/v1");
  assert(!buffer.includes("example/") && !buffer.includes("https:"));
  assert.equal(data[2].length, 24);
  assert.equal(data[3].length, 12);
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
  assert.equal(await clean.inputValue(), "manual-issue");
  assert(await finding.isEnabled() && await page.locator("[data-assess-export]").isEnabled());
  data[1] = "different sample";
  data[2][0] = "unknown";
  await input.setInputFiles({...payload, buffer:Buffer.from(JSON.stringify(data))});
  await page.waitForFunction(() => {
    const s = document.querySelector("[data-assess-status]");
    return s.textContent === s.dataset.invalid;
  });
  assert.equal(await finding.inputValue(), "useful");
  assert(await status.isVisible());
}

async function inspect(browser, file, width, anonymous, output) {
  const page = await browser.newPage({offline:true,viewport:{width,height:900}});
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", r => {if (/^https?:/.test(r.url())) errors.push("network");});
  try {
    await page.goto(pathToFileURL(file).href);
    assert.equal(await page.locator("nav a").count(), 4);
    for (const id of ["overview","technical","results","process"]) {
      await page.locator('nav a[href="#' + id + '"]').press("Enter");
      await page.locator("#" + id).waitFor({state:"visible"});
      assert.equal(await page.locator("main > section:visible").count(),1);
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), id);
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
      await page.locator(".res-more").click();
      assert.equal(await items.count(), 80);
      assert(await items.nth(40).evaluate(el => el === document.activeElement));
      await page.evaluate(() => { location.hash = 'results?project=retired-project&severity=high&category=bug'; });
      await page.waitForFunction(() => document.querySelector('select[name="severity"]').value === "high");
      assert.equal(await page.locator('select[name="category"]').inputValue(), "bug");
      assert.equal(await items.count(), matches);
      assert.equal(await page.locator('select[name="project"]').inputValue(), "");
      await page.locator('nav a[href="#process"]').click();
      await evaluateSample(page);
    }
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
        await inspect(browser,file,width,file === anonymous,file === ru && screenshots);
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
