import { marked } from './vendor/marked.js';

import { createGuide, searchGuide, searchContent, subjectRows, topicExamples, routeName, parentOf, folderRoute, upRoute, fileDirectory, directoryTarget, expandTree, pretty, stem, articleName, readingBody, isPrivate } from './guide.js?v=8';

let REPO, GH, API, RAW;
function repository(name){
  REPO=name;
  GH='https://github.com/'+REPO;
  API='https://api.github.com/repos/'+REPO;
  RAW='https://raw.githubusercontent.com/'+REPO;
}
repository('KSwordDEV/CSKF');
const $ = id => document.getElementById(id);
const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
};
const button = (text, cls, act) => { const n = el('button', cls, text); n.type = 'button'; n.onclick = act; return n; };
const link = (text, href) => { const n = el('a', '', text); n.href = href; n.target = '_blank'; n.rel = 'noopener noreferrer'; return n; };
const short = s => s ? s.slice(0, 8) : '空版本';
const date = s => new Date(s).toLocaleString('zh-CN', { dateStyle: 'medium', timeStyle: 'short' });
const pathUrl = p => p.split('/').map(encodeURIComponent).join('/');
const rawUrl = (sha, p) => RAW + '/' + sha + '/' + pathUrl(p);
const gitUrl = (sha, p) => GH + '/blob/' + sha + '/' + pathUrl(p);
const title = p => p.split('/').pop();
const imageRe = /\.(png|jpe?g|gif|webp|bmp|avif|svg)$/i;
const markdownRe = /\.(md|markdown)$/i;
const textRe = /(?:\.(?:md|markdown|txt|csv|tsv|json|jsonl|yaml|yml|toml|ini|cfg|conf|xml|html?|css|js|mjs|ts|tsx|jsx|py|rb|go|rs|c|cc|cpp|h|hpp|java|cs|sh|bash|ps1|bat|cmd|sql|log|rst|tex|lua|pl|php|vue|yara|yar|rules|zeek|rego|tf|dockerfile|svg)|(?:^|\/)(?:README|LICENSE|Makefile|Dockerfile|SHA256SUMS|\.gitignore|\.gitattributes))$/i;
const state={commits:[],map:new Map(),static:false,page:1,more:true,filter:'',current:null,
  mode:'home',route:{view:'home'},file:'',changes:null,changeFile:null,changeFilter:'',
  changeStatus:'',category:'',onlyChanges:true,viewSerial:0,historyCap:60};
const filesWide=matchMedia('(min-width: 800px)');
const directoryWide=matchMedia('(min-width: 1200px)');
const navigation={history:false,directory:directoryWide.matches,files:filesWide.matches&&!directoryWide.matches,changes:filesWide.matches};
const views=['home','routes','tasks','recent','search','files','read','changes'];
const recentKey='cskf.reading.v1';
let activeRecord=null, inputTimer, scrollTimer;
const dirname=parentOf;
const excluded=isPrivate;
const directory={dir:'',sha:'',serial:0,opened:new Set()};
let lastDepth=history.state?.depth||0;

function pushEntry(data,url){
  lastDepth=(history.state?.depth||0)+1;
  history.pushState({...data,depth:lastDepth},'',url);
}
function parentTarget(){
  if(navigation.directory&&(!directoryWide.matches||history.state?.browsing)){
    return directory.dir?{view:'files',dir:dirname(directory.dir)}:null;
  }
  const r=state.route;
  if(r.view==='home'&&!r.dir)return null;
  const target=upRoute(r);
  if(target.view==='files'&&navigation.directory&&directory.dir===target.dir){
    const parent=folderRoute(target.dir);
    if(parent.view!=='files')return parent;
    return {view:'files',dir:dirname(target.dir)};
  }
  return target;
}
function syncTravel(){
  const depth=history.state?.depth||0;
  $('go-back').disabled=!depth;
  $('go-forward').disabled=depth>=lastDepth;
  const up=parentTarget();
  $('go-up').disabled=!up;
  $('go-up').title=up?'上一级 · '+(up.dir?title(up.dir):({home:'主题首页',files:'全部文件',routes:'学习路线',tasks:'练习任务'})[up.view]):'上一级';
}


function syncNavigation(){
  const hasPanel=['read','changes'].includes(state.mode)&&!!$('file-navigator')?.childElementCount;
  const visible=hasPanel && (state.mode==='changes'?navigation.changes:navigation.files);
  const docked=directoryWide.matches&&navigation.directory;
  const overlay=navigation.history||(navigation.directory&&!docked)||(visible&&!filesWide.matches);
  document.body.dataset.filesOpen=String(visible);
  document.body.dataset.directoryDocked=String(docked);
  document.body.dataset.overlay=String(overlay);
  syncTravel();
  for(const kind of ['history','directory']){
    $(kind+'-panel').hidden=!navigation[kind];
    $(kind+'-toggle').setAttribute('aria-expanded',String(navigation[kind]));
  }
  $('main').inert=navigation.history||(navigation.directory&&!docked);
  $('primary').inert=overlay;
  $('directory-panel').inert=navigation.history;
  $('files-toggle').hidden=!hasPanel;
  $('files-toggle').setAttribute('aria-expanded',String(visible));
  $('files-toggle').title=state.mode==='changes'?'变更文件列表':'章节与同目录文章';
  $('files-toggle').textContent=state.mode==='changes'?'清单':'章节';
}
function setNavigation(which,open){
  if(open){
    if(which!=='history')navigation.history=false;
    if(which!=='directory'&&!directoryWide.matches)navigation.directory=false;
    if(which!=='files'&&!filesWide.matches)navigation.files=navigation.changes=false;
  }
  if(which==='files'&&state.mode==='changes')navigation.changes=open;
  else navigation[which]=open;
  syncNavigation();
}
function closeOverlays(){
  navigation.history=false;
  if(!directoryWide.matches)navigation.directory=false;
  if(!filesWide.matches)navigation.files=navigation.changes=false;
  syncNavigation();
}
function dismissOverlay(){
  const kind=navigation.history?'history':navigation.directory&&!directoryWide.matches?'directory':'files';
  closeOverlays();
  $(kind+'-toggle').focus({preventScroll:true});
}
$('history-toggle').onclick=()=>{
  setNavigation('history',!navigation.history);
  if(navigation.history){
    $('history-panel').querySelector('.active')?.scrollIntoView({block:'nearest'});
    if(filesWide.matches)$('history-filter').focus({preventScroll:true});
  }
};
$('close-history').onclick=dismissOverlay;
$('files-toggle').onclick=()=>setNavigation('files',document.body.dataset.filesOpen!=='true');
$('nav-backdrop').onclick=dismissOverlay;
$('directory-toggle').onclick=()=>{
  if(navigation.directory)setNavigation('directory',false);
  else openDirectory(directory.sha===state.current.sha&&directory.page===currentAddress()?directory.dir:fileDirectory(state.route));
};
$('close-directory').onclick=()=>{
  setNavigation('directory',false);
  $('directory-toggle').focus({preventScroll:true});
};
$('directory-root').onclick=()=>browseDirectory('','');
$('directory-filter').oninput=filterDirectory;
filesWide.addEventListener('change',e=>{
  navigation.files=e.matches&&!directoryWide.matches;
  navigation.changes=e.matches;
  syncNavigation();
});
directoryWide.addEventListener('change',e=>{
  navigation.directory=e.matches;
  navigation.files=!e.matches&&filesWide.matches;
  syncNavigation();
  if(e.matches&&state.current)renderDirectory(fileDirectory(state.route));
});
syncNavigation();

