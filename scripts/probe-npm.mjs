// Opt-in live probe. No credentials or third-party code execution.
import assert from 'node:assert/strict';
const origin='https://adityadivine.github.io';
for(const name of ['express','@types/node']){
  const url='https://registry.npmjs.org/'+encodeURIComponent(name);
  const response=await fetch(url,{headers:{Origin:origin,Accept:'application/json'},signal:AbortSignal.timeout(20000)});
  assert.equal(response.status,200);
  const cors=response.headers.get('access-control-allow-origin');
  assert.ok(cors==='*'||cors===origin,'Missing usable CORS header');
  const data=await response.json();
  assert.equal(data.name,name);
  assert.ok(Object.keys(data.versions).length>0);
  assert.ok(data.time && data['dist-tags']);
  console.log(JSON.stringify({name,status:response.status,cors,releases:Object.keys(data.versions).length,prereleases:Object.keys(data.versions).filter(v=>v.split('+')[0].includes('-')).length}));
}
const missing=await fetch('https://registry.npmjs.org/dependencywitness-nonexistent-probe-9b3f27a4',{signal:AbortSignal.timeout(20000)});
assert.equal(missing.status,404);
console.log('Missing package returned 404');
