import { marked } from './vendor/marked.js';

const REPO = 'KSwordDEV/CyberSecurityKnowledgeFramework';
const GH = 'https://github.com/' + REPO;
const API = 'https://api.github.com/repos/' + REPO;
const RAW = 'https://raw.githubusercontent.com/' + REPO;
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
const excluded = p => p.split('/').some(x => ['本地阅读','本地缓存','work','inbox','.git','indexes'].includes(x));
const state = { commits: [], map: new Map(), static: false, page: 1, more: true, filter: '', current: null, mode: 'read', file: 'README.md', directory: '', changes: null, changeFile: null, changeFilter: '', changeStatus: '', category: '', onlyChanges: true, serial: 0, viewSerial: 0, historyCap: 60 };
const historyWide = matchMedia('(min-width: 1200px)');
const filesWide = matchMedia('(min-width: 800px)');
const navigation = { history:historyWide.matches, files:filesWide.matches };
function syncNavigation(){
  document.body.dataset.historyOpen=String(navigation.history);
  document.body.dataset.filesOpen=String(navigation.files);
  document.body.dataset.overlay=String((navigation.history&&!historyWide.matches)||(navigation.files&&!filesWide.matches));
  $('history-toggle').setAttribute('aria-expanded',String(navigation.history));
  $('files-toggle').setAttribute('aria-expanded',String(navigation.files));
  $('files-toggle').textContent=state.mode==='read'?'目录':'文件';
}
function setNavigation(which,open){
  navigation[which]=open;
  if(open){
    if(which==='history'&&!filesWide.matches)navigation.files=false;
    if(which==='files'&&!historyWide.matches)navigation.history=false;
  }
  syncNavigation();
}
function closeOverlays(){
  if(!historyWide.matches)navigation.history=false;
  if(!filesWide.matches)navigation.files=false;
  syncNavigation();
}
$('history-toggle').onclick=()=>setNavigation('history',!navigation.history);
$('files-toggle').onclick=()=>setNavigation('files',!navigation.files);
$('nav-backdrop').onclick=closeOverlays;
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeOverlays();});
historyWide.addEventListener('change',e=>setNavigation('history',e.matches));
filesWide.addEventListener('change',e=>setNavigation('files',e.matches));
syncNavigation();

