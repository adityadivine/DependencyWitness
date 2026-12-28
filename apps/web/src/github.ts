export interface Repository { owner:string; name:string }
export interface ManifestCommit { sha:string; committedAt:string }
export interface ManifestSnapshot extends ManifestCommit { path:string; sourceUrl:string; retrievedAt:string; declarations:Record<string,string> }
export function parseRepository(input:string):Repository {
  const match=/^(?:https:\/\/github\.com\/)?([A-Za-z0-9-]{1,39})\/([A-Za-z0-9_.-]{1,100})\/?$/.exec(input.trim());
  if(!match || ['.','..'].includes(match[2]!)) throw new Error('Enter a public GitHub owner/repository.');
  return {owner:match[1]!,name:match[2]!};
}
function object(value:unknown):Record<string,unknown>{
  if(!value || typeof value!=='object'||Array.isArray(value))throw new Error('Invalid GitHub response.');
  return value as Record<string,unknown>;
}
function base(repo:Repository):string {
  const valid=parseRepository(repo.owner+'/'+repo.name);
  return 'https://api.github.com/repos/'+valid.owner+'/'+valid.name;
}
export function manifestPath(path:string):string {
  if(path.length>512||path.split('/').some(p=>!p||p==='.'||p==='..'||!/^[A-Za-z0-9_.@-]+$/.test(p))||!path.endsWith('package.json'))throw new Error('Invalid manifest path.');
  return path.split('/').map(encodeURIComponent).join('/');
}
async function request(url:string,signal:AbortSignal):Promise<unknown>{
  const response=await fetch(url,{signal,credentials:'omit',cache:'no-store',headers:{Accept:'application/vnd.github+json'}});
  if(response.status===403||response.status===429)throw new Error('GitHub access denied or rate limit reached.');
  if(response.status===404)throw new Error('Repository or manifest not found.');
  if(!response.ok)throw new Error('GitHub request failed ('+response.status+').');
  return response.json();
}
export async function listManifestCommits(repo:Repository,path:string,signal:AbortSignal,page=1):Promise<ManifestCommit[]>{
  if(!Number.isInteger(page)||page<1||page>10)throw new Error('Invalid history page.');
  const data=await request(base(repo)+'/commits?path='+encodeURIComponent(manifestPath(path))+'&per_page=30&page='+page,signal);
  if(!Array.isArray(data)||data.length>30)throw new Error('Invalid commit history.');
  return data.map(value=>{
    const item=object(value), commit=object(item.commit), committer=object(commit.committer);
    if(typeof item.sha!=='string'||!/^[a-f0-9]{40}$/.test(item.sha)||typeof committer.date!=='string'||!Number.isFinite(Date.parse(committer.date)))throw new Error('Invalid commit metadata.');
    return {sha:item.sha,committedAt:committer.date};
  });
}
export async function fetchManifest(repo:Repository,path:string,commit:ManifestCommit,signal:AbortSignal):Promise<ManifestSnapshot>{
  if(!/^[a-f0-9]{40}$/.test(commit.sha))throw new Error('Expected exact commit SHA.');
  const url=base(repo)+'/contents/'+manifestPath(path)+'?ref='+commit.sha;
  const data=object(await request(url,signal));
  if(data.type!=='file'||data.encoding!=='base64'||typeof data.content!=='string'||typeof data.size!=='number'||data.size>1048576||data.content.length>1500000)throw new Error('Unsupported or oversized manifest.');
  const bytes=Uint8Array.from(atob(data.content.replace(/\s/g,'')),c=>c.charCodeAt(0));
  if(bytes.length!==data.size)throw new Error('Manifest size mismatch.');
  const manifest=object(JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes)));
  const declarations:Record<string,string>=Object.create(null);
  for(const category of ['dependencies','devDependencies','peerDependencies','optionalDependencies']){
    if(manifest[category]===undefined)continue;
    for(const [name,range] of Object.entries(object(manifest[category])))if(typeof range==='string')declarations[category+':'+name]=range;
  }
  return {...commit,path,sourceUrl:url,retrievedAt:new Date().toISOString(),declarations};
}
