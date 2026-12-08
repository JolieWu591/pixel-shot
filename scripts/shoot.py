# -*- coding: utf-8 -*-
"""shoot.py — 按 JSON 规格批量渲染界面截图。

用法:
    python shoot.py spec.json [--out 输出目录] [--scale 2] [--cols 4]
                              [--start 2026-11-20] [--deadline 2026-11-30]
                              [--extension-granted]

规格文件格式:
{
  "out_dir": "D:/out",          # 可被 --out 覆盖
  "width": 1400,                # 逻辑宽度（默认 1400）
  "scale": 2,                   # 像素密度倍率（默认 2）
  "start": "2026-11-20",        # ★ 开始时间（材料发下来的时刻）—— 只给日期按 09:00
  "deadline": "2026-11-30",     # ★ 截止时间（提交时刻）—— 只给日期按 23:59
  "started_at": "2026-11-25 19:19",  # 「我让你做的时刻」（缺省=当前时间）
  "extension_granted": false,   # 已申请延期、老师知道我没按时完成
  "n_experiments": 1,           # 模板里压了几次实验（任意正整数，不写就按 "exp" 推）
  "items": [
    {"id": "a1", "kind": "term", "style": "wsl", "exp": 0,
     "lines": ["<user>@<host>:~$ ls -l /etc"]},

    {"id": "a2", "kind": "vim",  "style": "wsl", "path": "/etc/hosts",
     "lines": ["127.0.0.1 localhost"]},

    {"id": "a3", "kind": "win",  "title": "App", "body_height": 300,
     "body_html": "<div class='menu'><span>文件</span></div>",
     "extra_css": ".x{}"}
  ]
}

★ 时间戳：**唯一权威处是 skill 的《时间轴》** —— 「开始时间 → 截止时间」一个区间；
  末尾由「我让你做的时刻」与截止时间的关系判定，再按区间长度等比回退，
  区间内按天铺开、天内分钟级递增。
  · 规格里给了 "deadline" → 自动调用 shotkit.plan_times() 给每张图分配时间
  · 单张图想自己定时间 → 直接写 "time": "2026-11-19 14:03"（会覆盖自动分配）
  · 没给 deadline → 不自动分配（终端/vim 的时间要自己写进 lines）
"""
import argparse
import datetime
import json
import os
import sys

# ★ 不写 .pyc —— 免得在 skill 目录里生成 __pycache__（面板的文件清单走磁盘，会算进去）
sys.dont_write_bytecode = True

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shotkit import render_items, plan_times  # noqa: E402


def _apply_times(items, start, deadline, n_experiments, started_at=None,
                 extension_granted=False, window=None):
    """按《时间轴》分配时间戳；单张写了 "time" 的不动。

    start       : 开始时间（材料发下来的时刻）
    deadline    : 截止时间（提交时刻）
    started_at  : 「我让你做的时刻」—— 缺省 = 当前时间
    extension_granted : 已申请延期、老师知道我没按时完成
    window      : ★ 已弃用 —— 等价于 start/deadline
    """
    if not deadline:
        return False
    todo = [it for it in items if not it.get("time")]
    if todo:
        plan_times(todo, start=start, deadline=deadline,
                   n_experiments=n_experiments, started_at=started_at,
                   extension_granted=extension_granted, window=window)
    for it in items:
        t = it.get("time")
        if isinstance(t, str):
            t = datetime.datetime.strptime(t, "%Y-%m-%d %H:%M")
            it["time"] = t
        if it.get("time") is not None and not it.get("clock"):
            from shotkit import fmt_clock
            it["clock"] = fmt_clock(it["time"])
    return True


