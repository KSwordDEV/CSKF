// The catalog contains only public Markdown titles and paths for the selected Git tree.
export const subjects = [
  ['网络与应用', ['网络流量', 'Web安全', '安全开发', '数据库']],
  ['系统与终端', ['Linux', 'Windows', '移动安全', '桌面客户端']],
  ['云与基础设施', ['云与容器', '身份权限', '供应链', 'AI应用']],
  ['检测与分析', ['检测响应', '数字取证', '二进制', '红队与对抗']],
  ['开发与参考', ['编程调试', '安全代码与调试', '参考资料']]
];

export const shortcuts = {
  '网络流量': ['HTTP协议','DNS解析','TCP协议','网络检测工程'],
  'Web安全': ['Cookie与会话','CORS与跨域消息','REST接口','HTTP协议'],
  '安全开发': ['应用安全工程','数据库安全','公开漏洞分析'],
  '数据库': ['PostgreSQL','Redis','MongoDB','SQLite'],
  'Linux': ['文件权限','systemd服务','审计日志','主机加固'],
  'Windows': ['服务管理','文件权限','安全基线'],
  '移动安全': ['安卓','iOS'],
  '云与容器': ['Kubernetes安全工程','AWS安全架构','Azure云服务'],
  '身份权限': ['最小权限','授权策略','ActiveDirectory目录'],
  '供应链': ['GitHubActions工作流','软件物料清单','OpenSSF软件供应链'],
  'AI应用': ['RAG检索与隔离','MCP工具与资源','审计日志'],
  '检测响应': ['Sigma规则','Windows审计证据','事件响应'],
  '数字取证': ['取证工程','Windows痕迹','文件与内存'],
  '二进制': ['可执行文件','内存保护','调试'],
  '参考资料': ['引用原文','来源说明']
};

const routeOrder = ['安全学习路线','网络与HTTP阅读路线','Linux主机安全阅读路线','Web安全阅读路线',
  'CTF-Wiki阅读路线','CTF-All-In-One阅读路线','安全案例与已有参考','welchbj案例路线','红队对抗阅读路线'];
