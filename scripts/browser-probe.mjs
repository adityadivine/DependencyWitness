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
