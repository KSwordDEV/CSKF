import assert from 'node:assert/strict';
import { createGuide, searchGuide, searchContent, subjectRows, topicExamples, isPrivate, upRoute, fileDirectory, directoryTarget, expandTree, articleName, readingBody } from '../docs/guide.js';
const g=createGuide({
  '知识库/网络流量/HTTP协议':[['01.md','HTTP 请求基础'],['02.md','HTTP 响应']],
  '知识库/网络流量/DNS解析':[['lookup.md','DNS 查询']],
  '知识库/网络流量/本地阅读':[['hidden.md','本地']],
  '知识库/Web安全/登录':[['login.md','Cookie 标记']],
  '知识库/未来分类/专题':[['README.md','']],
  '学习任务':[['审查.md','审查配置']],
  '学习任务/学习路线':[['Web安全阅读路线.md','Web 安全基础'],['安全学习路线.md','安全学习路线']],
});
assert.equal(g.docs.length,8);
assert.equal(searchGuide(g,'http 请求').length,1);
assert.equal(searchGuide(g,'ＨＴＴＰ').length,2);
assert.equal(searchGuide(g,'ＷＥＢ 安全','知识库/Web安全').length,1);
assert.equal(searchGuide(g,'login')[0].label,'Cookie 标记');
assert.equal(searchGuide(g,'本地').length,0);
assert.ok(isPrivate('知识库/..'));
assert.equal(g.tasks.length,1);
assert.equal(g.routes[0].name,'安全学习路线.md');
assert.equal(g.folders.get('知识库/网络流量').count,3);
assert.equal(topicExamples(g.folders.get('知识库/网络流量')),'HTTP 协议、DNS 解析');
assert.equal(subjectRows(g).at(-1)[1][0].name,'未来分类');
const dir='知识库/云与容器/Kubernetes安全工程',file=dir+'/教程.md';
const opened=expandTree(['项目文档'],dir);
assert.deepEqual([...opened].sort(),['项目文档','知识库','知识库/云与容器',dir].sort());
const siblings=expandTree(opened,'知识库/Linux');
const folded=expandTree(siblings,'知识库','知识库/云与容器');
assert.deepEqual([...folded].sort(),['项目文档','知识库','知识库/Linux'].sort());
assert.ok(siblings.has(dir)); // back/forward snapshots remain intact
assert.equal(expandTree(folded,'','').size,0);
assert.equal(expandTree([],'知识库/本地阅读/内部').size,0);
assert.ok(expandTree(['知识库/Linux2'],'知识库','知识库/Linux').has('知识库/Linux2'));
const category={view:'home',dir}, raw={view:'files',dir};
const v='a'.repeat(40), old='b'.repeat(40);
assert.deepEqual(directoryTarget({...raw,v},v),{page:null,folder:dir});
assert.deepEqual(directoryTarget({view:'files',v},v),{page:null,folder:''});
assert.deepEqual(directoryTarget({...raw,v},v,true),{page:{view:'home',v},folder:dir});
assert.deepEqual(directoryTarget({...raw,v},old),{page:{view:'home',v},folder:dir});
assert.deepEqual(directoryTarget(category,v),{page:category,folder:null});
assert.deepEqual(upRoute({view:'read',file}),category);
assert.deepEqual(upRoute(category),{view:'home',dir:'知识库/云与容器'});
assert.deepEqual(upRoute(upRoute(category)),{view:'home'});
assert.deepEqual(upRoute({view:'read',from:'files',file}),raw);
assert.deepEqual(upRoute(raw),{view:'files',dir:'知识库/云与容器'});
assert.deepEqual(upRoute({view:'read',file:'学习任务/学习路线/起步.md'}),{view:'routes'});
assert.deepEqual(upRoute({view:'read',file:'学习任务/练习.md'}),{view:'tasks'});
assert.deepEqual(upRoute({view:'search',dir:'知识库/云与容器'}),{view:'home'});
assert.equal(fileDirectory(category),dir);
assert.equal(fileDirectory({view:'changes',change:file}),dir);
assert.deepEqual(upRoute({view:'changes',change:file}),raw);
assert.equal(fileDirectory({view:'read',file}),dir);
assert.equal(fileDirectory({view:'routes'}),'学习任务/学习路线');
assert.equal(fileDirectory({view:'tasks'}),'学习任务');
assert.equal(articleName('10-HTTP请求方法.md'),'HTTP 请求方法');
const metadata='---\ntitle: HTTP request methods\nslug: Web/HTTP\n---\n';
assert.equal(readingBody(metadata+'## Methods'),'## Methods');
assert.equal(readingBody(metadata.replaceAll('\n','\r\n')+'## Methods'),'## Methods');
assert.equal(readingBody('示例\n'+metadata),'示例\n'+metadata);
assert.equal(readingBody('---\n正文\n---\n'),'---\n正文\n---\n');
const sIdx={
  ref:'a'.repeat(40),
  aliases:{'系统版本':['windows 版本','操作系统识别','系统指纹','-o']},
  docs:[
    {p:'知识库/Web安全/扫描与结果判读/nmap系统识别.md',t:'nmap 操作系统与路由',c:'证据状态：靶场实测 ｜ 适用版本：nmap 7.9x',k:'服务：操作系统指纹识别 ｜ 动作：识别目标 OS ｜ 工具：nmap',b:'## 操作系统识别\n`nmap -sT -O --osscan-guess -p 80 <TARGET_IP>`\n条件：授权目标使用。\n'},
    {p:'知识库/Windows/操作命令卡/进程与系统信息.md',t:'系统信息',c:'证据状态：靶场实测 ｜ 适用版本：Windows 10',k:'动作：查看系统版本 ｜ 工具：ver',b:'`ver`\n条件：本机查询。\n'},
  ],
};
const versionHits=searchContent(sIdx,'Windows 版本');
assert.equal(versionHits.length,2);
const nmapHit=versionHits.find(h=>h.p.endsWith('nmap系统识别.md'));
assert.ok(nmapHit&&nmapHit.snippet.includes('nmap -sT -O'));
assert.equal(searchContent(sIdx,'nmap 系统版本')[0].p,nmapHit.p);
assert.equal(searchContent(sIdx,'windows 版本','知识库/Windows')[0].p,'知识库/Windows/操作命令卡/进程与系统信息.md');
console.log('Guide navigation & search passed');
