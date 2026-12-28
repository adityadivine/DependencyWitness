import { afterEach, expect,test,vi } from 'vitest';
import { compareVersions, readCache, writeCache } from './releaseTools';
test('orders numeric versions and prerelease identifiers',()=>{
  expect(['1.10.0','1.2.0','2.0.0-beta.10','2.0.0-beta.2','2.0.0'].sort(compareVersions)).toEqual(['1.2.0','1.10.0','2.0.0-beta.2','2.0.0-beta.10','2.0.0']);
  expect(compareVersions('1.0.0+one','1.0.0+two')).toBe(0);
});

afterEach(()=>vi.unstubAllGlobals());
test('replays only matching cached metadata and rejects corrupt data',()=>{
  let stored:string|null=null;
  vi.stubGlobal('localStorage',{getItem:()=>stored,setItem:(_key:string,value:string)=>{stored=value;}});
  const snapshot={name:'express',description:'fixture',latest:'1.0.0',releases:[{version:'1.0.0',publishedAt:null}],sourceUrl:'https://registry.npmjs.org/express',retrievedAt:'2026-01-01T00:00:00Z'};
  writeCache(snapshot);
  expect(readCache('express')).toEqual(snapshot);
  expect(readCache('react')).toBeNull();
  stored='{broken';
  expect(readCache('express')).toBeNull();
});
test('storage failure does not prevent exploration',()=>{
  vi.stubGlobal('localStorage',{getItem:()=>{throw new Error('blocked');}});
  expect(readCache('express')).toBeNull();
});
