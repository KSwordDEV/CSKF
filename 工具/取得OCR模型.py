"""按已登记的固定 URL 取得单个简体中文 OCR 模型，校验后写本地缓存。

只在用户运行此命令时联网；模型字节不进入 Git，来源许可与摘要随仓库发布。
普通文字查询、图件查看及知识树导航不依赖此模型。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from kb_storage import Storage, fetch_bytes, writer_lock

COMMIT = '87416418657359cb625c412a48b6e1d6d41c29bd'
MODEL_SHA256 = 'a5fcb6f0db1e1d6d8522f39db4e848f05984669172e584e8d76b6b3141e1f730'
MODEL_BYTES = 2_469_156
MODEL_PATH = '本地缓存/模型/tessdata/chi_sim.traineddata'
MODEL_URL = f'https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/{COMMIT}/chi_sim.traineddata'


def main():
    root = Path(__file__).resolve().parent.parent
    target = root / MODEL_PATH
    with writer_lock(root):
        store = Storage(root)
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == MODEL_SHA256:
            print('中文 OCR 模型已存在且摘要一致。')
            return
        # 精确大小是该提交的固定文件长度，上限不随 HTTP 服务端声明扩大。
        maximum = MODEL_BYTES
        store.check(maximum * 2 + 1_000_000, rescan=True)
        data, _ = fetch_bytes(MODEL_URL, maximum=maximum)
        if len(data) != maximum or hashlib.sha256(data).hexdigest() != MODEL_SHA256:
            raise ValueError('模型大小或 SHA-256 不符，未保存')
        store.write(MODEL_PATH, data)
        print(f'已取得中文 OCR 模型：{MODEL_PATH}（{len(data):,} 字节）')


if __name__ == '__main__':
    main()
