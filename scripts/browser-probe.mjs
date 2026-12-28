import { chromium } from 'playwright';
const browser=await chromium.launch({headless:true});
try {
  const page=await browser.newPage({viewport:{width:390,height:844}});
  await page.goto('http://127.0.0.1:4173');
  await page.getByRole('button',{name:'Explore package'}).click();
  await page.getByRole('heading',{name:'express',exact:true}).waitFor({timeout:30000});
  await page.getByRole('table').waitFor();
  await page.getByLabel('Filter versions').fill('4.18');
  await page.getByText('4.18.2',{exact:true}).waitFor();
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
