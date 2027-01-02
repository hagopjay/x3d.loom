// golden-picture control: every fault and twin in X_ITE, two moments each, N pages at a time
import {createRequire} from 'node:module'; import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path';
const {chromium}=createRequire(import.meta.url)('playwright');
const [xite,src,out,court]=process.argv.slice(2); const W=640,H=480; fs.mkdirSync(out,{recursive:true});
const T={'.js':'text/javascript','.x3d':'model/x3d+xml','.css':'text/css','.html':'text/html','.png':'image/png','.jpg':'image/jpeg','.json':'application/json','.wasm':'application/wasm','.wav':'audio/wav'};
const PAGE=`<!doctype html><meta charset="utf-8"><style>html,body{margin:0}</style><script src="/kit/x_ite.min.js"></script><x3d-canvas style="display:block;width:${W}px;height:${H}px"></x3d-canvas>`;
const srv=http.createServer((q,r)=>{const u=decodeURIComponent(q.url.split('?')[0]); if(u==='/page.html'){r.writeHead(200,{'content-type':'text/html'});return r.end(PAGE)}
 const root=u.startsWith('/kit/')?path.resolve(xite):path.resolve(src); const f=path.join(root,u.replace(/^\/(kit|src)\//,'')); if(!f.startsWith(root)||!fs.existsSync(f)||fs.statSync(f).isDirectory()){r.writeHead(404);return r.end()}
 r.writeHead(200,{'content-type':T[path.extname(f)]||'application/octet-stream'}); fs.createReadStream(f).pipe(r)});
await new Promise(r=>srv.listen(0,'127.0.0.1',r)); const base=`http://127.0.0.1:${srv.address().port}`;
const jobs=[]; for(const s of fs.readdirSync(path.join(src,court)).sort()) for(const n of fs.readdirSync(path.join(src,court,s)).sort()) if(/^(fault|twin)-\d+\.x3d$/.test(n)) jobs.push([s,n]);
const b=await chromium.launch(); let bad=0;
const run=async()=>{for(let j;j=jobs.shift();){const [s,n]=j,id=`${court}-${s.slice(4)}-${n.replace('.x3d','')}`; if(fs.existsSync(`${out}/${id}-b.png`)) continue; const p=await b.newPage({viewport:{width:W,height:H}});
 try{await p.goto(base+'/page.html');await p.waitForFunction(()=>window.X3D&&X3D.getBrowser());await p.evaluate(u=>Promise.race([X3D.getBrowser().loadURL(new X3D.MFString(u)),new Promise(r=>setTimeout(r,8000))]),`${base}/src/${court}/${s}/${n}`);
 await p.waitForTimeout(700);await p.screenshot({path:`${out}/${id}-a.png`});await p.waitForTimeout(1600);await p.screenshot({path:`${out}/${id}-b.png`});}catch(e){bad++;console.log(id,String(e).slice(0,120))} await p.close();}};
await Promise.all([run(),run(),run()]); console.log(court,b.version(),'failed',bad); await b.close(); srv.close();
