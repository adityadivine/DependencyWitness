import { expect,test,vi,afterEach } from 'vitest';
import { parseRepository,manifestPath,listManifestCommits,fetchManifest } from './github';
afterEach(()=>vi.unstubAllGlobals());
test('validates repository and manifest inputs',()=>{
 expect(parseRepository('https://github.com/expressjs/express')).toEqual({owner:'expressjs',name:'express'});
 expect(()=>parseRepository('https://evil.example/a/b')).toThrow();
 expect(()=>manifestPath('../package.json')).toThrow();
 expect(manifestPath('apps/web/package.json')).toBe('apps/web/package.json');
});
test('retrieves manifest at an exact commit',async()=>{
 const sha='a'.repeat(40),committedAt='2026-01-01T00:00:00Z';
 const raw=JSON.stringify({dependencies:{express:'^4.18.0'}});
 const mock=vi.fn().mockResolvedValueOnce(new Response(JSON.stringify([{sha,commit:{committer:{date:committedAt}}}]))).mockResolvedValueOnce(new Response(JSON.stringify({type:'file',encoding:'base64',size:raw.length,content:btoa(raw)})));
 vi.stubGlobal('fetch',mock);
 const repo=parseRepository('owner/repo'),signal=new AbortController().signal;
 const commits=await listManifestCommits(repo,'package.json',signal);
 const snapshot=await fetchManifest(repo,'package.json',commits[0]!,signal);
 expect(snapshot.declarations['dependencies:express']).toBe('^4.18.0');
 expect(snapshot.sourceUrl).toContain('?ref='+sha);
});
