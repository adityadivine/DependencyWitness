import { useEffect, useRef, useState } from 'react';
import { fetchPackage, type PackageMetadata } from './registry';
import './app.css';
import { SiteHeader } from './components/SiteHeader';
import { RepositoryHistory } from './RepositoryHistory';
import { InvestigationLibrary } from './InvestigationLibrary';
import { compareVersions, readCache, writeCache } from './releaseTools';
export function App() {
  const [route, setRoute] = useState(() => typeof location === 'undefined' ? '' : location.hash);
  useEffect(() => {
    const update = () => setRoute(location.hash);
    window.addEventListener('hashchange', update);
    return () => window.removeEventListener('hashchange', update);
  }, []);
  return route === '#/investigations' ? <InvestigationLibrary /> : <PackageExplorer />;
}

function PackageExplorer() {
  const [name,setName] = useState('express');
  const [data,setData] = useState<PackageMetadata | null>(null);
  const [error,setError] = useState('');
  const [loading,setLoading] = useState(false);
  const [prereleases,setPrereleases] = useState(false);
  const [cached,setCached] = useState(false);
  const [sort,setSort] = useState('date');
  const [filter,setFilter] = useState('');
  const [page,setPage] = useState(0);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  async function search() {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setLoading(true); setError(''); setData(null); setCached(false); setPage(0); setFilter('');
    const timer = setTimeout(() => controller.abort(), 15000);
    try {
      const result = await fetchPackage(name,controller.signal);
      if (request.current === controller) { setData(result); writeCache(result); }
    } catch (e) {
      if (request.current === controller) {
        const fallback = controller.signal.aborted ? null : readCache(name.trim());
        if (fallback) { setData(fallback); setCached(true); }
        setError(controller.signal.aborted ? 'Request cancelled or timed out.' : e instanceof Error ? e.message : 'Request failed.');
      }
    } finally {
      clearTimeout(timer);
      if (request.current === controller) setLoading(false);
    }
  }
  const releases = data?.releases.filter(r => (prereleases || !r.version.split('+')[0]?.includes('-')) && r.version.includes(filter.trim())) ?? [];
  if (sort === 'version') releases.sort((a,b)=>compareVersions(b.version,a.version));
  const pageCount = Math.max(1,Math.ceil(releases.length/50));
  const currentPage = Math.min(page,pageCount-1);
  const visible = releases.slice(currentPage*50,currentPage*50+50);
  return <>
    <SiteHeader active="explorer" />
    <main className="shell">
    <section className="intro"><h1>Explore package history</h1><p>Every dependency has a history. Investigate its impact.</p></section>
    <form onSubmit={e => {e.preventDefault(); void search();}}><label htmlFor="package">npm package name</label><div className="search"><input id="package" value={name} onChange={e=>setName(e.target.value)} placeholder="@scope/package" required/><button type="submit">{loading ? 'Search again' : 'Explore package'}</button>{loading && <button type="button" className="btn-secondary" onClick={()=>request.current?.abort()}>Cancel</button>}</div></form>
    <div role="status">{loading ? 'Retrieving registry metadata…' : ''}</div>
    {error && <p role="alert">{error}</p>}
    {data && <section className="panel" aria-labelledby="package-heading"><h2 id="package-heading" style={{marginTop:0}}>{data.name}</h2>{cached && <p role="status">Cached snapshot: live retrieval failed. Data may be stale.</p>}<p>{data.description}</p><p className="source">Latest tag: <code>{data.latest ?? 'Unavailable'}</code> · {data.releases.length} releases · <a href={data.sourceUrl}>Registry source</a> · Retrieved {data.retrievedAt}</p><div className="controls-row"><label><input type="checkbox" checked={prereleases} onChange={e=>{setPrereleases(e.target.checked);setPage(0);}}/> Include prereleases</label><label>Sort releases <select value={sort} onChange={e=>{setSort(e.target.value);setPage(0);}}><option value="date">Publication date</option><option value="version">Semantic version</option></select></label><label>Filter versions <input value={filter} onChange={e=>{setFilter(e.target.value);setPage(0);}} placeholder="e.g. 4.18"/></label></div><p role="status">{releases.length} matching releases</p><div className="table" role="region" tabIndex={0} aria-label="Published releases"><table><thead><tr><th scope="col">Version</th><th scope="col">Published (UTC)</th></tr></thead><tbody>{visible.map(r=><tr key={r.version}><td>{r.version}</td><td>{r.publishedAt ?? 'Unavailable'}</td></tr>)}</tbody></table></div><nav className="pagination" aria-label="Release pages"><button type="button" disabled={currentPage===0} onClick={()=>setPage(currentPage-1)}>Previous</button><span>Page {currentPage+1} of {pageCount}</span><button type="button" disabled={currentPage+1>=pageCount} onClick={()=>setPage(currentPage+1)}>Next</button></nav>{!releases.length && <p>No releases match your filters.</p>}</section>}
    {data && <RepositoryHistory key={data.name} metadata={data}/>}
    {!data && !loading && !error && <p className="empty">Search for an npm package to inspect published releases, trace repository history, evaluate declared compatibility, and save evidence-backed investigations.</p>}
    <footer className="site-footer"><span>DependencyWitness · MIT License</span><span>Declared compatibility does not prove runtime compatibility.</span></footer>
  </main></>;
}
