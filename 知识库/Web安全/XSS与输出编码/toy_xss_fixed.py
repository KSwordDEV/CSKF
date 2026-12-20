from flask import Flask, Response, request
from markupsafe import escape
app = Flask(__name__)
@app.get("/")
def index():
    raw = request.args.get("q", "hello")
    # escape 将 <、>、&、引号转换为 HTML 实体；在最后一次输出时处理原始值。
    safe_text = escape(raw)
    body = "<!doctype html><title>toy</title><p>" + str(safe_text) + "</p>"
    return Response(body, content_type="text/html; charset=utf-8")
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
