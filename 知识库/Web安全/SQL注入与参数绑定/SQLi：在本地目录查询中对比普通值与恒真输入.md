这个 Bash 与 curl 示例需要自建的 `127.0.0.1:8000` 实验路由，预置商品包含公开和未公开的虚构数据。路由未部署时请求会失败；不要使用真实业务数据。

```bash
# Bash + curl；只请求本机 8000 端口，输出响应体，不写数据库。
# 前提：toy 路由把 category 拼入 WHERE published=true AND category='值'。
curl --silent --show-error --get 'http://127.0.0.1:8000/catalog' --data-urlencode 'category=books'
# 闭合字符串后加入 OR；-- 注释余下引号。只观察预置的虚构商品。
curl --silent --show-error --get 'http://127.0.0.1:8000/catalog' --data-urlencode "category=' OR 1=1--"
# 修复后重复该值应按字面搜索，不能把预置未发布商品返回。
printf '%s\n' '比较返回商品 ID 与 published 字段；500 错误本身不足以证明数据泄漏。'
```

参考 PortSwigger 的 Retrieving hidden data 示例思路，代码为本库另写，目标路由与数据均为 toy 约定。来源：https://portswigger.net/web-security/sql-injection#retrieving-hidden-data 。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

两次请求只读查询，不写数据库。脆弱拼接实现可能返回所有商品，参数化实现应将实验字符串当作普通分类值。本批未执行请求，没有本机实测结果。

相关阅读：

- [SQLi 修复：PostgreSQL 查询把分类值放进绑定参数](SQLi%20修复：PostgreSQL%20查询把分类值放进绑定参数.md)

## 本地参考原文

- PortSwigger的SQL注入：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/PortSwigger的SQL注入/原文.html`；许可未核实，未公开分发。
