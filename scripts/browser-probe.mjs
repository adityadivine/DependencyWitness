import { chromium } from 'playwright';
import { readFile, writeFile } from 'node:fs/promises';
const previewUrl = process.env.DW_PREVIEW_URL ?? 'http://127.0.0.1:4173';
const browser=await chromium.launch({headless:true});
try {
  const page=await browser.newPage({viewport:{width:390,height:844}});
  await page.goto(previewUrl);
  await page.getByRole('button',{name:'Explore package'}).click();
  await page.getByRole('heading',{name:'express',exact:true}).waitFor({timeout:30000});
  await page.getByRole('table').waitFor();
  await page.getByLabel('Filter versions').fill('4.18');
  await page.getByText('4.18.2',{exact:true}).waitFor();
  if (process.env.DW_LIVE_GITHUB === 'true') {
  const history = page.getByRole('region', {name: 'Repository history'});
  await page.setViewportSize({width: 1280, height: 900});
  const cors = await page.evaluate(async () => {
    const response = await fetch('https://api.github.com/repos/expressjs/express/commits?path=package.json&per_page=1');
    return {
      status: response.status,
      link: response.headers.get('link'),
      remaining: response.headers.get('x-ratelimit-remaining'),
      reset: response.headers.get('x-ratelimit-reset'),
    };
  });
  if (cors.status === 429 || (cors.status === 403 && cors.remaining === '0')) {
    throw new Error('Live GitHub API rate limit exhausted: ' + JSON.stringify(cors));
  }
  if (cors.status !== 200 || !cors.link?.includes('rel="next"') || !/^\d+$/.test(cors.remaining ?? '') ||
      !/^\d+$/.test(cors.reset ?? '')) throw new Error('GitHub CORS or pagination headers unavailable: ' + JSON.stringify(cors));
  await page.getByLabel('Public GitHub repositories, one per line').fill('expressjs/express\npillarjs/router');
  await page.getByRole('button', {name: 'Investigate history'}).click();
  await history.getByRole('status').filter({hasText: /^20 snapshots retrieved/}).waitFor({timeout: 50000});
  const express = history.getByRole('region', {name: 'expressjs/express commit history'});
  const provenance = express.getByText('Provenance', {exact: true}).first();
  await provenance.click();
  const source = new URL(await express.getByRole('link', {name: 'Manifest at commit'}).first().getAttribute('href'));
  if (!/^[a-f0-9]{40}$/.test(source.searchParams.get('ref') ?? '')) throw new Error('Expected exact commit reference');
  await express.getByText(/SHA-256 [a-f0-9]{64}/).first().waitFor();
  const firstCommit = await express.getByRole('row').nth(1).getByRole('link').first().getAttribute('href');
  await page.setViewportSize({width: 390, height: 844});
  await history.getByRole('button', {name: 'Continue history'}).click();
  await history.getByRole('status').filter({hasText: /^(3[0-9]|40) snapshots retrieved/}).waitFor({timeout: 50000});
  if (await express.getByRole('row').count() !== 21 ||
      await express.getByRole('row').nth(1).getByRole('link').first().getAttribute('href') !== firstCommit) {
    throw new Error('Expected an appended page with the original evidence intact');
  }
  if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw new Error('History overflows the mobile viewport');
  console.log('Live GitHub CORS, exact-SHA manifest evidence, multi-repository history and mobile pagination passed');
  } else {
    console.log('Live GitHub history not requested; running fixture-based investigation checks');
  }
  const matrixPage = await browser.newPage({viewport: {width: 390, height: 844}});
  await matrixPage.goto(previewUrl);
  await matrixPage.getByRole('button', {name: 'Explore package'}).click();
  await matrixPage.getByRole('heading', {name: 'express', exact: true}).waitFor({timeout: 30000});
  const commits = ['a', 'b', 'c'].map(letter => ({
    sha: letter.repeat(40),
    commit: {committer: {date: '2025-01-02T00:00:00Z'}},
  }));
  await matrixPage.route('https://api.github.com/repos/sample/project/**', async route => {
    const url = new URL(route.request().url());
    const headers = {'access-control-allow-origin': '*'};
    if (url.pathname.endsWith('/commits')) {
      await route.fulfill({headers, json: url.searchParams.has('path') ? commits : commits.slice(0, 1)});
      return;
    }
    const sha = url.searchParams.get('ref');
    if (sha === commits[2].sha) {
      await route.fulfill({status: 404, headers, json: {message: 'Not Found'}});
      return;
    }
    const manifest = JSON.stringify({dependencies: {express: sha === commits[0].sha ? '^4.18.0' : 'workspace:*'}});
    await route.fulfill({headers, json: {
      type: 'file', encoding: 'base64', size: Buffer.byteLength(manifest),
      content: Buffer.from(manifest).toString('base64'),
    }});
  });
  await matrixPage.getByLabel('Public GitHub repositories, one per line').fill('sample/project');
  await matrixPage.getByRole('button', {name: 'Investigate history'}).click();
  const matrix = matrixPage.getByRole('region', {name: 'Declared compatibility', exact: true});
  await matrix.getByLabel('Release version', {exact: true}).fill('4.18.2');
  const cell = matrix.getByRole('button', {name: 'Satisfies for 4.18.2 at sample/project aaaaaaaa dependencies'});
  await cell.focus();
  await matrixPage.keyboard.press('Enter');
  const evidence = matrix.getByRole('region', {name: 'Finding evidence'});
  await evidence.getByRole('link', {name: 'Manifest at commit'}).waitFor();
  if (!await evidence.evaluate(element => document.activeElement === element)) throw new Error('Evidence did not receive keyboard focus');
  await evidence.getByRole('button', {name: 'Back to selected cell'}).press('Enter');
  if (!await cell.evaluate(element => document.activeElement === element)) throw new Error('Focus did not return to the matrix cell');
  await matrix.getByRole('button', {name: /Evidence gap for 4.18.2/}).waitFor();
  await matrix.getByRole('combobox', {name: /^Finding/}).selectOption('unsupported');
  if (await cell.count()) throw new Error('The finding filter retained a nonmatching row');
  const download = matrixPage.waitForEvent('download');
  await matrix.getByRole('button', {name: 'Export filtered CSV'}).click();
  const csv = await readFile(await (await download).path(), 'utf8');
  if (!csv.includes(commits[1].sha) || csv.includes(commits[0].sha) || !csv.includes('Unsupported range')) {
    throw new Error('Filtered CSV is missing finding evidence or includes hidden rows');
  }
  if (await matrixPage.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw new Error('Matrix overflows the mobile viewport');
  await matrixPage.setViewportSize({width: 1280, height: 900});
  await matrix.getByRole('columnheader', {name: '4.18.2'}).waitFor();
  console.log('Matrix range findings, keyboard evidence, filtering, responsive layout and CSV passed');
  await matrix.getByRole('button', {name: 'Save filtered investigation'}).click();
  await matrix.getByRole('link', {name: 'Open investigations'}).click();
  await matrixPage.getByRole('heading', {name: 'Saved investigations'}).waitFor();
  await matrixPage.reload();
  await matrixPage.getByRole('button', {name: 'express', exact: true}).click();
  const report = matrixPage.getByRole('region', {name: 'Investigation report'});
  await report.getByRole('heading', {name: 'Timeline'}).waitFor();
  await report.getByText('inconclusive · 1', {exact: true}).waitFor();
  const finding = report.locator('details').filter({has: matrixPage.locator('summary', {hasText: 'sample/project · 4.18.2 · inconclusive'})});
  await finding.locator('summary').click();
  await finding.getByText('Unsupported npm declaration range.', {exact: true}).waitFor();
  await finding.getByText(/SHA-256/).waitFor();
  if (await finding.getByRole('link', {name: 'Source'}).count() !== 2) throw new Error('Missing saved finding evidence');
  await report.getByLabel('Investigation name').fill('Browser round trip');
  await report.getByRole('button', {name: 'Rename', exact: true}).click();
  await report.getByRole('heading', {name: 'Browser round trip'}).waitFor();
  const jsonDownload = matrixPage.waitForEvent('download');
  await report.getByRole('button', {name: 'Export investigation JSON'}).click();
  const json = await readFile(await (await jsonDownload).path());
  await writeFile('investigation-export.json', json);
  const artifact = JSON.parse(json);
  if (artifact.schemaVersion !== '1.0.0' || artifact.findings.length !== 1 ||
      artifact.snapshots[0].commitSha !== commits[1].sha) throw new Error('Export lacked the filtered finding or exact commit');
  await report.getByRole('button', {name: 'Delete investigation', exact: true}).click();
  await report.getByRole('button', {name: 'Confirm delete'}).click();
  await matrixPage.getByText('Investigation deleted.', {exact: true}).waitFor();
  await matrixPage.getByLabel('Import investigation JSON').setInputFiles({name: 'investigation.json', mimeType: 'application/json', buffer: json});
  await matrixPage.getByText('Investigation imported.', {exact: true}).waitFor();
  await report.getByRole('heading', {name: 'Timeline'}).waitFor();
  await matrixPage.getByRole('button', {name: 'Show example report'}).click();
  await matrixPage.getByText(/Synthetic example/).waitFor();
  console.log('Saved investigation reload, rename, JSON export/import, delete and example report passed');
  const example = matrixPage.getByRole('region', {name: 'Example report'});
  await example.getByText('Published 1.2.0', {exact: false}).waitFor();
  await example.getByText(/Manifest at aaaaaaaa/).waitFor();
  await example.locator('summary').filter({hasText:'example/project · 1.2.0 · declared compatible'}).click();
  await example.getByText('Synthetic data for demonstration.', {exact:true}).waitFor();
  await matrixPage.setViewportSize({width:390,height:844});
  if (await matrixPage.evaluate(() => document.documentElement.scrollWidth > innerWidth)) throw new Error('Report overflows mobile viewport');
  const storage = await matrixPage.evaluate(async () => {
    const db = await new Promise((resolve,reject) => {
      const req = indexedDB.open('dependencywitness-investigations');
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
    const result = {version:db.version,keyPath:db.transaction('investigations').objectStore('investigations').keyPath};
    db.close();
    return result;
  });
  if (storage.version !== 1 || storage.keyPath !== 'id') throw new Error('Unexpected IndexedDB schema');
  const upload = matrixPage.getByLabel('Import investigation JSON');
  const importData = async data => upload.setInputFiles({name:'investigation.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(data))});
  await importData(artifact);
  await matrixPage.getByRole('alert').filter({hasText:'already saved'}).waitFor();
  await importData({...artifact,schemaVersion:'2.0.0'});
  await matrixPage.getByRole('alert').filter({hasText:'unsupported schema version'}).waitFor();
  await upload.setInputFiles({name:'large.json',mimeType:'application/json',buffer:Buffer.alloc(2*1024*1024+1,32)});
  await matrixPage.getByRole('alert').filter({hasText:'2 MiB'}).waitFor();
  await matrixPage.evaluate(() => {
    const original = IDBObjectStore.prototype.add;
    IDBObjectStore.prototype.add = function() {
      throw new DOMException('Simulated storage quota exceeded','QuotaExceededError');
    };
    window.restoreStorageAdd = () => { IDBObjectStore.prototype.add = original; };
  });
  await importData({...artifact,id:'quota-test'});
  await matrixPage.getByRole('alert').filter({hasText:'Simulated storage quota exceeded'}).waitFor();
  await matrixPage.evaluate(() => window.restoreStorageAdd());
  await importData({...artifact,id:'quota-test'});
  await matrixPage.getByText('Investigation imported.',{exact:true}).waitFor();
  console.log('Report evidence, synthetic timeline, IndexedDB reopening and import failure recovery passed');
  const localArtifact = JSON.parse(await readFile('local-investigation.json', 'utf8'));
  await importData(localArtifact);
  try {
    await matrixPage.getByText('Investigation imported.', {exact:true}).waitFor({timeout:5000});
  } catch (error) {
    throw new Error('CLI artifact import failed: ' + await matrixPage.getByRole('alert').allTextContents(), {cause:error});
  }
  await report.getByRole('heading', {name:'Timeline'}).waitFor();
  await report.getByText('untested · 1', {exact:true}).waitFor();
  console.log('Actual Python CLI artifact imported into browser');
  await matrixPage.close();
  await page.getByLabel('npm package name').fill('@types/node');
  await page.getByRole('button',{name:'Explore package'}).click();
  await page.getByRole('heading',{name:'@types/node',exact:true}).waitFor({timeout:30000});
  console.log('Live browser searches and version filter passed');
  const cached = await page.evaluate(()=>localStorage.getItem('dependencywitness:registry:v1'));
  if (!cached || JSON.parse(cached).name !== '@types/node') throw new Error('Expected scoped package snapshot in storage');
  await page.route('https://registry.npmjs.org/**',route=>route.abort('internetdisconnected'));
  await page.context().setOffline(true);
  await page.getByRole('button',{name:'Explore package'}).click();
  await page.getByText('Cached snapshot: live retrieval failed. Data may be stale.').waitFor({timeout:20000});
  await page.screenshot({path:'browser-probe.png',fullPage:true});
  console.log('Mobile browser search, scoped package, version filter and offline replay passed');
} finally { await browser.close(); }