def main():
    ap = argparse.ArgumentParser(description="按规格渲染界面截图（HTML -> PNG）")
    ap.add_argument("spec", help="规格 JSON 文件")
    ap.add_argument("--out", default=None, help="输出目录（覆盖规格里的 out_dir）")
    ap.add_argument("--scale", type=int, default=None, help="像素密度倍率，默认 2")
    ap.add_argument("--width", type=int, default=None, help="逻辑宽度，默认 1400")
    ap.add_argument("--start", default=None,
                    help="★ 开始时间（材料发下来的时刻）—— YYYY-MM-DD 或 'YYYY-MM-DD HH:MM'")
    ap.add_argument("--deadline", default=None,
                    help="★ 截止时间（提交时刻）—— YYYY-MM-DD 或 'YYYY-MM-DD HH:MM'")
    ap.add_argument("--started-at", default=None,
                    help="「我让你做的时刻」（'YYYY-MM-DD HH:MM'）—— 缺省=当前时间")
    ap.add_argument("--extension-granted", action="store_true",
                    help="已跟老师申请延期、老师知道我没按时完成 → 区间起点改成原截止日期")
    ap.add_argument("--window-start", default=None,
                    help="[已弃用] 等价于 --start")
    ap.add_argument("--window-end", default=None,
                    help="[已弃用] 等价于 --deadline")
    args = ap.parse_args()

    with open(args.spec, encoding="utf-8") as f:
        spec = json.load(f)

    out_dir = args.out or spec.get("out_dir") or "."
    width = args.width or spec.get("width", 1400)
    scale = args.scale or spec.get("scale", 2)
    items = spec.get("items", [])
    if not items:
        print("规格里没有 items")
        return 1

    deadline = args.deadline or spec.get("deadline")
    start = args.start or spec.get("start")
    started_at = args.started_at or spec.get("started_at")
    extension_granted = bool(args.extension_granted or spec.get("extension_granted"))

    # ★ window 降级为别名：window.start → start，window.end → deadline
    window = spec.get("window")
    ws = args.window_start or (window or {}).get("start")
    we = args.window_end or (window or {}).get("end")
    if ws or we:
        if not (ws and we):
            print("⚠ 限时窗口要同时给 start 和 end —— 已忽略")
            window = None
        else:
            window = {"start": ws, "end": we}
            if not start:
                start = ws
            if not deadline:
                deadline = we
            print("⚠ [已弃用] window 已并入 start/deadline —— 以后直接用 --start / --deadline")

    if deadline and not start:
        print("⚠ 没给开始时间（材料发下来的时刻）—— 已退化为「截止当天 09:00 起算」。")
        print("   ★ 按规范应回头问用户：「这次实验材料是哪天发下来的？截止日期是什么时候？」")

    has_time = _apply_times(items, start, deadline, spec.get("n_experiments"),
                             started_at=started_at,
                             extension_granted=extension_granted, window=window)
    if deadline:
        print("时间轴：开始 %s → 截止 %s" % (start or "(缺，退化)", deadline))
        if started_at:
            print("  「我让你做的时刻」%s" % started_at)
        if extension_granted:
            print("  已获权限（老师知道迟交）→ 区间起点改成原截止日期")
    elif any(it.get("exp") is not None for it in items):
        print("⚠ 规格里有 exp（实验序号）但没有 deadline —— 时间轴没法分配，"
              "请在规格里加 \"deadline\" 或命令行加 --deadline")

    print("渲染 %d 张 -> %s （宽 %d，倍率 %d）" % (len(items), out_dir, width, scale))
    ok = render_items(items, out_dir, width=width, scale=scale)
    print("\n完成：成功 %d / 共 %d" % (len(ok), len(items)))
    if has_time:
        ts = [it["time"] for it in items if it.get("time")]
        if ts:
            print("时间轴：%s ~ %s（跨 %d 天）" %
                  (ts[0].strftime("%Y-%m-%d %H:%M"), ts[-1].strftime("%Y-%m-%d %H:%M"),
                   len({t.date() for t in ts})))
        for it in items:
            t = it.get("time")
            if t:
                print("  %-24s exp%-2s %s" % (it.get("id"), it.get("exp"),
                                               t.strftime("%Y-%m-%d %H:%M")))
    return 0 if len(ok) == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
