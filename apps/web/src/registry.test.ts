import { afterEach, expect, test, vi } from 'vitest';
import { fetchPackage, parseMetadata, registryUrl } from './registry';
test('encodes scoped package names and rejects URLs', () => {
  expect(registryUrl('@types/node')).toBe('https://registry.npmjs.org/%40types%2Fnode');
  expect(() => registryUrl('https://example.com')).toThrow();
});
test('preserves releases and missing dates without inventing evidence', () => {
  const result = parseMetadata({name:'demo',versions:{'1.0.0':{},'2.0.0':{}},time:{'1.0.0':'2020-01-01T00:00:00Z'},'dist-tags':{latest:'2.0.0'}},'demo',registryUrl('demo'));
  expect(result.releases).toEqual([{version:'1.0.0',publishedAt:'2020-01-01T00:00:00Z'},{version:'2.0.0',publishedAt:null}]);
  expect(result.latest).toBe('2.0.0');
});
test('rejects malformed or mismatched metadata', () => {
  expect(() => parseMetadata({name:'other'},'demo',registryUrl('demo'))).toThrow();
  expect(() => parseMetadata({name:'demo',versions:[]},'demo',registryUrl('demo'))).toThrow();
});

afterEach(()=>vi.unstubAllGlobals());
test('handles missing packages and rate limits',async()=>{
  const fetchMock=vi.fn().mockResolvedValueOnce(new Response(null,{status:404})).mockResolvedValueOnce(new Response(null,{status:429}));
  vi.stubGlobal('fetch',fetchMock);
  const signal=new AbortController().signal;
  await expect(fetchPackage('express',signal)).rejects.toThrow('Package not found');
  await expect(fetchPackage('express',signal)).rejects.toThrow('rate limit');
  expect(fetchMock).toHaveBeenCalledWith(registryUrl('express'),expect.objectContaining({signal,credentials:'omit'}));
});
test('propagates cancellation',async()=>{
  const controller=new AbortController();
  controller.abort();
  vi.stubGlobal('fetch',vi.fn().mockRejectedValue(new DOMException('Aborted','AbortError')));
  await expect(fetchPackage('express',controller.signal)).rejects.toMatchObject({name:'AbortError'});
});