const requests = new Map();
async function json(url, options={}) {
  if (requests.has(url)) return requests.get(url);
  const p = fetch(url, { ...options, headers: url.startsWith(API) ? {Accept:'application/vnd.github+json'} : {} }).then(async r => {
    if (!r.ok) {
      if (r.status === 403 || r.status === 429) throw new Error('GitHub API 请求受限，请稍后重试；启用 Actions 构建索引后不依赖该 API。');
      throw new Error('读取失败（HTTP ' + r.status + '）');
    }
    return r.json();
  });
  requests.set(url,p);
  try { return await p; } catch(e) { requests.delete(url); throw e; }
}
function normalize(c) { return { sha:c.sha, date:c.commit.author.date, author:c.commit.author.name, message:c.commit.message, parents:c.parents.map(p=>p.sha), tree:c.commit.tree.sha }; }
function addCommits(items) { for (const c of items) if (!state.map.has(c.sha)) {state.map.set(c.sha,c);state.commits.push(c);} }
async function readHistory() {
  if (state.static || !state.more) return;
  const arr = await json(API + '/commits?sha=main&per_page=100&page=' + state.page);
  addCommits(arr.map(normalize));
  state.page++; state.more = arr.length === 100;
}
function renderHistory() {
  const q = state.filter.toLowerCase().trim();
  const items = state.commits.filter(c => [c.sha,c.message,c.author].join(' ').toLowerCase().includes(q));
  $('history-count').textContent = state.static || !state.more ? state.commits.length + ' 次提交' : state.commits.length + '+ 次提交';
  const list = $('history');
  list.replaceChildren();
  for (const c of items.slice(0,state.historyCap)) {
    const b = button('', 'commit'+(state.current?.sha===c.sha?' active':''), () => selectVersion(c.sha));
    b.setAttribute('aria-current',state.current?.sha===c.sha?'true':'false');
    const line = el('div','date'); line.append(el('code','',short(c.sha)),el('span','',date(c.date)),el('span','',c.author));
    b.append(el('strong','',c.message.split('\n')[0]),line); list.append(b);
  }
  if (!items.length) list.append(el('p','muted','没有匹配的已加载提交'));
  $('more-history').classList.toggle('hidden', items.length<=state.historyCap && (state.static||!state.more));
  $('more-history').textContent = items.length>state.historyCap?'显示更多提交':'继续读取历史';
  $('history-note').classList.toggle('hidden',state.static);
  $('history-note').textContent = state.static ? '' : '搜索范围：已加载提交';
}
async function getCommit(sha) {
  if (state.map.has(sha)) return state.map.get(sha);
  const c = normalize(await json(API + '/commits/' + encodeURIComponent(sha)));
  return c;
}
function parseRoute(){
  const h=new URLSearchParams(location.hash.slice(1));
  const view=views.includes(h.get('view'))?h.get('view'):(h.has('file')?'read':'home');
  const r={view,v:h.get('v')||state.latestSha};
  for(const key of ['file','dir','q','anchor','change','from']){
    if(h.get(key))r[key]=h.get(key);
  }
  return r;
}
function address(route){
  const params=new URLSearchParams({v:route.v||state.current?.sha||state.latestSha,view:route.view});
  for(const key of ['file','dir','q','anchor','change','from'])if(route[key])params.set(key,route[key]);
  return '#'+params.toString();
}
function currentAddress(){return address(state.route);}
function routeLink(label,route,cls='',options={}){
  const a=el('a',cls,label);a.href=address(route);
  a.onclick=event=>{
    if(event.button||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
    event.preventDefault();go(route,options);
  };
  return a;
}
function docLink(text,path,cls=''){return routeLink(text,{view:'read',file:path},cls);}
function updateHash(){
  if(state.mode!=='changes'||!state.changeFile)return;
  state.route.change=state.changeFile.path;
  updatePrimary();
  if(navigation.directory)renderDirectory(fileDirectory(state.route));
  if(location.hash!==currentAddress())history.replaceState(history.state,'',currentAddress());
}
function records(){
  try{
    const rows=JSON.parse(localStorage.getItem(recentKey)||'[]');
    return Array.isArray(rows)?rows.filter(r=>r && typeof r.file==='string'&&!excluded(r.file)&&/^[0-9a-f]{40}$/.test(r.v)&&typeof r.label==='string').slice(0,12):[];
  }catch{return [];}
}
function saveRecord(){
  if(!activeRecord)return;
  try{
    const old=records().filter(r=>r.file!==activeRecord.file||r.v!==activeRecord.v);
    localStorage.setItem(recentKey,JSON.stringify([{...activeRecord,y:Math.round(scrollY)},...old].slice(0,12)));
  }catch{/* Private browsing may disallow persistent storage. */}
}
function rememberPosition(){
  clearTimeout(scrollTimer);
  if(state.rendering)return;
  history.replaceState({...history.state,y:scrollY},'');
  saveRecord();
}
if('scrollRestoration' in history)history.scrollRestoration='manual';
addEventListener('scroll',()=>{clearTimeout(scrollTimer);scrollTimer=setTimeout(rememberPosition,180);},{passive:true});
addEventListener('pagehide',rememberPosition);
function showLoading(parent, s='正在读取…') { parent.replaceChildren(el('div','loading',s)); }
function showError(parent, error, retry) { const n=el('div','error',error.message||String(error)); if(retry){n.append(el('br'),button('重试','secondary',retry));}parent.replaceChildren(n); }
function toast(s){$('toast').textContent=s;$('toast').style.display='block';clearTimeout(toast.t);toast.t=setTimeout(()=>$('toast').style.display='none',2600);}
function svgIcon(name){
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
  svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');
  const add=(tag,attrs)=>{const n=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);svg.append(n);};
  if(name==='copy'){
    add('rect',{x:'8',y:'8',width:'11',height:'11',rx:'1.5'});
    add('path',{d:'M5 16H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h11a1 1 0 0 1 1 1v1'});
  }else if(name==='check'){
    add('path',{d:'m5 12 4.5 4.5L19 7'});
  }else if(name==='info'){
    add('circle',{cx:'12',cy:'12',r:'9'});
    add('path',{d:'M12 11v5M12 7.5v.5'});
  }
  return svg;
}
async function copyCommand(text,btn){
  try{
    await navigator.clipboard.writeText(text);
    btn.classList.add('copied');
    btn.title='已复制';btn.setAttribute('aria-label','已复制命令');
    const current=btn.querySelector('svg');if(current)current.replaceWith(svgIcon('check'));
    clearTimeout(btn.copyTimer);
    btn.copyTimer=setTimeout(()=>{
      btn.classList.remove('copied');
      btn.title='复制命令';btn.setAttribute('aria-label','复制命令');
      const icon=btn.querySelector('svg');if(icon)icon.replaceWith(svgIcon('copy'));
    },1600);
    toast('已复制命令');
  }catch{toast('复制失败，请手动选择命令');}
}
async function copyAddress(){
  try{await navigator.clipboard.writeText(new URL(currentAddress(),location.href).href);toast('已复制链接');}
  catch{toast('请复制浏览器地址栏中的链接');}
}
function selectVersion(sha){
  const r={...state.route,v:sha};
  delete r.change;
  if(r.view==='recent')r.view='home';
  go(r,{keepDirectory:navigation.directory?directory.dir:null});
}
function updateToolbar(keepInput){
  const c=state.current, latest=c.sha===state.latestSha, diff=state.mode==='changes';
  document.body.dataset.view=state.mode;
  $('sha').textContent=short(c.sha);
  $('version-short').textContent=latest?'最新':short(c.sha);
  $('history-toggle').title=short(c.sha)+' · '+c.message.split('\n')[0];
  $('commit-title').textContent=c.message.split('\n')[0];
  $('commit-meta').textContent=c.author+' · '+date(c.date);
  $('commit-link').href=GH+'/commit/'+c.sha;
  $('latest').classList.toggle('hidden',!latest);
  document.querySelector('.version-head').hidden=!diff;
  $('changes-tab').setAttribute('aria-pressed',String(diff));
  updatePrimary();
  $('past-version').hidden=latest||diff;
  if(!latest&&!diff)$('past-version').replaceChildren(
    link(short(c.sha),GH+'/commit/'+c.sha),el('span','',c.message.split('\n')[0]),
    button('回到最新','plain',()=>selectVersion(state.latestSha)));
  if(!keepInput)$('find').value=state.mode==='search'?state.route.q||'':'';
  syncNavigation();
}
async function go(target,{replace=false,pop=false,y=0,initial=false,keepInput=false,keepDirectory=null}={}){
  const request={...target,v:target.v||state.current?.sha||state.latestSha};
  const {page:r,folder}=directoryTarget(request,state.current?.sha,initial||pop||replace);
  if(!r)return browseDirectory(folder);
  const restore=pop||initial?history.state?.directory:null;
  if(folder!==null)history.replaceState({...history.state,browsing:true,directory:folder},'',address(r));
  clearTimeout(inputTimer);clearTimeout(scrollTimer);
  if(!initial&&!pop)rememberPosition();
  if(pop)saveRecord();
  if(!keepInput)$('find').blur();
  if(!pop&&!initial){
    const directoryPath=navigation.directory&&(r.from==='files'||history.state?.browsing)?directory.dir:null;
    history.replaceState({...history.state,directory:directoryPath,expanded:directoryPath==null?null:[...directory.opened]},'');
    const url=address(r);
    if(!replace&&location.hash!==url)pushEntry({y},url);
    else history.replaceState({y,depth:history.state?.depth||0},'',url);
  }
  activeRecord=null;
  closeOverlays();
  state.rendering=true;
  const serial=++state.viewSerial, box=$('workspace');
  box.setAttribute('aria-busy','true');
  try{
    if(!/^[a-f0-9]{7,40}$/i.test(r.v))throw new Error('无效的版本号');
    const c=await getCommit(r.v);
    if(serial!==state.viewSerial)return;
    if(!state.map.has(c.sha)){state.map.set(c.sha,c);state.commits.unshift(c);}
    const changed=c.sha!==state.current?.sha;
    if(changed||r.view!=='changes'){
      state.changes=null;state.changeFilter='';state.changeStatus='';state.category='';
    }
    state.current=c;state.mode=r.view;r.v=c.sha;state.route=r;
    state.file=r.file||'README.md';state.changeFile=r.change?{path:r.change}:null;
    if(changed)renderHistory();
    updateToolbar(keepInput);
    document.title='知识库';
    if(r.view!=='search'||!state.guide)showLoading(box);
    if(folder!==null||restore!=null)openDirectory(folder??restore,history.state?.expanded);
    else if(navigation.directory)renderDirectory(keepDirectory??fileDirectory(r));
    if(r.view==='read')await renderReader(box,serial);
    else if(r.view==='changes')await renderChanges(box,serial);
    else await renderGuide(box,serial);
    if(serial!==state.viewSerial)return;
    const trail=box.querySelector('.path-bar .breadcrumbs');
    if(trail)trail.scrollLeft=trail.scrollWidth;
    if(y>0)window.scrollTo(0,y);
    else if(r.anchor&&r.view==='read'){
      const node=[...box.querySelectorAll('article [data-anchor]')].find(n=>n.dataset.anchor===decodeSafe(r.anchor));
      if(node)node.scrollIntoView();else window.scrollTo(0,0);
    }else window.scrollTo(0,0);
    saveRecord();
  }catch(e){
    if(serial!==state.viewSerial)return;
    showError(box,e,()=>go(r,{replace:true}));
    box.append(routeLink('返回知识库',{view:'home',v:state.latestSha},'recovery'));
  }finally{
    if(serial===state.viewSerial){box.setAttribute('aria-busy','false');state.rendering=false;syncNavigation();}
  }
}
function startSearch(){
  const input=$('find'),q=input.value.trim();
  if(!state.current)return;
  if(!q){
    if(state.mode==='search')leaveSearch();
    return;
  }
  const same=state.mode==='search';
  go({view:'search',q,dir:same?state.route.dir:''},{replace:same,keepInput:true});
}
function leaveSearch(){
  if(history.state?.depth)history.back();
  else go({view:'home'},{replace:true});
}
$('find').oninput=e=>{
  clearTimeout(inputTimer);
  if(!e.isComposing)inputTimer=setTimeout(startSearch,140);
};
$('find').onkeydown=e=>{
  if(e.key==='Enter'&&!e.isComposing){e.preventDefault();clearTimeout(inputTimer);startSearch();$('find').blur();}
};
$('find').onfocus=closeOverlays;
document.addEventListener('keydown',e=>{
  if(e.isComposing||$('sponsor').open)return;
  if(e.key==='Escape'){
    if(document.body.dataset.overlay==='true'){e.preventDefault();dismissOverlay();return;}
    if(navigation.directory&&$('directory-panel').contains(e.target)){$('close-directory').click();return;}
    if(state.mode==='search')leaveSearch();
    else $('find').blur();
  }
  const editing=e.target.matches('input,textarea,[contenteditable]');
  if((e.key==='/'&&!editing&&!e.ctrlKey&&!e.metaKey&&!e.altKey)||((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k')){
    e.preventDefault();$('find').focus();$('find').select();
  }
});
$('brand').onclick=e=>{
  if(!state.current||e.button||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
  e.preventDefault();
  go({view:'home'});
};
$('go-back').onclick=()=>{if(history.state?.depth)history.back();};
$('go-forward').onclick=()=>{if((history.state?.depth||0)<lastDepth)history.forward();};
$('go-up').onclick=()=>{
  const target=parentTarget();
  if(target?.view==='files'&&navigation.directory&&directory.dir&&target.dir===dirname(directory.dir)){
    browseDirectory(target.dir,directory.dir);
  }else if(target)go(target);
};
$('changes-tab').onclick=()=>{
  if(state.current&&state.mode!=='changes')go({view:'changes'});
};
$('copy-link').onclick=copyAddress;
window.addEventListener('popstate',()=>{
  if(!state.latestSha)return;
  const target=parseRoute(),entry=history.state;
  lastDepth=Math.max(lastDepth,entry?.depth||0);
  // Consecutive folder visits share one URL. Leave the document and its scroll untouched.
  if(entry?.directory!=null&&address(target)===currentAddress()&&!state.rendering){
    openDirectory(entry.directory,entry.expanded);
    return;
  }
  go(target,{pop:true,y:entry?.y||0});
});

async function tree(sha) {
  if (state.static) return json('./data/trees/'+sha+'.json');
  const o=await json(API+'/git/trees/'+sha);
  if(o.truncated)throw new Error('此目录超过 GitHub API 单次返回上限。请启用 Actions 构建静态索引。');
  return o.tree.filter(e=>e.type==='tree'||(e.type==='blob'&&e.mode!=='120000')).map(e=>({name:e.path,type:e.type,sha:e.sha,size:e.size}));
}
async function dirEntries(commit,directory){
  let nodes=await tree(commit.tree);
  for(const part of directory.split('/').filter(Boolean)){
    const t=nodes.find(n=>n.name===part&&n.type==='tree');
    if(!t)throw new Error('该目录在此版本不存在');
    nodes=await tree(t.sha);
  }
  return publicEntries(nodes,directory);
}
function publicEntries(nodes,directory){
  return nodes.filter(n=>!excluded(directory+'/'+n.name)).sort((a,b)=>a.type===b.type?a.name.localeCompare(b.name,'zh-CN'):a.type==='tree'?-1:1);
}
async function guideFor(c){
  if(state.guide?.sha===c.sha)return state.guide;
  let data={},limited=false;
  if(c.guide){
    data=await json('./data/guides/'+c.guide+'.json');
  }else{
    // A branch-only deployment has no build output. Use one tree query, never crawl articles.
    const result=await json(API+'/git/trees/'+c.tree+'?recursive=1');
    limited=!!result.truncated;
    for(const e of result.tree){
      if(e.type!=='blob'||e.mode==='120000'||!markdownRe.test(e.path)||excluded(e.path))continue;
      if(!/^(知识库|学习任务|项目文档)\//.test(e.path))continue;
      (data[dirname(e.path)]??=[]).push([title(e.path),'']);
    }
  }
  const guide={...createGuide(data),sha:c.sha,limited};
  if(c.sha===state.current.sha)state.guide=guide;
  return guide;
}
function breadcrumbs(dir,raw=false){
  const nav=el('nav','breadcrumbs');nav.setAttribute('aria-label','当前位置');
  nav.append(routeLink(raw?'全部文件':'首页',raw?{view:'files'}:{view:'home'}));
  let path='';
  for(const part of dir.split('/').filter(Boolean)){
    path+=(path?'/':'')+part;
    if(!raw&&path==='知识库')continue;
    const next=raw?{view:'files',dir:path}:folderRoute(path);
    nav.append(el('span','sep','/'),routeLink(pretty(part),next));
  }
  return nav;
}
function pathBar(dir){
  const r=state.route,bar=el('div','path-bar');
  const trail=breadcrumbs(dir,r.view==='files'||r.from==='files');
  if(r.file==='README.md')trail.append(el('span','sep','/'),el('span','','项目说明'));
  bar.append(trail);
  return bar;
}
function readerLabel(d){
  if(!d.index)return d.label;
  if(/^README$/i.test(d.label)||d.label==='目录')return pretty(title(d.dir))+'导读';
  return d.label;
}
function updatePrimary(){
  const r=state.route,nav=$('primary');
  $('brand').href=address({view:'home'});
  $('directory-toggle').disabled=false;
  nav.replaceChildren();
  const dir=fileDirectory(r);
  const current=r.view==='read'?folderRoute(dir).view:r.view;
  for(const [view,label] of [['home','主题首页'],['routes','学习路线'],['tasks','练习任务'],['recent','最近阅读']]){
    const a=routeLink(label,{view});
    if(view===current)a.setAttribute('aria-current','page');
    nav.append(a);
  }
}
function footer(){
  const foot=el('nav','guide-foot');foot.setAttribute('aria-label','项目');
  const win=el('a','mobile-tool','Winbindex');win.href='./winbindex/';
  if(state.mode!=='home'||state.route.dir)foot.append(win);
  foot.append(docLink('项目说明 · README','README.md'),routeLink('项目文档',folderRoute('项目文档')),link('GitHub ↗',GH));
  return foot;
}
function resumeLink(record,showVersion=false){
  const a=routeLink('',{view:'read',file:record.file,v:record.v},'recent-link',{y:record.y||0});
  a.append(el('span','',record.label));
  if(showVersion)a.append(el('small','',short(record.v)+' · '+(dirname(record.file)||'根目录')));
  else if(record.v!==state.latestSha)a.append(el('small','',short(record.v)));
  return a;
}
function winbindexCard(){
  const a=el('a','topic-card winbindex-card');
  a.href='./winbindex/';
  a.append(el('strong','','Winbindex'),el('span','topic-meta','按版本下载 Windows 二进制文件'));
  const arrow=el('span','topic-arrow','→');
  arrow.setAttribute('aria-hidden','true');
  a.append(arrow);
  return a;
}
function topicGrid(folders,withExamples=false){
  const grid=el('div','topic-grid');
  for(const folder of folders){
    const card=routeLink('',folderRoute(folder.dir),'topic-card');
    const name=pretty(folder.name);
    const meta=el('span','topic-meta',folder.count+' 篇');
    const examples=withExamples?topicExamples(folder):'';
    if(examples)meta.append(el('span','topic-examples',examples));
    const arrow=el('span','topic-arrow','→');
    arrow.setAttribute('aria-hidden','true');
    card.setAttribute('aria-label',name);
    card.append(el('strong','',name),meta,arrow);
    grid.append(card);
    if(withExamples&&folder.name==='Windows')grid.append(winbindexCard());
  }
  if(withExamples&&!grid.querySelector('.winbindex-card'))grid.append(winbindexCard());
  return grid;
}
function homePanel(box,guide){
  const intro=$('home-intro').content.cloneNode(true);
  const donate=intro.querySelector('[data-sponsor]');
  const dialog=$('sponsor');
  if(donate.dataset.sponsor&&dialog.showModal){
    donate.setAttribute('aria-haspopup','dialog');
    donate.onclick=event=>{
      if(event.button||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
      event.preventDefault();
      dialog.querySelector('img').src=donate.dataset.sponsor;
      dialog.showModal();
    };
    dialog.querySelector('button').onclick=()=>dialog.close();
    dialog.onclick=e=>{if(e.target===dialog)dialog.close();};
  }
  box.prepend(intro);
  const latestRead=records().find(r=>r.v===state.current.sha||state.current.sha===state.latestSha);
  if(latestRead){
    const resume=el('div','continue-reading');
    resume.append(el('span','muted','继续阅读'),resumeLink(latestRead));
    box.append(resume);
  }
  const folders=subjectRows(guide).flatMap(([,rows])=>rows);
  if(folders.length)box.append(topicGrid(folders,true));
  else box.append(el('p','empty','这个版本没有可用的主题目录。'));
}
function resultRow(d,context=true){
  const a=docLink('',d.path,'result');
  a.append(el('span','result-title',readerLabel(d)));
  if(context){
    const trail=d.dir.replace(/^知识库\//,'').replaceAll('/',' › ');
    a.append(el('small','result-dir',trail));
  }
  return a;
}
function pagesList(items,context=true){
  const list=el('div','result-list');
  let count=0;
  function append(){
    const limit=count?count+45:Math.min(items.length,Math.max(45,history.state?.shown||0));
    for(const d of items.slice(count,limit))list.append(resultRow(d,context));
    count=limit;
    if(count<items.length){
      const more=button('再显示 '+Math.min(45,items.length-count)+' 篇','secondary',()=>{more.remove();append();history.replaceState({...history.state,shown:count},'');});
      list.append(more);
    }
  }
  append();
  return list;
}
function renderFolder(box,guide,dir){
  const folder=guide.folders.get(dir);
  box.append(pathBar(dir));
  const head=el('div','page-line');
  head.append(el('h1','',pretty(title(dir))));
  box.append(head);
  if(!folder){
    box.append(el('p','empty','这个版本中没有该主题的公开文章。'));
    return;
  }
  const overview=folder.pages.find(d=>d.index);
  if(overview){
    const intro=docLink('阅读概览',overview.path,'overview');
    if(overview.label!==title(dir))intro.append(el('span','',overview.label));
    box.append(intro);
  }
  const grid=topicGrid(folder.children);
  if(dir==='知识库/Windows'||dir==='知识库/二进制')grid.prepend(winbindexCard());
  if(grid.children.length)box.append(grid);
  const articles=folder.pages.filter(d=>!d.index);
  if(articles.length)box.append(pagesList(articles,false));
}
function routePanel(box,guide){
  const list=el('div','route-list');
  for(const d of guide.routes){
    const name=routeName(stem(d.name)),a=docLink('',d.path,'result');
    a.append(el('span','result-title',name));
    if(d.label!==stem(d.name)&&d.label!==name)a.append(el('small','result-dir',d.label));
    list.append(a);
  }
  if(!guide.routes.length)list.append(el('p','empty','这个版本还没有学习路线。'));
  box.append(list);
}
function taskPanel(box,guide){
  const topics=[
    ['主机、日志与检测',/Linux|Windows|日志|journal|检测|快照|采证|Sigma|osquery|事件|流量|登录|HTTP/i],
    ['云、容器与供应链',/容器|ConfigMap|Kubernetes|CI\b|SBOM|入站来源|云服务/i],
    ['授权与 AI 应用',/权限|授权|Rego|RAG|租户|代理|上下文|检索/i],
    ['其他任务',/.*/]
  ];
  const grid=el('div','subjects');
  const groups=topics.map(()=>[]);
  for(const d of guide.tasks){
    const n=topics.findIndex(([,re])=>re.test(d.name));
    groups[n].push(d);
  }
  groups.forEach((items,i)=>{
    if(!items.length)return;
    const section=el('section','subject-group');
    section.append(el('h2','',topics[i][0]),pagesList(items,false));grid.append(section);
  });
  if(!guide.tasks.length)box.append(el('p','empty','这个版本还没有练习任务。'));
  box.append(grid);
}
function recentPanel(box){
  const rows=records();
  if(!rows.length){box.append(el('p','empty','阅读过的文章会保存在当前浏览器中。'));return;}
  const head=el('div','page-line');
  head.append(el('span','muted','仅保存在当前浏览器'),button('清空记录','plain',()=>{
    try{localStorage.removeItem(recentKey);go({view:'recent'},{replace:true});}
    catch{toast('无法访问浏览器存储');}
  }));
  box.append(head);
  for(const r of rows)box.append(resumeLink(r,true));
}
let searchIndexPromise=null;
function loadSearchIndex(){
  if(!searchIndexPromise)searchIndexPromise=json('./data/search.json',{cache:'no-cache'}).catch(()=>null);
  return searchIndexPromise;
}
const isCommandCard=h=>/(?:^|\/)[^/]*命令卡(?:\/|$)/.test(h.p);
const commandCardTitle=t=>String(t||'').replace(/\s*[（(]\s*R-[A-Za-z0-9-]+\s*[）)]\s*$/,'').trim();
function snippetCommand(line){
  const inline=line.match(/^`([^`\n]+)`$/);
  if(inline)return inline[1];
  if(/^(?:条件|作用)[：:]/.test(line)||/[\u3400-\u9fff]/.test(line))return '';
  const bare=line.replace(/^\$\s+/,'').trim();
  return /^[A-Za-z0-9_./~\\$'"=+-]/.test(bare)?bare:'';
}
function commandSnippetNode(snippet,sha,path){
  const box=el('div','hit-snippet command-snippet');
  for(const raw of String(snippet).split(/\r?\n/)){
    const line=raw.trim().replace(/^\s*(?:[-*+•]|\d+[.)、])\s+/,'');if(!line)continue;
    const command=snippetCommand(line);
    const row=el('div',command?'snippet-line command-row':'snippet-line');
    row.append(renderMarkdown(line,sha,path,'search'));
    if(command){
      const copy=button('','copy-command',()=>copyCommand(command,copy));
      copy.title='复制命令';copy.setAttribute('aria-label','复制命令');
      copy.append(svgIcon('copy'));
      row.append(copy);
    }
    box.append(row);
  }
  return box;
}
function commandCardRow(h,ref){
  const row=el('div','result search-hit command-card');
  const head=el('div','search-hit-head');
  const link=routeLink('',{view:'read',file:h.p,v:ref},'card-link');
  link.append(el('span','result-title',commandCardTitle(h.t||h.p.split('/').pop())||h.p.split('/').pop()));
  head.append(link);
  if(h.c){
    const meta=el('span','card-meta');
    const trigger=button('','card-meta-trigger',()=>{
      const open=meta.classList.toggle('open');
      trigger.setAttribute('aria-expanded',String(open));
    });
    trigger.setAttribute('aria-label','查看命令卡元数据');
    trigger.setAttribute('aria-expanded','false');
    trigger.title='命令卡元数据';
    trigger.append(svgIcon('info'));
    const bubble=el('span','card-meta-bubble');
    bubble.setAttribute('role','tooltip');
    for(const part of String(h.c).split('｜')){
      const text=part.trim();if(!text)continue;
      const item=el('span','meta-row');
      item.append(renderMarkdown(text,ref,h.p,'search'));
      bubble.append(item);
    }
    meta.append(trigger,bubble);
    head.append(meta);
  }
  row.append(head);
  if(h.snippet)row.append(commandSnippetNode(h.snippet,ref,h.p));
  return row;
}
async function searchPanel(box,guide,r){
  const query=r.q||'';
  const index=await loadSearchIndex();
  const hits=searchGuide(guide,query);
  const content=index?searchContent(index,query):[];
  const scopeOf=path=>path.startsWith('知识库/')?path.split('/').slice(0,2).join('/'):path.split('/')[0];
  const groups=new Map();
  for(const d of hits){
    const key=d.dir.startsWith('知识库/')?d.dir.split('/').slice(0,2).join('/'):d.dir.split('/')[0];
    groups.set(key,(groups.get(key)||0)+1);
  }
  for(const h of content)groups.set(scopeOf(h.p),(groups.get(scopeOf(h.p))||0)+1);
  const selected=groups.has(r.dir)?r.dir:'';
  const inScope=path=>!selected||path===selected||path.startsWith(selected+'/');
  const filtered=selected?hits.filter(d=>inScope(d.dir)):hits;
  const matched=selected?content.filter(h=>inScope(h.p)):content;
  const head=el('div','page-line');
  head.append(el('h1','',(filtered.length+matched.length)+' 条匹配'));
  box.append(head);
  const showTool=/^(winbindex|windows|windows\s*二进制(文件)?(下载)?|二进制文件下载|dll|exe|sys)$/i.test(query);
  if(showTool)box.append(winbindexCard());
  if(!filtered.length&&!matched.length){
    if(!showTool)box.append(el('p','empty',query?'没有匹配的标题、命令或正文。试试更短的关键词、英文工具名或常见别名（如“Windows 版本”“系统版本”）。':'输入关键词开始检索。'));
    return;
  }
  if(groups.size>1){
    const filters=el('nav','filters');filters.setAttribute('aria-label','筛选搜索结果');
    for(const [scope,count] of [['',filtered.length+matched.length],...groups]){
      const a=routeLink((scope?pretty(title(scope)):'全部')+' '+count,{view:'search',q:query,dir:scope},'',{replace:true});
      if(scope===selected)a.setAttribute('aria-current','true');
      filters.append(a);
    }
    box.append(filters);
  }
  if(matched.length){
    box.append(el('h2','search-section','命令与正文匹配 · '+matched.length+' 条'));
    if(index&&index.ref&&state.current&&index.ref!==state.current.sha)
      box.append(el('p','muted','命令与正文索引基于最新提交 '+short(index.ref)+'，点击将打开该版本的文档。'));
    const list=el('div','result-list search-hits');
    for(const h of matched.slice(0,60)){
      if(isCommandCard(h)){list.append(commandCardRow(h,index.ref));continue;}
      const a=routeLink('',{view:'read',file:h.p,v:index.ref},'result search-hit');
      a.append(el('span','result-title',h.t||h.p.split('/').pop()));
      const meta=el('small','result-dir',h.p.replace(/^知识库\//,''));
      if(h.c)meta.append(el('span','search-card',h.c));
      a.append(meta);
      if(h.snippet)a.append(el('code','hit-snippet',h.snippet));
      list.append(a);
    }
    box.append(list);
  }
  if(filtered.length){
    if(matched.length)box.append(el('h2','search-section','标题与路径匹配 · '+filtered.length+' 篇'));
    box.append(pagesList(filtered));
  }
}
async function renderGuide(parent,serial){
  const r=state.route,box=el('div','guide');
  if(r.view==='recent'){
    recentPanel(box);
  }else{
    const guide=await guideFor(state.current);
    if(serial!==state.viewSerial)return;
    if(guide.limited)box.append(el('p','muted','GitHub 仅返回部分目录，导航和搜索结果可能不完整。'));
    if(r.view==='search'){await searchPanel(box,guide,r);if(serial!==state.viewSerial)return;}
    else if(r.dir)renderFolder(box,guide,r.dir);
    else{
      if(r.view==='routes')routePanel(box,guide);
      else if(r.view==='tasks')taskPanel(box,guide);
      else homePanel(box,guide);
    }
  }
  box.append(footer());parent.replaceChildren(box);
  document.title=(r.q||title(r.dir||'')||({routes:'学习路线',tasks:'练习任务',recent:'最近阅读'})[r.view]||'主题导航')+' · 知识库';
}
function filterDirectory(){
  const list=$('directory-list'),query=$('directory-filter').value.trim().toLowerCase();
  const empty=list.querySelector('.empty');
  if(!empty)return;
  // Keep the chain of parents above each match.
  let shown=0;
  for(const item of [...list.querySelectorAll('li')].reverse()){
    const row=item.firstElementChild;
    const match=!query||row.textContent.toLowerCase().includes(query);
    item.hidden=!match&&!item.querySelector('li:not([hidden])');
    if(!item.hidden)shown++;
  }
  empty.hidden=shown>0;
  empty.textContent=query?'已展开的目录中没有匹配项。':'此目录没有公开文件。';
}
function browseDirectory(dir,fold=null){
  const expanded=expandTree(directory.opened,dir,fold);
  if(!navigation.directory||directory.dir!==dir||fold!==null){
    const previous=navigation.directory?directory.dir:null;
    history.replaceState({...history.state,directory:previous,expanded:[...directory.opened],y:scrollY},'');
    pushEntry({directory:dir,browsing:true,expanded:[...expanded],y:scrollY},location.href);
  }
  openDirectory(dir,expanded,fold??dir);
}
function openDirectory(dir,expanded,focus){
  clearTimeout(inputTimer);
  $('find').blur();
  setNavigation('directory',true);
  renderDirectory(dir,expanded,focus);
  if(!directoryWide.matches&&focus===undefined)$('close-directory').focus({preventScroll:true});
}
async function renderDirectory(dir,expanded,focus){
  const commit=state.current;
  if(!commit||!navigation.directory)return;
  const serial=++directory.serial;
  const list=$('directory-list'),filter=$('directory-filter');
  const changed=directory.sha!==commit.sha;
  const top=changed?0:list.scrollTop;
  const selected=state.mode==='read'?state.file:state.mode==='changes'?state.changeFile?.path:'';
  if(changed||focus!==undefined||directory.page!==currentAddress())filter.value='';
  if(changed)showLoading(list);
  directory.sha=commit.sha;
  directory.dir=dir;
  directory.page=currentAddress();
  directory.opened=expandTree(expanded??(changed?[]:directory.opened),dir);
  syncTravel();
  const icons=$('tree-icons').content;
  let current,focused,folderRow;
  async function branch(parent,sha){
    const entries=publicEntries(await tree(sha),parent);
    const group=el('ul');
    if(serial!==directory.serial)return group;
    if(!parent&&changed&&!expanded&&!dir&&!selected&&entries.some(e=>e.type==='tree'&&e.name==='知识库')){
      directory.opened.add('知识库');
    }
    const pending=[];
    for(const entry of entries){
      const path=(parent?parent+'/':'')+entry.name;
      const item=el('li'),folder=entry.type==='tree';
      const open=folder&&directory.opened.has(path);
      const row=folder?button('','file-row folder',()=>open?browseDirectory(parent,path):browseDirectory(path)):
        routeLink('',{view:'read',file:path,from:'files'},'file-row');
      row.append(icons.querySelector(folder?'.folder-icon':'.file-icon').cloneNode(true),el('span','',entry.name));
      item.append(row);
      group.append(item);
      if(folder){
        row.setAttribute('aria-expanded',String(open));
        if(open)pending.push(branch(path,entry.sha).then(children=>item.append(children)).catch(error=>{
          const message=el('div');
          showError(message,error,()=>renderDirectory(dir));
          item.append(message);
        }));
      }
      if(path===focus)focused=row;
      if(path===dir)folderRow=row;
      if(path===selected){
        current=row;
        row.setAttribute('aria-current','page');
      }
    }
    await Promise.all(pending);
    return group;
  }
  try{
    const root=await branch('',commit.tree);
    if(serial!==directory.serial||commit.sha!==state.current?.sha)return;
    list.replaceChildren(root,el('p','empty'));
    filterDirectory();
    list.scrollTop=focus===''?0:top;
    if(focused)focused.focus({preventScroll:true});
    const target=focus===undefined?(current||folderRow):focused;
    if(target){
      const row=target.getBoundingClientRect(),panel=list.getBoundingClientRect();
      if(row.top<panel.top||row.bottom>panel.bottom)list.scrollTop+=row.top-panel.top-list.clientHeight/3;
    }
  }catch(e){
    if(serial===directory.serial)showError(list,e,()=>renderDirectory(dir));
  }
}

async function renderReader(parent,serial){
  const c=state.current,path=state.file,dir=dirname(path),from=state.route.from;
  if(excluded(path))throw new Error('该路径未公开。');
  let entries;
  // A catalog hit already contains the public siblings, even for deep folders.
  const catalog=state.guide?.sha===c.sha?state.guide:null;
  if(catalog?.paths.has(path)){
    entries=catalog.folders.get(dir).pages.map(d=>({name:d.name,type:'blob',label:readerLabel(d)}));
  }else try{entries=await dirEntries(c,dir);}
  catch(e){if(e.message!=='该目录在此版本不存在')throw e;entries=[];}
  if(serial!==state.viewSerial)return;
  const entry=entries.find(e=>e.name===title(path));
  if(entry?.type==='tree'){
    return go(state.route.from==='files'?{view:'files',dir:path}:folderRoute(path),{replace:true});
  }
  if(!entry||entry.type!=='blob'){
    const empty=el('div','guide');
    empty.append(breadcrumbs(dir),el('p','empty','此版本没有「'+title(path)+'」。'),
      routeLink('浏览此版本的主题',{view:'home'}));
    parent.replaceChildren(empty);return;
  }
  const layout=el('div','reader-layout'),side=el('aside','panel file-navigator'),doc=el('section','panel');
  side.id='file-navigator';side.setAttribute('aria-label','阅读目录');
  const bar=pathBar(dir);
  const tools=el('div','doc-actions');
  tools.append(button('复制链接','plain',copyAddress),link('原文件 ↗',gitUrl(c.sha,path)));
  const article=el('article','article');
  if(imageRe.test(path)){
    const img=el('img');img.src=rawUrl(c.sha,path);img.alt=title(path);article.append(img);
  }else if(textRe.test(path)){
    const txt=await fetchText(c.sha,path);
    if(serial!==state.viewSerial)return;
    if(markdownRe.test(path))article.append(renderMarkdown(readingBody(txt),c.sha,path,from));
    else article.append(el('h1','',title(path)),el('pre','',txt));
  }else article.append(el('p','muted','此格式不支持预览。'),link('在 GitHub 查看原文件 ↗',gitUrl(c.sha,path)));
  if(serial!==state.viewSerial)return;
  if(markdownRe.test(path)&&isCodeCardPath(path)){
    enhanceCodeCard(article);
    let stored=false;
    try{stored=localStorage.getItem(COMMENTS_KEY)==='1';}catch{}
    article.classList.toggle('show-comments',stored);
    const toggle=el('label','comment-toggle');
    const input=el('input');input.type='checkbox';input.checked=stored;
    input.onchange=()=>{
      article.classList.toggle('show-comments',input.checked);
      closeCodeTip(true);
      try{localStorage.setItem(COMMENTS_KEY,input.checked?'1':'0');}catch{}
    };
    toggle.append(input,el('span','','显示全部注释'));
    tools.append(toggle);
  }
  const heading=article.querySelector('h1');
  const label=heading?.textContent?.trim()||entry.label||articleName(path);
  if(!heading&&markdownRe.test(path))article.prepend(el('h1','',label));
  document.title=label+' · 知识库';
  const headings=[...article.querySelectorAll('h2,h3')].filter(h=>h.textContent.trim());
  const slugs=new Set();
  for(const node of article.querySelectorAll('[data-anchor]')){
    const base=node.dataset.anchor||'section';
    let unique=base,i=1;
    while(slugs.has(unique))unique=base+'-'+i++;
    node.dataset.anchor=unique;slugs.add(unique);
  }
  if(headings.length){
    const outline=el('nav','outline');outline.setAttribute('aria-label','本文目录');
    outline.append(el('h2','side-heading','本文目录'));
    for(const node of headings){
      const a=routeLink(node.textContent,{view:'read',file:path,from,anchor:node.dataset.anchor},'tree-item '+node.localName);
      a.onclick=e=>{
        if(e.button||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
        e.preventDefault();closeOverlays();rememberPosition();
        state.route.anchor=node.dataset.anchor;
        if(location.hash!==currentAddress())pushEntry({},currentAddress());
        syncTravel();
        node.scrollIntoView();
      };
      outline.append(a);
    }
    side.append(outline);
  }
  const other=el('nav','siblings');other.setAttribute('aria-label','同目录文章');
  const siblings=entries.filter(e=>e.type==='blob'&&markdownRe.test(e.name)&&
    (e.name===title(path)||!/^README\.md$/i.test(e.name)||state.guide?.sha!==c.sha||state.guide.paths.has(dir+'/'+e.name)));
  const position=siblings.findIndex(e=>e.name===title(path));
  const toPath=e=>(dir?dir+'/':'')+e.name;
  const itemLabel=e=>/^README\.md$/i.test(e.name)?(dir?'目录导读':'项目说明'):e.label||articleName(e.name);
  if(dir&&siblings.length>1){
    other.append(el('h2','side-heading','同目录文章'));
    for(const e of siblings){
      const a=routeLink(itemLabel(e),{view:'read',file:toPath(e),from},'tree-item');
      if(e.name===title(path)){a.classList.add('active');a.setAttribute('aria-current','page');}
      other.append(a);
    }
  }
  if(other.childElementCount)side.append(other);
  bar.append(tools);
  doc.append(bar,article);
  if(dir&&position>=0&&siblings.length>1){
    const next=el('nav','neighbors');next.setAttribute('aria-label','相邻文章');
    for(const [offset,text] of [[-1,'上一篇'],[1,'下一篇']]){
      const e=siblings[position+offset];
      if(!e){next.append(el('span'));continue;}
      const a=routeLink('',{view:'read',file:toPath(e),from});a.append(el('small','',text),el('span','',itemLabel(e)));next.append(a);
    }
    doc.append(next);
  }
  layout.append(side,doc);parent.replaceChildren(layout);
  if(markdownRe.test(path)&&path!=='README.md'){
    activeRecord={v:c.sha,file:path,label:label.slice(0,150)};
  }
}

const textCache=new Map();
async function fetchText(sha,path){
  if(excluded(path))throw new Error('本地阅读及暂存路径不在公开页面预览范围');
  const url=rawUrl(sha,path);if(textCache.has(url))return textCache.get(url);
  const response=await fetch(url);
  if(!response.ok)throw new Error('正文读取失败（HTTP '+response.status+'）');
  const size=Number(response.headers.get('content-length')||0);
  if(size>5000000)throw new Error('文件超过 5 MB 预览上限');
  const bytes=await response.arrayBuffer();
  if(bytes.byteLength>5000000)throw new Error('文件超过 5 MB 预览上限');
  const txt=new TextDecoder('utf-8',{fatal:true}).decode(bytes);
  if(txt.includes('\0'))throw new Error('该文件不是 UTF-8 文本');
  if(textCache.size>=20)textCache.delete(textCache.keys().next().value);
  textCache.set(url,txt);return txt;
}
function decodeSafe(s){try{return decodeURIComponent(s);}catch{return s;}}
function localTarget(url,path){
  const [raw,anchor='']=url.split('#');
  if(!raw)return {path,anchor};
  const parts=raw.startsWith('/')?[]:path.split('/').slice(0,-1);
  for(const s of decodeSafe(raw).split('/')){
    if(!s||s==='.')continue;
    if(s==='..'){if(!parts.length)return null;parts.pop();}else parts.push(s);
  }
  let p=parts.join('/');
  if(raw.endsWith('/')&&!anchor)return {path:p,folder:true};
  if(raw.endsWith('/'))p+=(p?'/':'')+'README.md';
  return {path:p,anchor};
}
const tags=new Set('P H1 H2 H3 H4 H5 H6 UL OL LI DL DT DD BLOCKQUOTE PRE CODE EM STRONG DEL B I S HR BR TABLE THEAD TBODY TR TH TD A IMG INPUT SPAN KBD SUP SUB DETAILS SUMMARY'.split(' '));
const blockedTags=new Set(['SCRIPT','STYLE','IFRAME','OBJECT','EMBED','VIDEO','AUDIO','SVG','MATH','FORM','META','LINK','BASE','TEMPLATE']);
function safeDom(html,sha,path,from){
  // template is inert; never insert parsed markup or untrusted attributes directly.
  const tmp=document.createElement('template');tmp.innerHTML=html;
  function visit(node){
    if(node.nodeType===Node.TEXT_NODE)return document.createTextNode(node.nodeValue);
    if(node.nodeType!==Node.ELEMENT_NODE||blockedTags.has(node.tagName))return document.createDocumentFragment();
    if(!tags.has(node.tagName)){const f=document.createDocumentFragment();for(const child of node.childNodes)f.append(visit(child));return f;}
    if(node.tagName==='INPUT'){const c=el('input');c.type='checkbox';c.disabled=true;c.checked=node.hasAttribute('checked');return c;}
    const n=el(node.tagName.toLowerCase());
    if(node.tagName==='CODE'){
      const lang=[...node.classList].find(c=>/^language-[\w+#.-]+$/.test(c));
      if(lang)n.className=lang;
    }
    if(node.tagName==='A'){
      const href=node.getAttribute('href')||'';
      if(/^https?:\/\//i.test(href)){n.href=href;n.target='_blank';n.rel='noopener noreferrer';}
      else if(href && !/^[\w+.-]+:|^\/\//.test(href)){
        const t=localTarget(href,path);
        if(t&&!excluded(t.path)){
          const destination=t.folder?(from==='files'?{view:'files',dir:t.path}:folderRoute(t.path)):
            {view:'read',file:t.path,from,anchor:t.anchor};
          destination.v=sha;
          n.href=address(destination);
          n.onclick=e=>{if(!e.button&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&!e.altKey){e.preventDefault();go(destination);}};
        }
      }
    } else if(node.tagName==='IMG'){
      const src=node.getAttribute('src')||'';const t=!/^[\w+.-]+:|^\/\//.test(src)?localTarget(src,path):null;
      if(t&&imageRe.test(t.path)&&!excluded(t.path)){n.src=rawUrl(sha,t.path);n.alt=node.getAttribute('alt')||title(t.path);n.loading='lazy';return n;}
      return el('span','muted','[外部图片：'+(node.getAttribute('alt')||'未加载')+']');
    }
    for(const child of node.childNodes)n.append(visit(child));
    if(/^H[1-6]$/.test(node.tagName))n.dataset.anchor=n.textContent.toLowerCase().trim().replace(/[^\p{L}\p{N}\s_-]/gu,'').replace(/\s+/g,'-');
    return n;
  }
  const f=document.createDocumentFragment();for(const child of tmp.content.childNodes)f.append(visit(child));return f;
}
function renderMarkdown(txt,sha,path,from){return safeDom(marked.parse(txt,{gfm:true}),sha,path,from);}
const isCodeCardPath=p=>/^知识库\//.test(p)&&/(?:^|\/)[^/]*代码卡\//.test(p)&&!/^README\.md$/i.test(title(p))&&!/^(?:检测映射-|术语表\.md)/.test(title(p));
const COMMENTS_KEY='cskf.comments.v1';
const CL_BLOCK=[['/*','*/']];
const CL_QUOTES=['"',"'"];
function codeSyntax(lang,text){
  const l=(lang||'').toLowerCase();
  if(['c','h','cc','cpp','cxx','hpp','hh','c++','objc','objective-c','go','golang','rust','rs','java','kotlin','kt','swift','csharp','cs','c#','zig','dart','scala','groovy','solidity','sol'].includes(l))
    return {line:'//',blocks:CL_BLOCK,quotes:CL_QUOTES};
  if(['javascript','js','jsx','typescript','ts','tsx'].includes(l))return {line:'//',blocks:CL_BLOCK,quotes:['"',"'",'`']};
  if(['css','scss','sass','less'].includes(l))return {blocks:CL_BLOCK,quotes:CL_QUOTES};
  if(['python','py'].includes(l))return {line:'#',blocks:[],quotes:CL_QUOTES,hashAnywhere:true};
  if(['powershell','ps1','pwsh'].includes(l))return {line:'#',blocks:[['<#','#>']],quotes:CL_QUOTES,hashAnywhere:true};
  if(['bash','sh','shell','zsh','yaml','yml','toml','ini','nginx','dockerfile','docker','cmake','makefile','make','conf'].includes(l))
    return {line:'#',blocks:[],quotes:CL_QUOTES};
  if(l==='lua')return {line:'--',blocks:[['--[[',']]']],quotes:CL_QUOTES};
  if(l==='sql')return {line:'--',blocks:CL_BLOCK,quotes:CL_QUOTES};
  if(['html','htm','xml','svg','xhtml'].includes(l))return {blocks:[['<!--','-->']],quotes:CL_QUOTES};
  if(['php'].includes(l))return {line:'//',blocks:CL_BLOCK,quotes:CL_QUOTES};
  if(!l&&/^\s*#(?:include|define|ifn?def|pragma|if|endif)\b/m.test(text))return {line:'//',blocks:CL_BLOCK,quotes:CL_QUOTES};
  return null;
}
function scanCodeLine(line,syntax,state,isShebang){
  const segs=[];
  const add=(type,text)=>{if(!text)return;const last=segs[segs.length-1];if(last&&last.type===type)last.text+=text;else segs.push({type,text});};
  let i=0;
  while(i<line.length){
    if(state.block){
      const end=line.indexOf(state.block.end,i);
      if(end<0){add('comment',line.slice(i));break;}
      const e=end+state.block.end.length;add('comment',line.slice(i,e));i=e;state.block=null;continue;
    }
    const ch=line[i];
    if(syntax.quotes.includes(ch)){
      let j=i+1,escaped=false;
      while(j<line.length){
        const c=line[j];
        if(escaped){escaped=false;j++;continue;}
        if(c==='\\'){escaped=true;j++;continue;}
        if(c===ch){j++;break;}
        j++;
      }
      add('code',line.slice(i,j));i=j;continue;
    }
    const block=syntax.blocks&&syntax.blocks.find(([start])=>line.startsWith(start,i));
    if(block){add('comment',block[0]);state.block={end:block[1]};i+=block[0].length;continue;}
    if(syntax.line&&line.startsWith(syntax.line,i)&&!isShebang){
      if(syntax.line==='#'&&!syntax.hashAnywhere&&i>0&&!/\s/.test(line[i-1])){add('code',ch);i++;continue;}
      add('comment',line.slice(i));break;
    }
    add('code',ch);i++;
  }
  return segs;
}
function parseCodeBlock(text,syntax){
  const raw=text.split('\n'),state={block:null},lines=[];
  for(let i=0;i<raw.length;i++){
    const nl=i<raw.length-1?'\n':'';
    const segs=scanCodeLine(raw[i],syntax,state,i===0&&raw[i].startsWith('#!'));
    const hasComment=segs.some(s=>s.type==='comment');
    const codeText=segs.filter(s=>s.type==='code').map(s=>s.text).join('');
    lines.push({raw:raw[i],nl,segs,hasComment,codeText,pure:hasComment&&!codeText.trim(),attach:[]});
  }
  return lines;
}
let codeTipNode=null,codeTipDot=null,codeTipPinned=false,codeTipBound=false;
function codeTip(){if(codeTipNode)return codeTipNode;codeTipNode=el('div','code-tip');codeTipNode.id='code-tip';codeTipNode.setAttribute('role','tooltip');codeTipNode.hidden=true;document.body.append(codeTipNode);return codeTipNode;}
function closeCodeTip(force=false){
  if(!codeTipDot||(codeTipPinned&&!force))return;
  codeTipDot.setAttribute('aria-expanded','false');
  codeTipDot.removeAttribute('aria-describedby');
  if(codeTipNode)codeTipNode.hidden=true;
  codeTipDot=null;codeTipPinned=false;
}
function showCodeTip(dot,pinned=false){
  if(codeTipDot&&codeTipDot!==dot){codeTipDot.setAttribute('aria-expanded','false');codeTipDot.removeAttribute('aria-describedby');}
  const tip=codeTip();
  codeTipDot=dot;codeTipPinned=pinned;
  tip.textContent=dot.dataset.cmt||'';
  tip.style.left='0px';tip.style.top='0px';tip.hidden=false;
  dot.setAttribute('aria-expanded','true');dot.setAttribute('aria-describedby','code-tip');
  const r=dot.getBoundingClientRect(),b=tip.getBoundingClientRect(),gap=8;
  const left=Math.min(Math.max(8,innerWidth-b.width-8),Math.max(8,r.left-8));
  let top=r.bottom+gap;
  if(top+b.height>innerHeight-8)top=Math.max(8,r.top-b.height-gap);
  tip.style.left=Math.round(left)+'px';tip.style.top=Math.round(top)+'px';
}
function bindCodeTip(){
  if(codeTipBound)return;codeTipBound=true;
  document.addEventListener('pointerover',e=>{const dot=e.target.closest?.('.cl-dot');if(dot&&!dot.closest('.show-comments')&&e.pointerType!=='touch')showCodeTip(dot,false);});
  document.addEventListener('pointerout',e=>{const dot=e.target.closest?.('.cl-dot');if(dot&&codeTipDot===dot&&!codeTipPinned)closeCodeTip(true);});
  document.addEventListener('focusin',e=>{const dot=e.target.closest?.('.cl-dot');if(dot)showCodeTip(dot,false);});
  document.addEventListener('focusout',e=>{const dot=e.target.closest?.('.cl-dot');if(dot&&codeTipDot===dot&&!codeTipPinned)closeCodeTip(true);});
  document.addEventListener('pointerdown',e=>{if(codeTipPinned&&!e.target.closest?.('.cl-dot')&&!codeTipNode?.contains(e.target))closeCodeTip(true);},true);
  document.addEventListener('keydown',e=>{if(e.key==='Escape')closeCodeTip(true);});
  addEventListener('scroll',()=>{if(codeTipDot&&!codeTipPinned)closeCodeTip(true);},true);
  addEventListener('resize',()=>closeCodeTip(true));
}
function commentDot(text){
  const dot=button('','cl-dot',e=>{
    e.preventDefault();e.stopPropagation();
    if(codeTipDot===dot&&codeTipPinned)closeCodeTip(true);
    else showCodeTip(dot,true);
  });
  dot.dataset.cmt=text;
  dot.setAttribute('aria-label','查看注释');dot.setAttribute('aria-expanded','false');
  return dot;
}
function renderCodeBlock(code,syntax){
  const lines=parseCodeBlock(code.textContent,syntax);
  if(!lines.some(l=>l.hasComment))return;
  const orphan=[];
  for(let i=0;i<lines.length;i++){
    if(!lines[i].pure)continue;
    let j=i;const texts=[];
    while(j<lines.length&&lines[j].pure){texts.push(lines[j].raw.replace(/\s+$/,''));j++;}
    let target=-1;
    for(let k=j;k<lines.length;k++)if(!lines[k].pure&&lines[k].codeText.trim()){target=k;break;}
    if(target<0)for(let k=i-1;k>=0;k--)if(!lines[k].pure&&lines[k].codeText.trim()){target=k;break;}
    if(target>=0)lines[target].attach.push(texts.join('\n'));else orphan.push(texts.join('\n'));
    i=j-1;
  }
  const frag=document.createDocumentFragment();
  if(orphan.length)frag.append(commentDot(orphan.join('\n')));
  for(const line of lines){
    if(line.pure){frag.append(el('span','cl-cmt',line.raw+line.nl));continue;}
    const inline=line.segs.filter(s=>s.type==='comment').map(s=>s.text).join('');
    if(!line.attach.length&&!inline){frag.append(line.raw+line.nl);continue;}
    const wrap=el('span','cl-line');
    for(const seg of line.segs){
      if(seg.type==='code')wrap.append(seg.text);
      else wrap.append(el('span','cl-trail',seg.text));
    }
    const tips=[...line.attach];if(inline)tips.push(inline.trimEnd());
    wrap.append(commentDot(tips.join('\n')),line.nl);
    frag.append(wrap);
  }
  code.replaceChildren(frag);
}
function enhanceCodeCard(article){
  bindCodeTip();
  for(const code of article.querySelectorAll('pre > code')){
    const lang=(code.className.match(/language-([\w+#.-]+)/)||[])[1]||'';
    const syntax=codeSyntax(lang,code.textContent);
    if(syntax)renderCodeBlock(code,syntax);
  }
}
function category(p){const a=p.split('/');return a[0]==='知识库'&&a.length>2?a[0]+'/'+a[1]:a.length>1?a[0]:'根目录';}
const statCode = s => ({added:'A',removed:'D',modified:'M',renamed:'R',copied:'A',changed:'M',unchanged:'M'})[s]||'M';
async function changeData(commit){
  if(state.static)return json('./data/changes/'+commit.sha+'.json');
  const files=[];let page=1;
  for(;page<=30;page++){
    const obj=await json(API+'/commits/'+commit.sha+'?per_page=100&page='+page);
    const batch=obj.files||[];for(const f of batch)files.push({path:f.filename,old:f.previous_filename||null,status:statCode(f.status),add:f.additions,del:f.deletions});
    if(batch.length<100)break;
  }
  return {files,partial:files.length===3000};
}
async function renderChanges(parent,serial){
  const commit=state.current,parentSha=commit.parents[0]||null, data=state.changes||await changeData(commit);
  if(serial!==state.viewSerial)return;state.changes=data;
  const files=data.files,counts={A:0,M:0,D:0,R:0},groups=new Map();
  for(const f of files){counts[f.status]=(counts[f.status]||0)+1;const c=category(f.path);if(!groups.has(c))groups.set(c,{A:0,M:0,D:0,R:0});groups.get(c)[f.status]++;}
  parent.replaceChildren();
  const note=el('div','compare-note','对比基准：'+short(parentSha)+' → '+short(commit.sha)+(commit.parents.length>1?' · 合并提交相对第一父提交':'')+' · '+files.length.toLocaleString()+' 个变更文件'+(data.partial?'（在线 API 达到 3,000 文件上限，结果可能不完整）':''));
  if(parentSha)note.append(document.createTextNode(' · '),link('父提交 ↗',GH+'/commit/'+parentSha));
  const metrics=el('div','metrics');
  for(const [key,label,cls] of [['A','新增','add'],['M','修改','mod'],['D','删除','del'],['R','移动','rename']]){
    const card=button('','metric '+cls,()=>{state.changeStatus=state.changeStatus===key?'':key;renderFiles();setNavigation('files',true);});card.dataset.status=key;card.append(el('span','',label),el('strong','',counts[key].toLocaleString()));metrics.append(card);
  }
  parent.append(note,metrics);
  const chartPanel=el('details','distribution'),chartHeader=el('div','panel-head'),chart=el('div','chart'),chartSummary=el('summary','','目录分布');chartHeader.append(button('清除目录筛选','text-button',()=>{state.category='';renderFiles();}));chartPanel.append(chartSummary,chartHeader,chart);
  const totals=[...groups.entries()].map(([name,counts])=>({name,counts,total:Object.values(counts).reduce((a,b)=>a+b,0)})).sort((a,b)=>b.total-a.total);
  const max=Math.max(1,...totals.map(g=>g.total));
  for(const g of totals){const b=button('','chart-row',()=>{state.category=state.category===g.name?'':g.name;renderFiles();setNavigation('files',true);});const bar=el('div','bar');for(const key of ['A','M','D','R'])if(g.counts[key]){const part=el('span',key);part.style.width=(g.counts[key]/max*100)+'%';part.title=key+' '+g.counts[key];bar.append(part);}b.dataset.category=g.name;b.append(el('span','chart-label',g.name),bar,el('span','',g.total.toLocaleString()));chart.append(b);}
  if(!files.length)chart.append(el('span','muted','此提交没有文件内容变化'));
  parent.append(chartPanel);
  const layout=el('div','change-layout'),listPanel=el('section','panel file-navigator'),detail=el('section','panel diff-panel'),listHeader=el('div','panel-head'),filterBar=el('div','files-toolbar'),list=el('div','changes-list');
  listPanel.id='file-navigator';listPanel.setAttribute('aria-label','变更文件');
  const input=el('input');input.type='search';input.placeholder='筛选路径或文件名';input.value=state.changeFilter;input.setAttribute('aria-label','筛选变更文件');input.oninput=()=>{state.changeFilter=input.value;renderFiles();};
  const chips=el('div','chips');filterBar.append(input,chips);listPanel.append(listHeader,filterBar,list);layout.append(listPanel,detail);parent.append(layout);
  let fileSerial=0;
  function renderFiles(){
    const q=state.changeFilter.toLowerCase();
    const filtered=files.filter(f=>(!state.changeStatus||state.changeStatus===f.status)&&(!state.category||state.category===category(f.path))&&[f.path,f.old].join(' ').toLowerCase().includes(q));
    listHeader.replaceChildren(el('h3','',filtered.length+' 个文件'));
    if(state.category)listHeader.append(el('span','muted',state.category));
    chartSummary.textContent=state.category?'目录：'+state.category:'目录分布';
    for(const item of metrics.children)item.setAttribute('aria-pressed',String(item.dataset.status===state.changeStatus));
    for(const item of chart.querySelectorAll('.chart-row'))item.setAttribute('aria-pressed',String(item.dataset.category===state.category));
    chips.replaceChildren();
    for(const [key,label] of [['','全部'],['A','新增'],['M','修改'],['D','删除'],['R','移动']])chips.append(button(label,'chip'+(state.changeStatus===key?' active':''),()=>{state.changeStatus=key;renderFiles();}));
    list.replaceChildren();
    const limit=300;
    const appendItems=(begin,end)=>{
      for(const f of filtered.slice(begin,end)){
        const b=button('','change-file'+(state.changeFile?.path===f.path?' active':''),()=>{if(!filesWide.matches)setNavigation('files',false);openFile(f);});
        const text=el('div','file-text');text.append(el('strong','',title(f.path)));
        const directory=f.path.includes('/')?f.path.slice(0,f.path.lastIndexOf('/')):'';
        if(f.old||directory)text.append(el('small','',f.old?f.old+' → '+f.path:directory));
        const delta=el('span','delta');if(f.add!=null)delta.append(el('span','plus','+'+f.add));if(f.del!=null)delta.append(document.createTextNode(' '),el('span','minus','−'+f.del));
        b.append(el('span','status '+f.status,f.status),text,delta);list.append(b);
      }
      if(end<filtered.length){const more=button('继续显示 '+Math.min(limit,filtered.length-end)+' 个文件','secondary',()=>{more.remove();appendItems(end,end+limit);});list.append(more);}
    };appendItems(0,limit);
    if(!filtered.length)list.append(el('p','muted','没有匹配的文件'));
  }
  async function openFile(f){
    state.changeFile=f;updateHash();renderFiles();const local=++fileSerial;showLoading(detail,'正在读取前后版本…');
    try{
      const oldPath=f.old||f.path,newPath=f.path;
      const hasOld=f.status!=='A'&&parentSha,hasNew=f.status!=='D';
      const isMarkdown=markdownRe.test(oldPath)&&markdownRe.test(newPath),isImage=imageRe.test(oldPath)||imageRe.test(newPath),isText=textRe.test(oldPath)&&textRe.test(newPath);
      const top=el('div','compare-top');top.append(el('strong','',newPath));
      if(f.old)top.append(el('div','muted','原路径：'+f.old));
      const controls=el('div','compare-controls');if(hasOld)controls.append(link('变更前原文件 ↗',gitUrl(parentSha,oldPath)));if(hasNew)controls.append(routeLink('阅读此文件',{view:'read',file:newPath}),link('变更后原文件 ↗',gitUrl(commit.sha,newPath)));top.append(controls);
      const head=el('div','side-head');head.append(el('div','','变更前 · '+short(parentSha)),el('div','','变更后 · '+short(commit.sha)));
      const content=el('div');
      if(excluded(oldPath)||excluded(newPath)){content.append(el('div','empty','本地阅读与暂存路径只显示变更元数据，不在公开页面预览正文。'));}
      else if(isImage){
        const row=el('div','pair image-compare');
        for(const [exists,sha,path] of [[hasOld,parentSha,oldPath],[hasNew,commit.sha,newPath]]){const cell=el('div');if(exists){const img=el('img');img.src=rawUrl(sha,path);img.alt=path;cell.append(img);}else cell.append(el('span','muted','文件不存在'));row.append(cell);}content.append(row);
      }else if(isText){
        // A missing side is distinct from a failed download.
        const [before,after]=await Promise.all([hasOld?fetchText(parentSha,oldPath):'',hasNew?fetchText(commit.sha,newPath):'']);
        if(serial!==state.viewSerial||local!==fileSerial)return;
        const a=blocks(before,isMarkdown),b=blocks(after,isMarkdown),aligned=align(a,b);
        function paint(){
          content.replaceChildren();
          if(!hasOld||!hasNew)content.append(el('div','unchanged-note',!hasOld?'新增文件，原版本不存在':'删除文件，新版本不存在'));
          if(aligned===null){content.append(el('div','unchanged-note','文件段落过多，显示完整双栏对照（未自动标记段落变化）'));const row=el('div','pair');const l=el('div','article'),r=el('div','article');l.append(isMarkdown?renderMarkdown(before,parentSha,oldPath):el('pre','text-block',before));r.append(isMarkdown?renderMarkdown(after,commit.sha,newPath):el('pre','text-block',after));row.append(l,r);content.append(row);return;}
          let skip=0;const flush=()=>{if(skip){content.append(el('div','unchanged-note','省略 '+skip+' 个未变化'+(isMarkdown?'段落':'文本块')));skip=0;}};
          for(const group of aligned){
            if(group.same&&state.onlyChanges){skip+=group.a.length;continue;}flush();
            const row=el('div','pair');
            for(const [blocks,sha,path,cls] of [[group.a,parentSha,oldPath,'changed-old'],[group.b,commit.sha,newPath,'changed-new']]){
              const cell=el('div',group.same?'':blocks.length?cls:'');if(!blocks.length)cell.dataset.empty='';if(group.same)row.dataset.same='';const doc=el('div','article');
              if(blocks.length){if(isMarkdown)doc.append(renderMarkdown(blocks.join(''),sha,path));else doc.append(el('pre','text-block',blocks.join('')));}
              cell.append(doc);row.append(cell);
            }content.append(row);
          }flush();if(!aligned.some(g=>!g.same))content.prepend(el('div','unchanged-note',f.old?'内容相同，变更为路径移动':'正文内容相同'));
        }
        for(const [v,label] of [[true,'仅显示变化'],[false,'完整对照']]){const n=button(label,'secondary'+(state.onlyChanges===v?' active':''),()=>{state.onlyChanges=v;for(const c of controls.querySelectorAll('button'))c.classList.toggle('active',c===n);paint();});controls.append(n);}
        paint();
      }else content.append(el('div','empty','二进制或非预览格式。文件状态与路径已经核对，请打开两侧原文件比较。'));
      if(serial===state.viewSerial&&local===fileSerial)detail.replaceChildren(top,head,content);
    }catch(e){if(serial===state.viewSerial&&local===fileSerial)showError(detail,e,()=>openFile(f));}
  }
  renderFiles();const preferred=files.find(f=>f.path===state.changeFile?.path)||files.find(f=>markdownRe.test(f.path)&&!excluded(f.path))||files[0];if(preferred)openFile(preferred);else detail.append(el('div','empty','没有可对比的文件。'));
}
function blocks(text,md){
  if(!text)return [];
  if(md)return marked.lexer(text,{gfm:true}).map(t=>t.raw).filter(Boolean);
  return text.match(/[^\n]*\n|[^\n]+$/g)||[];
}
// LCS aligns whole Markdown blocks or text lines, producing paired change regions.
function align(a,b){
  if((a.length+1)*(b.length+1)>2000000||a.length+b.length>10000)return null;
  const width=b.length+1,d=new Uint32Array((a.length+1)*width);
  for(let i=a.length-1;i>=0;i--)for(let j=b.length-1;j>=0;j--)d[i*width+j]=a[i]===b[j]?1+d[(i+1)*width+j+1]:Math.max(d[(i+1)*width+j],d[i*width+j+1]);
  const groups=[];let i=0,j=0;
  function put(same,x,y){let g=groups.at(-1);if(!g||g.same!==same){g={same,a:[],b:[]};groups.push(g);}if(x!==undefined)g.a.push(x);if(y!==undefined)g.b.push(y);}
  while(i<a.length||j<b.length){if(i<a.length&&j<b.length&&a[i]===b[j])put(true,a[i++],b[j++]);else if(j>=b.length||(i<a.length&&d[(i+1)*width+j]>=d[i*width+j+1]))put(false,a[i++],undefined);else put(false,undefined,b[j++]);}
  return groups;
}
$('history-filter').oninput=()=>{state.filter=$('history-filter').value;state.historyCap=60;renderHistory();};
$('more-history').onclick=async()=>{const b=$('more-history');b.disabled=true;try{const q=state.filter.toLowerCase().trim();const n=state.commits.filter(c=>[c.sha,c.message,c.author].join(' ').toLowerCase().includes(q)).length;if(n>state.historyCap)state.historyCap+=60;else{await readHistory();state.historyCap+=60;}renderHistory();}catch(e){toast(e.message);}finally{b.disabled=false;}};
async function boot(){
  try{
    try{const index=await json('./data/commits.json',{cache:'no-cache'});
      if(/^[a-z0-9_.-]+\/[a-z0-9_.-]+$/i.test(index.repository||''))repository(index.repository);if(!Array.isArray(index.commits)||!index.commits.length)throw new Error('索引为空');addCommits(index.commits);state.static=true;state.more=false;}
    catch{await readHistory();}
    if(!state.commits.length)throw new Error('仓库没有提交');
    state.latestSha=state.commits[0].sha;
    await go(parseRoute(),{initial:true,y:history.state?.y||0});
  }catch(e){showError($('workspace'),e,()=>location.reload());}
}
boot();
