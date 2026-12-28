import { useEffect,useRef,useState } from 'react';
import { parseRepository,listManifestCommits,fetchManifest,type ManifestSnapshot } from './github';
import { compareSnapshots } from './history';
export function RepositoryHistory({packageName}:{packageName:string}){
 const [repo,setRepo]=useState(''),[path,setPath]=useState('package.json');
 const [snapshots,setSnapshots]=useState<ManifestSnapshot[]>([]),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const active=useRef<AbortController|null>(null);
 useEffect(()=>()=>active.current?.abort(),[]);
 async function investigate(){
   active.current?.abort();const controller=new AbortController();active.current=controller;
   setBusy(true);setError('');setSnapshots([]);
   const timer=setTimeout(()=>controller.abort(),45000);
   try{
     const repository=parseRepository(repo);
     const commits=await listManifestCommits(repository,path,controller.signal);
     for(const commit of commits.slice(0,10)){
       const snapshot=await fetchManifest(repository,path,commit,controller.signal);
       if(active.current!==controller)return;
       setSnapshots(previous=>[...previous,snapshot]);
     }
     if(!commits.length)setError('No manifest history found.');
   }catch(e){if(active.current===controller)setError(controller.signal.aborted?'History retrieval cancelled or timed out.':e instanceof Error?e.message:'History retrieval failed.');}
   finally{clearTimeout(timer);if(active.current===controller)setBusy(false);}
 }
 return <section className="history"><h2>Repository history</h2><p>Inspect up to 10 recent manifest commits for {packageName}. Declared ranges are not verified runtime compatibility.</p>
 <form onSubmit={e=>{e.preventDefault();void investigate();}}><label>Public GitHub repository<input required value={repo} onChange={e=>setRepo(e.target.value)} placeholder="owner/repository"/></label><label>Manifest path<input required value={path} onChange={e=>setPath(e.target.value)}/></label><button disabled={busy}>Investigate history</button>{busy&&<button type="button" onClick={()=>active.current?.abort()}>Cancel</button>}</form>
 <p role="status">{busy?'Retrieving history… ':''}{snapshots.length} snapshots retrieved</p>{error&&<p role="alert">{error} Partial results may be incomplete.</p>}
 {snapshots.length>0&&<div className="table"><table><thead><tr><th>Commit</th><th>Date</th><th>Declared ranges</th><th>Observed changes from older snapshot</th></tr></thead><tbody>{snapshots.map((s,i)=><tr key={s.sha}><td><a href={s.sourceUrl}>{s.sha.slice(0,8)}</a></td><td>{s.committedAt}</td><td>{Object.entries(s.declarations).filter(([k])=>k.slice(k.indexOf(':')+1)===packageName).map(([k,v])=><div key={k}>{k.split(':')[0]}: {v}</div>)}{!Object.keys(s.declarations).some(k=>k.slice(k.indexOf(':')+1)===packageName)&&'Not declared'}</td><td>{snapshots[i+1]?compareSnapshots(snapshots[i+1]!,s,packageName).map((c,j)=><div key={j}>{c.kind}: {c.before??'absent'} → {c.after??'absent'}</div>):'Older snapshot not retrieved'}</td></tr>)}</tbody></table></div>}</section>;
}