const requests = new Map();
async function json(url) {
  if (requests.has(url)) return requests.get(url);
  const p = fetch(url, { headers: url.startsWith(API) ? {Accept:'application/vnd.github+json'} : {} }).then(async r => {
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
    const b = button('', 'commit'+(state.current?.sha===c.sha?' active':''), () => { if(!historyWide.matches)setNavigation('history',false);selectCommit(c.sha); });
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
const hashState=()=>new URLSearchParams(location.hash.slice(1));
function updateHash() {
  if (!state.current) return;
  const p = new URLSearchParams({v:state.current.sha,view:state.mode});
  if (state.mode==='read') p.set('file',state.file);
  else if (state.changeFile) p.set('change',state.changeFile.path);
  const next='#'+p.toString();
  if(location.hash!==next) history.replaceState(null,'',next);
}
function showLoading(parent, s='正在读取…') { parent.replaceChildren(el('div','loading',s)); }
function showError(parent, error, retry) { const n=el('div','error',error.message||String(error)); if(retry){n.append(el('br'),button('重试','secondary',retry));}parent.replaceChildren(n); }
function toast(s){$('toast').textContent=s;$('toast').style.display='block';clearTimeout(toast.t);toast.t=setTimeout(()=>$('toast').style.display='none',2600);}
async function selectCommit(sha,{mode=state.mode,file='README.md',change=null}={}) {
  const serial=++state.serial; ++state.viewSerial;
  try {
    const c=await getCommit(sha);
    if(serial!==state.serial)return;
    state.current=c; state.mode=mode; state.file=file; state.directory=file.includes('/')?file.split('/').slice(0,-1).join('/'):'';
    state.changes=null;state.changeFile=change?{path:change}:null;state.changeFilter='';state.changeStatus='';state.category='';
    if(!state.map.has(c.sha)) {state.map.set(c.sha,c);state.commits.unshift(c);}
    $('sha').textContent=short(c.sha);$('commit-title').textContent=c.message.split('\n')[0];$('commit-meta').textContent=c.author+' · '+date(c.date);$('commit-link').href=GH+'/commit/'+c.sha;
    $('latest').classList.toggle('hidden',c.sha!==state.latestSha);renderHistory();renderTabs();updateHash();await renderWorkspace();
  } catch(e){if(serial===state.serial)showError($('workspace'),e,()=>selectCommit(sha,{mode,file,change}));}
}
function renderTabs(){ $('read-tab').setAttribute('aria-pressed',String(state.mode==='read'));$('changes-tab').setAttribute('aria-pressed',String(state.mode==='changes'));syncNavigation(); }
function switchMode(mode){if(!state.current)return;state.mode=mode;renderTabs();updateHash();renderWorkspace();}
async function renderWorkspace(){
  const serial=++state.viewSerial, parent=$('workspace');showLoading(parent);
  try { if(state.mode==='read') await renderReader(parent,serial);else await renderChanges(parent,serial); }
  catch(e){if(serial===state.viewSerial)showError(parent,e,renderWorkspace);}
}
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
  return nodes.filter(n=>!excluded(directory+'/'+n.name)).sort((a,b)=>a.type===b.type?a.name.localeCompare(b.name,'zh-CN'):a.type==='tree'?-1:1);
}
function pathButtons(folder, action){
  const n=el('div','pathbar');n.append(button('根目录','',()=>action('')));
  let p=''; for(const part of folder.split('/').filter(Boolean)){p+=(p?'/':'')+part;let target=p;n.append(el('span','','/'),button(part,'',()=>action(target)));}
  return n;
}
async function renderReader(parent,serial){
  const commit=state.current,layout=el('div','reader-layout'),treePanel=el('section','panel file-navigator'),docPanel=el('section','panel');
  treePanel.id='file-navigator';treePanel.setAttribute('aria-label','文件目录');
  const header=el('div','panel-head');header.append(el('h2','','文件目录'));const treeBody=el('div','tree-list');treePanel.append(header,treeBody);
  layout.append(treePanel,docPanel);parent.replaceChildren(layout);
  let treeSerial=0,docSerial=0;
  async function showDir(folder){
    const local=++treeSerial;state.directory=folder;header.replaceChildren(pathButtons(folder,showDir));showLoading(treeBody);
    try {
      const entries=await dirEntries(commit,folder);if(serial!==state.viewSerial||local!==treeSerial)return;
      treeBody.replaceChildren();
      if(!entries.length)treeBody.append(el('p','muted','此目录无可浏览文件'));
      for(const entry of entries){
        const p=(folder?folder+'/':'')+entry.name;
        const b=button('','tree-item'+(p===state.file?' active':''),()=>{if(entry.type==='tree')showDir(p);else{if(!filesWide.matches)setNavigation('files',false);open(p);}});
        b.append(el('span','tree-icon',entry.type==='tree'?'▰':'▤'),el('span','',entry.name));treeBody.append(b);
      }
    }catch(e){if(serial===state.viewSerial&&local===treeSerial)showError(treeBody,e,()=>showDir(folder));}
  }
  async function open(path,anchor=''){
    if (excluded(path)) {toast('本地阅读及暂存目录不在公开页面的浏览范围');return;}
    const local=++docSerial;state.file=path;updateHash();showLoading(docPanel);
    const folder=path.includes('/')?path.split('/').slice(0,-1).join('/'):'';
    showDir(folder);
    try{
      // 校验文件在该版本中存在，并且不是符号链接。
      const entries=await dirEntries(commit,folder);
      const entry=entries.find(e=>e.name===title(path));
      if(entry?.type==='tree'){const nested=await dirEntries(commit,path);if(nested.some(e=>e.name==='README.md'&&e.type==='blob'))return open(path+'/README.md',anchor);showDir(path);if(serial===state.viewSerial&&local===docSerial)docPanel.replaceChildren(el('div','empty','已打开目录，请选择文件。'));return;}
      if(!entry||entry.type!=='blob')throw new Error('此文件在该版本不存在');
      const docHeader=el('div','doc-header');docHeader.append(el('span','',path),link('原文件 ↗',gitUrl(commit.sha,path)));
      const article=el('article','article');
      if(imageRe.test(path)){const img=el('img');img.src=rawUrl(commit.sha,path);img.alt=title(path);article.append(img);}
      else if (textRe.test(path)){
        const txt=await fetchText(commit.sha,path);
        if(markdownRe.test(path)) article.append(renderMarkdown(txt,commit.sha,path,(p,a)=>open(p,a)));
        else article.append(el('pre','',txt));
      }else article.append(el('p','muted','此非文本文件不在页面内执行或渲染。'),link('在 GitHub 查看原文件 ↗',gitUrl(commit.sha,path)));
      if(serial!==state.viewSerial || local!==docSerial)return;
      docPanel.replaceChildren(docHeader,article);
      if(anchor){const slug=decodeSafe(anchor);const target=[...article.querySelectorAll('[data-anchor]')].find(n=>n.dataset.anchor===slug);target?.scrollIntoView();}
    }catch(e){if(serial===state.viewSerial&&local===docSerial)showError(docPanel,e,()=>open(path,anchor));}
  }
  await open(state.file);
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
  if(raw.endsWith('/'))p+=(p?'/':'')+'README.md';
  return {path:p,anchor};
}
const tags=new Set('P H1 H2 H3 H4 H5 H6 UL OL LI DL DT DD BLOCKQUOTE PRE CODE EM STRONG DEL B I S HR BR TABLE THEAD TBODY TR TH TD A IMG INPUT SPAN KBD SUP SUB DETAILS SUMMARY'.split(' '));
const blockedTags=new Set(['SCRIPT','STYLE','IFRAME','OBJECT','EMBED','VIDEO','AUDIO','SVG','MATH','FORM','META','LINK','BASE','TEMPLATE']);
function safeDom(html,sha,path,open){
  // template is inert; never insert parsed markup or untrusted attributes directly.
  const tmp=document.createElement('template');tmp.innerHTML=html;
  function visit(node){
    if(node.nodeType===Node.TEXT_NODE)return document.createTextNode(node.nodeValue);
    if(node.nodeType!==Node.ELEMENT_NODE||blockedTags.has(node.tagName))return document.createDocumentFragment();
    if(!tags.has(node.tagName)){const f=document.createDocumentFragment();for(const child of node.childNodes)f.append(visit(child));return f;}
    if(node.tagName==='INPUT'){const c=el('input');c.type='checkbox';c.disabled=true;c.checked=node.hasAttribute('checked');return c;}
    const n=el(node.tagName.toLowerCase());
    if(node.tagName==='A'){
      const href=node.getAttribute('href')||'';
      if(/^https?:\/\//i.test(href)){n.href=href;n.target='_blank';n.rel='noopener noreferrer';}
      else if(href && !/^[\w+.-]+:|^\/\//.test(href)){
        const t=localTarget(href,path);
        if(t&&!excluded(t.path)){
          n.href=gitUrl(sha,t.path)+(t.anchor?'#'+t.anchor:'');n.onclick=e=>{if(!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&!e.altKey){e.preventDefault();open(t.path,t.anchor);}};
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
function renderMarkdown(txt,sha,path,open){return safeDom(marked.parse(txt,{gfm:true}),sha,path,open);}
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
      const controls=el('div','compare-controls');if(hasOld)controls.append(link('变更前原文件 ↗',gitUrl(parentSha,oldPath)));if(hasNew)controls.append(link('变更后原文件 ↗',gitUrl(commit.sha,newPath)));top.append(controls);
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
          if(aligned===null){content.append(el('div','unchanged-note','文件段落过多，显示完整双栏对照（未自动标记段落变化）'));const row=el('div','pair');const l=el('div','article'),r=el('div','article');l.append(isMarkdown?renderMarkdown(before,parentSha,oldPath,()=>{}):el('pre','text-block',before));r.append(isMarkdown?renderMarkdown(after,commit.sha,newPath,()=>{}):el('pre','text-block',after));row.append(l,r);content.append(row);return;}
          let skip=0;const flush=()=>{if(skip){content.append(el('div','unchanged-note','省略 '+skip+' 个未变化'+(isMarkdown?'段落':'文本块')));skip=0;}};
          for(const group of aligned){
            if(group.same&&state.onlyChanges){skip+=group.a.length;continue;}flush();
            const row=el('div','pair');
            for(const [blocks,sha,path,cls] of [[group.a,parentSha,oldPath,'changed-old'],[group.b,commit.sha,newPath,'changed-new']]){
              const cell=el('div',group.same?'':blocks.length?cls:'');if(!blocks.length)cell.dataset.empty='';if(group.same)row.dataset.same='';const doc=el('div','article');
              if(blocks.length){if(isMarkdown)doc.append(renderMarkdown(blocks.join(''),sha,path,(p,anchor)=>{window.open(gitUrl(sha,p)+(anchor?'#'+anchor:''),'_blank','noopener');}));else doc.append(el('pre','text-block',blocks.join('')));}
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
$('read-tab').onclick=()=>switchMode('read');$('changes-tab').onclick=()=>switchMode('changes');$('copy-link').onclick=async()=>{try{await navigator.clipboard.writeText(location.href);toast('已复制链接');}catch{toast('请复制浏览器地址栏中的链接');}};
window.addEventListener('hashchange',()=>{const h=hashState();selectCommit(h.get('v')||state.latestSha,{mode:h.get('view')==='changes'?'changes':'read',file:h.get('file')||'README.md',change:h.get('change')});});
async function boot(){
  try{
    try{const index=await json('./data/commits.json');if(!Array.isArray(index.commits)||!index.commits.length)throw new Error('索引为空');addCommits(index.commits);state.static=true;state.more=false;}
    catch{await readHistory();}
    if(!state.commits.length)throw new Error('仓库没有提交');
    state.latestSha=state.commits[0].sha;renderHistory();
    const h=hashState();await selectCommit(h.get('v')||state.commits[0].sha,{mode:h.get('view')==='changes'?'changes':'read',file:h.get('file')||'README.md',change:h.get('change')});
  }catch(e){showError($('workspace'),e,()=>location.reload());}
}
boot();
