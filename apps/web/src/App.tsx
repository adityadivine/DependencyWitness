import { useEffect, useRef, useState } from 'react';
import { fetchPackage, type PackageMetadata } from './registry';
import './app.css';
export function App() {
  const [name,setName] = useState('express');
  const [data,setData] = useState<PackageMetadata | null>(null);
  const [error,setError] = useState('');
  const [loading,setLoading] = useState(false);
  const [prereleases,setPrereleases] = useState(false);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  async function search() {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setLoading(true); setError(''); setData(null);
    const timer = setTimeout(() => controller.abort(), 15000);
    try {
      const result = await fetchPackage(name,controller.signal);
      if (request.current === controller) setData(result);
    } catch (e) {
      if (request.current === controller) setError(controller.signal.aborted ? 'Request cancelled or timed out.' : e instanceof Error ? e.message : 'Request failed.');
    } finally {
      clearTimeout(timer);
      if (request.current === controller) setLoading(false);
    }
  }
  const releases = data?.releases.filter(r => prereleases || !r.version.split('+')[0]?.includes('-')) ?? [];
  return <main className="shell">
    <header><span className="brand">DependencyWitness</span><span className="tag">npm / Package explorer</span></header>
    <section className="intro"><h1>Explore package history</h1><p>Every dependency has a history. Investigate its impact.</p></section>
    <form onSubmit={e => {e.preventDefault(); void search();}}><label htmlFor="package">npm package name</label><div className="search"><input id="package" value={name} onChange={e=>setName(e.target.value)} placeholder="@scope/package" required/><button type="submit">{loading ? 'Search again' : 'Explore package'}</button>{loading && <button type="button" onClick={()=>request.current?.abort()}>Cancel</button>}</div></form>
    <div role="status">{loading ? 'Retrieving registry metadata…' : ''}</div>
    {error && <p role="alert">{error}</p>}
    {data && <section><h2>{data.name}</h2><p>{data.description}</p><p>Latest tag: {data.latest ?? 'Unavailable'} · {data.releases.length} releases</p><p className="source"><a href={data.sourceUrl}>Registry source</a> · Retrieved {data.retrievedAt}</p><label><input type="checkbox" checked={prereleases} onChange={e=>setPrereleases(e.target.checked)}/> Include prereleases</label><p>{releases.length} matching releases · ordered by publication date</p><div className="table"><table><thead><tr><th>Version</th><th>Published (UTC)</th></tr></thead><tbody>{releases.map(r=><tr key={r.version}><td>{r.version}</td><td>{r.publishedAt ?? 'Unavailable'}</td></tr>)}</tbody></table></div></section>}
    {!data && !loading && !error && <p className="empty">Search for a package to inspect its published releases. Compatibility analysis is not implemented yet.</p>}
  </main>;
}