export const routeName = name => ({
  '安全学习路线':'安全学习总览','网络与HTTP阅读路线':'网络与 HTTP','Linux主机安全阅读路线':'Linux 主机安全',
  'Web安全阅读路线':'Web 安全','CTF-Wiki阅读路线':'CTF Wiki','CTF-All-In-One阅读路线':'CTF All In One',
  'welchbj案例路线':'welchbj 案例','红队对抗阅读路线':'红队与对抗'
})[name] || name;
export const basename = path => path.split('/').pop();
export const parentOf = path => path.split('/').slice(0,-1).join('/');
export function folderRoute(dir){
  if(!dir||dir==='知识库')return {view:'home'};
  if(dir==='学习任务/学习路线')return {view:'routes'};
  if(dir==='学习任务')return {view:'tasks'};
  if(/^(知识库|学习任务|项目文档)(\/|$)/.test(dir))return {view:'home',dir};
  return {view:'files',dir};
}
export function upRoute(route){
  if(route.view==='changes'&&route.change)return {view:'files',dir:parentOf(route.change)};
  if(route.view==='read'){
    const dir=parentOf(route.file||'README.md');
    return route.from==='files'?{view:'files',dir}:folderRoute(dir);
  }
  if(!route.dir||!['files','home'].includes(route.view))return {view:'home'};
  const dir=parentOf(route.dir);
  return route.view==='files'?{view:'files',dir}:folderRoute(dir);
}
// Old file URLs still open a drawer. In-page folder clicks keep the current document.
export function directoryTarget(route,currentSha,restoring=false){
  if(route.view!=='files')return {page:route,folder:null};
  const page=restoring||currentSha!==route.v?{view:'home',v:route.v}:null;
  return {page,folder:route.dir||''};
}
export function fileDirectory(route){
  if(route.view==='changes'&&route.change)return parentOf(route.change);
  if(route.view==='read')return parentOf(route.file||'README.md');
  if(route.view==='routes')return '学习任务/学习路线';
  if(route.view==='tasks')return '学习任务';
  if(route.view==='home'||route.view==='files')return route.dir||'';
  return '';
}
// The empty string represents the root, which is always visible.
export function expandTree(paths,dir,fold=null){
  const opened=new Set(paths);
  if(fold==='')opened.clear();
  else if(fold)for(const path of opened){
    if(path===fold||path.startsWith(fold+'/'))opened.delete(path);
  }
  if(!isPrivate(dir))for(let path=dir;path;path=parentOf(path))opened.add(path);
  return opened;
}
export const stem = path => basename(path).replace(/\.(md|markdown)$/i,'');
export const pretty = name => name.replace(/([a-zA-Z0-9])([\u3400-\u9fff])/g,'$1 $2').replace(/([\u3400-\u9fff])([a-zA-Z0-9])/g,'$1 $2');
export const articleName = path => pretty(stem(path).replace(/^\d{2}[-_](?=[\p{L}])/u,''));
// Only the reading view skips the opening metadata. Keep the original for comparisons.
export function readingBody(source){
  return source.replace(/^\uFEFF?---[ \t]*\r?\ntitle:[ \t][\s\S]*?\n---[ \t]*(?:\r?\n|$)/,'');
}
export const collate = new Intl.Collator('zh-CN',{numeric:true,sensitivity:'base'}).compare;
export const isPrivate = path => path.split('/').some(s=>['本地阅读','本地缓存','work','inbox','.git','indexes','.','..'].includes(s));
const normalize = s => s.normalize('NFKC').toLowerCase().replace(/\s/g,'');
const readme = name => /^readme\.(md|markdown)$/i.test(name);

export function createGuide(data) {
  const docs=[], folders=new Map(), paths=new Map(), routes=[], tasks=[];
  for(const [dir,items] of Object.entries(data)){
    if(isPrivate(dir)) continue;
    const parts=dir.split('/');
    for(const [name,heading] of items){
      if(name.includes('/')||isPrivate(name))continue;
      const path=dir+'/'+name, index=readme(name);
      const label=heading || (index?pretty(basename(dir)):articleName(name));
      const doc={path,dir,name,label,index,term:normalize(label),terms:normalize(path+' '+label)};
      paths.set(path,doc);
      docs.push(doc);
      if(!index && dir==='学习任务/学习路线')routes.push(doc);
      else if(!index && parts[0]==='学习任务')tasks.push(doc);
      let parent='';
      for(const part of parts){
        const key=parent?parent+'/'+part:part;
        if(!folders.has(key)){
          const folder={dir:key,name:part,children:[],pages:[],count:0};
          folders.set(key,folder);
          if(parent)folders.get(parent).children.push(folder);
        }
        folders.get(key).count++;
        parent=key;
      }
      folders.get(dir).pages.push(doc);
    }
  }
  for(const folder of folders.values()){
    folder.children.sort((a,b)=>collate(a.name,b.name));
    folder.pages.sort((a,b)=>Number(b.index)-Number(a.index)||collate(a.name,b.name));
  }
  const order = doc => {
    const i=routeOrder.indexOf(stem(doc.name));
    return i<0?999:i;
  };
  routes.sort((a,b)=>order(a)-order(b)||collate(a.label,b.label));
  tasks.sort((a,b)=>collate(a.label,b.label));
  return {docs,folders,paths,routes,tasks};
}

