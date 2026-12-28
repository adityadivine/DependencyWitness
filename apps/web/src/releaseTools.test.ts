import { expect,test } from 'vitest';
import { compareVersions } from './releaseTools';
test('orders numeric versions and prerelease identifiers',()=>{
  expect(['1.10.0','1.2.0','2.0.0-beta.10','2.0.0-beta.2','2.0.0'].sort(compareVersions)).toEqual(['1.2.0','1.10.0','2.0.0-beta.2','2.0.0-beta.10','2.0.0']);
  expect(compareVersions('1.0.0+one','1.0.0+two')).toBe(0);
});
