# -*- coding: utf-8 -*-
"""contact_sheet.py — 把一批截图拼成一张联表，用于一次性目视自检。

用法:
    python contact_sheet.py <图片目录> [-o 联表.png] [--cols 4] [--width 1700]

为什么需要它：逐张 read 看 30+ 张很慢；拼成一张联表一眼扫完，
能立刻发现「行距翻倍 / 底部被截 / 颜色不对 / 漏字」这类批量性问题。
"""
import argparse
import glob
import os
import subprocess
import sys
import tempfile

# ★ 不写 .pyc —— 免得在 skill 目录里生成 __pycache__（面板的文件清单走磁盘，会算进去）
sys.dont_write_bytecode = True

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shotkit import _find_chrome  # noqa: E402

HTML = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>'
        'body{background:#222;margin:0;padding:10px;font-family:Consolas,monospace}'
        '.grid{display:grid;grid-template-columns:repeat(__COLS__,1fr);gap:8px}'
        '.c{background:#000;border:1px solid #555}'
        '.c img{width:100%;display:block}'
        '.c span{color:#0f0;font-size:11px;padding:2px 4px;display:block}'
        '</style></head><body><div class="grid">__CELLS__</div></body></html>')


def main():
    ap = argparse.ArgumentParser(description="拼图自检：把一批截图合成一张联表")
    ap.add_argument("img_dir", help="图片目录")
    ap.add_argument("-o", "--out", default=None, help="输出 PNG（默认到临时目录）")
    ap.add_argument("--cols", type=int, default=4, help="列数，默认 4")
    ap.add_argument("--width", type=int, default=1700, help="联表宽度，默认 1700")
    ap.add_argument("--height", type=int, default=5600, help="联表高度，默认 5600")
    args = ap.parse_args()

    chrome = _find_chrome()
    if not chrome:
        print("找不到 Chrome/Edge")
        return 1

    files = sorted(glob.glob(os.path.join(args.img_dir, "*.png")))
    if not files:
        print("目录里没有 PNG：%s" % args.img_dir)
        return 1

    cells = "".join(
        '<div class="c"><img src="file:///%s"><span>%s</span></div>'
        % (os.path.abspath(f).replace("\\", "/"), os.path.basename(f))
        for f in files)
    html = HTML.replace("__COLS__", str(args.cols)).replace("__CELLS__", cells)

    work = tempfile.mkdtemp(prefix="pixelsheet_")
    hp = os.path.join(work, "sheet.html")
    with open(hp, "w", encoding="utf-8") as f:
        f.write(html)
    out = args.out or os.path.join(work, "sheet.png")
    if os.path.exists(out):
        os.remove(out)

    cmd = [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
           "--no-first-run", "--disable-extensions", "--allow-file-access-from-files",
           "--user-data-dir=" + os.path.join(work, "_profile"),
           "--window-size=%d,%d" % (args.width, args.height),
           "--screenshot=" + out, "file:///" + hp.replace(os.sep, "/")]
    subprocess.run(cmd, capture_output=True, timeout=180)

    if os.path.exists(out):
        print("联表已生成：%s （%d 张，%.1f MB）"
              % (out, len(files), os.path.getsize(out) / 1024 / 1024))
        return 0
    print("生成失败")
    return 1


if __name__ == "__main__":
    sys.exit(main())
