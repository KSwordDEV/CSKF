import assert from 'node:assert/strict';
import { createGuide, searchGuide, subjectRows, quickLinks, isPrivate } from '../docs/guide.js';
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
assert.equal(quickLinks(g.folders.get('知识库/网络流量'))[0].name,'HTTP协议');
assert.equal(subjectRows(g).at(-1)[1][0].name,'未来分类');
console.log('Guide navigation & search passed');
