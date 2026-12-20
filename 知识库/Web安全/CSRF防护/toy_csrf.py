from secrets import compare_digest
def change_name(req, session, profile):
    # 只接受 POST；避免通过页面导航或资源加载触发 GET 写入。
    if req.get("method") != "POST":
        return 405
    # 本接口采用严格同源策略：缺失 Origin 也拒绝，代理前的外部源配置需固定。
    if req.get("origin") != "http://127.0.0.1:5000":
        return 403
    expected, supplied = session.get("csrf"), req.get("csrf")
    # 先限制 ASCII token 类型，避免 compare_digest 接收错误类型或非 ASCII 文本。
    if not all(isinstance(v, str) and v and v.isascii() for v in (expected, supplied)):
        return 403
    if not compare_digest(expected, supplied):
        return 403
    name = req.get("name")
    if not isinstance(name, str) or not 1 <= len(name) <= 40:
        return 400
    # 所有门槛通过后才修改状态；身份和 profile 归属在调用前验证。
    profile["name"] = name
    return 204