export function searchGuide(guide, query, scope=''){
  const words=query.trim().normalize('NFKC').toLowerCase().split(/\s+/).filter(Boolean);
  if(!words.length)return [];
  const results=[];
  for(const d of guide.docs){
    if(scope && d.dir!==scope && !d.dir.startsWith(scope+'/'))continue;
    if(!words.every(t=>d.terms.includes(t)))continue;
    const name=normalize(d.name);
    let rank=0;
    for(const t of words){
      rank+=d.term===t?60:d.term.startsWith(t)?24:d.term.includes(t)?16:name.includes(t)?10:1;
    }
    if(d.dir.startsWith('学习任务/学习路线'))rank+=5;
    if(d.dir.startsWith('知识库/参考资料/来源说明/'))rank-=3;
    if(d.index)rank+=2;
    results.push({d,rank});
  }
  return results.sort((a,b)=>b.rank-a.rank||a.d.dir.length-b.d.dir.length||collate(a.d.path,b.d.path)).map(x=>x.d);
}

// 静态站的命令与正文检索：索引由 build_pages.py 在发布时从普通 Markdown 生成。
const lowerText = s => String(s||'').normalize('NFKC').toLowerCase();
const queryTerms = q => {
  const found = lowerText(q).match(/[\u3400-\u9fff]+|[a-z0-9_][a-z0-9_.+/-]*/g) || [];
  return [...new Set(found)];
};
function nameHit(text, name){
  if(/^[a-z0-9_.+-]+$/.test(name)){
    const escaped = name.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
    return new RegExp('(?<![a-z0-9])' + escaped + '(?![a-z0-9])').test(text);
  }
  return text.includes(name);
}
function parseCommandEntries(lines){
  const entries=[];let section='',inFence=false;
  const usable=command=>!/^(?:#{1,6}\s|\||-)/.test(command)&&!(/[\u3400-\u9fff]/.test(command)&&/：/.test(command));
  for(let i=0;i<lines.length;i++){
    const line=lines[i].trim();
    if(/^(`{3,}|~{3,})/.test(line)){inFence=!inFence;continue;}
    if(inFence)continue;
    if(/^#{1,6}\s/.test(line)){section=line.replace(/^#{1,6}\s+/,'').trim();continue;}
    const match=line.match(/^`([^`\n]+)`$/);
    if(!match||!usable(match[1]))continue;
    const entry={command:match[1],raw:line,condition:'',purpose:'',section,order:entries.length};
    for(let j=i+1;j<Math.min(lines.length,i+4);j++){
      const next=lines[j].trim();
      if(/^条件[：:]/.test(next))entry.condition=next;
      else if(/^作用[：:]/.test(next))entry.purpose=next;
      else if(/^`|^#{1,6}\s|^(`{3,}|~{3,})/.test(next))break;
    }
    entries.push(entry);
  }
  return entries;
}
function stripSnippetBullet(line){return String(line||'').replace(/^\s*(?:[-*+•]|\d+[.)、])\s+/,'').trim();}
function commandSnippet(body, candidates){
  const lines=String(body||'').split(/\r?\n/);
  const entries=parseCommandEntries(lines);
  if(entries.length){
    const scored=entries.map(entry=>{
      const command=lowerText(entry.command);
      const note=lowerText([entry.condition,entry.purpose,entry.section].join('\n'));
      let score=0;
      for(const name of candidates){
        if(nameHit(command,name))score+=12;
        else if(nameHit(note,name))score+=4;
      }
      return {entry,score};
    }).sort((a,b)=>b.score-a.score||a.entry.order-b.entry.order);
    const picked=(scored[0]?.score>0?scored.filter(x=>x.score>0):scored).slice(0,1);
    const out=[],seen=new Set();
    for(const {entry} of picked){
      const command='`'+entry.command+'`';
      if(!seen.has(command)){seen.add(command);out.push(command);}
      if(entry.condition&&!seen.has(entry.condition)){seen.add(entry.condition);out.push(entry.condition);}
      if(entry.purpose&&!seen.has(entry.purpose)){seen.add(entry.purpose);out.push(entry.purpose);}
    }
    if(out.length)return out.join('\n');
  }
  const out=[],seen=new Set();
  for(const raw of lines){
    const line=stripSnippetBullet(raw);
    if(!line||/^(?:#{1,6}\s|\||`[^`\n]+`$|(?:条件|作用)[：:])/.test(line)||line.includes('｜')||seen.has(line)||line.length>220)continue;
    if(!candidates.some(n=>nameHit(lowerText(line),n)))continue;
    seen.add(line);out.push(line);
    if(out.length===1)break;
  }
  return out.join('\n');
}
export function searchContent(index, query, scope=''){
  if(!index||!Array.isArray(index.docs))return [];
  const terms=queryTerms(query);
  if(!terms.length)return [];
  const lowered=lowerText(query);
  const groups=[];
  for(const [main,names] of Object.entries(index.aliases||{})){
    const all=[main,...names];
    if(all.some(name=>nameHit(lowered,name)))groups.push(all);
  }
  const candidates=[...new Set([...terms,...groups.flat()])];
  const results=[];
  for(const doc of index.docs){
    if(scope&&doc.p!==scope&&!doc.p.startsWith(scope+'/'))continue;
    const heading=lowerText([doc.p,doc.t,doc.k].filter(Boolean).join(' '));
    const bodyText=doc.b||'';
    const body=lowerText(bodyText);
    const commandLines=(()=>{
      let fenced=false;const out=[];
      for(const raw of bodyText.split(/\r?\n/)){
        const line=raw.trim();
        if(/^(`{3,}|~{3,})/.test(line)){fenced=!fenced;continue;}
        if(!line)continue;
        if(fenced||/^`[^`]+`$/.test(line))out.push(line);
      }
      return lowerText(out.join('\n'));
    })();
    let score=0,literal=0;
    for(const term of terms){
      if(nameHit(heading,term)){score+=8;literal+=4;}
      if(nameHit(body,term)){score+=3;literal+=2;}
      if(commandLines&&nameHit(commandLines,term)){score+=4;literal+=2;}
    }
    for(const group of groups){
      if(group.some(name=>nameHit(heading,name)))score+=10;
      if(group.some(name=>nameHit(body,name)))score+=4;
      if(commandLines&&group.some(name=>nameHit(commandLines,name)))score+=6;
    }
    if(!score)continue;
    if(doc.c)score*=1.2;
    results.push({p:doc.p,t:doc.t||doc.p.replace(/^.*\//,'').replace(/\.md$/i,''),c:doc.c||'',snippet:commandSnippet(doc.b,candidates),score,literal});
  }
  return results.sort((a,b)=>b.score-a.score||b.literal-a.literal||a.p.length-b.p.length||(a.p<b.p?-1:a.p>b.p?1:0)).slice(0,80);
}

export function subjectRows(guide){
  const remaining=new Map((guide.folders.get('知识库')?.children||[]).map(f=>[f.name,f]));
  const groups=subjects.map(([label,names])=>{
    const rows=[];
    for(const name of names){
      const item=remaining.get(name);
      if(!item)continue;
      rows.push(item);
      remaining.delete(name);
    }
    return [label,rows];
  }).filter(([,rows])=>rows.length);
  if(remaining.size)groups.push(['其他主题',[...remaining.values()]]);
  return groups;
}

export function topicExamples(folder){
  const desired=shortcuts[folder.name]||[];
  const picked=desired.map(s=>folder.children.find(f=>f.name===s)).filter(Boolean);
  const rest=folder.children.filter(f=>!picked.includes(f)&&!['基础与实践','学习参考','上游原文','原始资料'].includes(f.name));
  const names=[];
  for(const child of [...picked,...rest]){
    const label=pretty(child.name);
    // Keep the examples on a single short line without cutting a word in half.
    if([...names,label].join('、').replace(/[^\x00-\x7f]/g,'xx').length>19)continue;
    names.push(label);
    if(names.length===2)break;
  }
  return names.join('、');
}
