import { type PackageMetadata, registryUrl } from './registry';
const pattern = /^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$/;
function numeric(a:string,b:string):number {
  return a.length-b.length || (a < b ? -1 : a > b ? 1 : 0);
}
export function compareVersions(a:string,b:string):number {
  const x=pattern.exec(a), y=pattern.exec(b);
  if (!x || !y) return x ? 1 : y ? -1 : a.localeCompare(b);
  for (let i=1;i<=3;i++) { const n=numeric(x[i]!,y[i]!); if(n) return n; }
  if (!x[4] || !y[4]) return x[4] ? -1 : y[4] ? 1 : 0;
  const p=x[4].split('.'),q=y[4].split('.');
  for(let i=0;i<Math.min(p.length,q.length);i++){
    const l=p[i]!,r=q[i]!;
    if(l===r) continue;
    const ln=/^\d+$/.test(l),rn=/^\d+$/.test(r);
    return ln&&rn ? numeric(l,r) : ln ? -1 : rn ? 1 : l<r ? -1 : 1;
  }
  return p.length-q.length;
}
const key='dependencywitness:registry:v1';
export function writeCache(data:PackageMetadata):void {
  try { const value=JSON.stringify(data); if(value.length<=1000000) localStorage.setItem(key,value); } catch { /* Storage is optional. */ }
}
export function readCache(name:string):PackageMetadata|null {
  try {
    const raw=localStorage.getItem(key);
    if(!raw || raw.length>1000000) return null;
    const d=JSON.parse(raw) as PackageMetadata;
    if(d.name!==name || d.sourceUrl!==registryUrl(name) || typeof d.description!=='string' || (d.latest!==null && typeof d.latest!=='string') || !Number.isFinite(Date.parse(d.retrievedAt)) || !Array.isArray(d.releases) || !d.releases.every(r=>typeof r.version==='string' && (r.publishedAt===null || typeof r.publishedAt==='string' && Number.isFinite(Date.parse(r.publishedAt))))) return null;
    return d;
  } catch { return null; }
}
