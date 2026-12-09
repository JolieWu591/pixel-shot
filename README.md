# pixel-shot · 界面截图渲染（Agent Skill）

把终端 / vim / 桌面应用界面，渲染成**像素级准确的 PNG 截图**。

命令行文字 **100% 准确** —— 因为它不是「画」出来的，是用 HTML+CSS 摆好界面，
交给 Chrome 的排版引擎渲染成 PNG：文字是浏览器真实渲染的字形，错不了。

> **配套件：[`coursework`](https://github.com/JolieWu591/coursework)** —— 作业/实验全流程。
> coursework 的实验报告流程会用这个 skill 出图并插回文档。

---

## 为什么不用图像模型画界面

界面截图（尤其是终端截图）**本质是「带格式的等宽文本 + 几个彩色方块」**，不是一幅画。

让图像模型去「画」它，模型会把 `vsftpd` 写成 `vsftpld`、把 `220 (vsFTPd 3.0.5)` 的括号画歪、
把中文渲染成乱码 —— 而实验报告里的命令是要给人照着敲的，**错一个字就是硬伤**。

正确做法：**用 HTML + CSS 把界面摆出来，交给 Chrome 渲染成 PNG。**
完全离线、零成本、可复现，改一行命令重跑一次就更新。

> 实测对比：同一批 39 张终端截图，HTML→PNG 路线**零错字**；
> 走图像模型时命令与输出的错字率高到必须逐张人工挑错重生成。

---

## 面向谁

**主要面向计算机专业学生** —— 终端、vim、代码编辑器、服务器管理界面，
这些正是实验报告和课程作业里最常要配的图。其它专业如果作业里也需要这类界面截图，同样能用。

**欢迎二开。** 想加新界面样式（新的终端皮肤、新的 IDE 外观、别的桌面系统），
改 `scripts/shotkit.py` 里的 HTML 模板即可。

---

## 安装

### 方法一：skills CLI（推荐）

```bash
npx skills add JolieWu591/pixel-shot
```

### 方法二：git clone（手动）

把仓库 clone 到你的 agent 的 skills 目录：

- **MiniMax Code**：`~/.minimax/skills/`（Windows：`%USERPROFILE%\.minimax\skills\`）
- **Claude Code**：`~/.claude/skills/`（Windows：`%USERPROFILE%\.claude\skills\`）
- **其它 agent**：目录名按你所用 agent 的说明来

```bash
git clone https://github.com/JolieWu591/pixel-shot.git <你的 skills 目录>/pixel-shot
```

---

## 三步工作流

### ① 写规格（JSON）

把每张图要显示什么写成一份 spec，见 [`specs/example.json`](specs/example.json)。三种 `kind`：

```jsonc
{
  "out_dir": "./out",
  "width": 1400,          // 逻辑宽（默认 1400）
  "scale": 2,             // 像素密度倍率（默认 2 → 2800px 宽，肉眼/打印都够）
  "start": "2026-11-20",      // ★ 开始时间（材料发下来的时刻）—— 只给日期按当天 09:00
  "deadline": "2026-11-30",   // ★ 截止时间（提交时刻）—— 只给日期按当天 23:59
  "started_at": "2026-11-28 20:00",  // 「我让你做的时刻」（缺省 = 当前时间）
  "extension_granted": false, // 已申请延期、老师知道我没按时完成
  "n_experiments": 1,        // 模板压了几次实验（任意正整数）
  "items": [
    { "id": "a1", "kind": "term", "style": "wsl", "exp": 0,
      "lines": ["<user>@<host>:~$ sudo apt install vsftpd -y", "..."] },

    { "id": "a2", "kind": "vim",  "style": "wsl", "path": "/etc/hosts",
      "lines": ["127.0.0.1 localhost"] },

    { "id": "a3", "kind": "win",  "title": "App", "body_height": 300,
      "body_html": "<div class=\"menu\">...</div>",   // 可用 GUI_CSS 的现成类
      "extra_css": ".x{...}" }
  ]
}
```

| item 字段 | 干什么 |
|---|---|
| `kind` | `term` 终端 / `vim` 编辑器 / `win` 桌面应用 |
| `style` | `wsl`（WSL Ubuntu）/ `ps`（Windows PowerShell）—— **终端和 vim 都吃这个** |
| `lines` | 纯文本行（提示符写在这一行的开头，见下） |
| `path` | vim 显示的文件路径（**决定用什么语言高亮**） |
| `exp` | 第几次实验（0 起）；时间轴据此分批 |
| `time` | 手动指定这张图的时间（`"2026-11-19 14:03"`），会覆盖自动分配 |

**提示符不用手写** —— `shotkit.ps_prompt()` / `shotkit.wsl_prompt()` 会**自动探测**
本机的家目录、系统用户名、主机名（也可以显式传参覆盖）：

```python
from shotkit import ps_prompt, wsl_prompt
ps_prompt()    # → "PS <家目录>> "
wsl_prompt()   # → "<用户名>@<主机名>:~$ "
```

### ② 渲染

```bash
python scripts/shoot.py specs/example.json --out ./out
# 规格里没写时间轴参数时也可以命令行给：
python scripts/shoot.py specs/example.json --out ./out \
    --start 2026-11-20 --deadline 2026-11-28
# 同日短时段场景（如 18 点上课、21 点下课当场交）：起止都带时刻即可
python scripts/shoot.py specs/example.json --out ./out \
    --start "2026-11-24 18:00" --deadline "2026-11-24 21:00" \
    --started-at "2026-11-24 19:19"
# 迟交了、老师已给权限：
python scripts/shoot.py specs/example.json --out ./out --extension-granted
```

### ③ 目视自检（**别省这一步**）

```bash
python scripts/contact_sheet.py ./out -o sheet.png
```

把整批图拼成一张联表，**一眼扫完 30+ 张**，批量性问题（行距翻倍 / 底部截断 /
颜色不对 / 漏行）会立刻暴露。再对内容关键的几张单独放大核字。

---

## ★《时间轴》

界面截图最容易被看出破绽的地方是**时间戳** —— 所有图时间一样，一看就是批量生成的。

所以本 skill 内置一条时间轴：

> **「开始时间 → 截止时间」一个区间**；末尾由「你让我做的时刻」与截止时间的关系判定；
> 判定完再按区间长度**等比回退**；区间内**按天铺开**，同一天内**分钟级递增**。

| 情形 | 判定 | 区间 | 末尾 |
|---|---|---|---|
| 按时 | 让我做的时刻 ≤ 截止 | [开始, 让我做的时刻] | 让我做的时刻 |
| 迟交·老师不知情 | 让我做的时刻 > 截止，且没获权限 | [开始, 截止] | 截止 |
| 迟交·已获权限 | 让我做的时刻 > 截止，且已获权限 | [截止, 让我做的时刻] | 让我做的时刻 |

- **等比回退**：末尾从真实末尾回退「区间长度的 25%、最多 3 天」⇒ 末次时间戳明显早于截止，
  呈现「提前收尾」而不是「踩点赶工」
- **按天铺开**：每天可放区间是 `[max(开始, 当天 08:00), min(末尾, 当天 23:00)]` ⇒ 不跨午夜、不落凌晨
- **不变量**：全部时间戳严格递增、互不相同、都在区间内、绝不出现未来时间戳；
  实验 e+1 的所有时间都晚于实验 e；同一份 spec 两次跑结果完全一致
- **只问一次**：开工前问「材料是哪天发下来的？截止日期是什么时候？」——你主动说了就不问

### 时间要落到图上的位置（只在一处出现 = 还是露馅）

| 位置 | 用哪个助手 |
|---|---|
| Win10 任务栏的**时钟 + 日期**（两行） | `shotkit.fmt_clock(dt)` → `"09:08<br>2026/11/23"` |
| `ls -l` 的文件 mtime | `shotkit.fmt_mtime(dt)` → `"2026-11-19 14:03"` |
| `systemctl status` 的 `Active: since …` | `shotkit.fmt_since(dt)` → `"Wed 2026-11-19 14:03:22"` |
| 日志行时间戳 | `shotkit.fmt_logstamp(dt)` → `"2026-11-19 14:03:22"` |
| 正文里的中文日期 | `shotkit.fmt_cn_date(dt)` → `"2026年11月19日"` |

---

## 视觉规范

### 终端（`kind: "term"`）—— Windows Terminal，两种样式

| | `style: "ps"`（Windows PowerShell） | `style: "wsl"`（WSL Ubuntu） |
|---|---|---|
| 主体底色 | **#0C0C0C** | **#300A24** |
| 正文前景 | **#CCCCCC** | **#FFFFFF** |
| 提示符 | `PS <家目录>> `：PS 灰白 / 路径 **#838383** / `>` 灰白 | `<用户名>@<主机名>:~$ `：**user@host #26A269** 加粗 / 路径蓝 / `$` 白 |
| 页签标题 | `Windows PowerShell` + 蓝色圆角方块图标 | `Ubuntu-24.04` + 橙色圆形图标 |

- 字体：`Consolas, "Cascadia Mono", "Microsoft YaHei", monospace`
- 额外识别：`systemctl status` 的 `●` 绿点、`Loaded:`/`Active:` 等标签加粗、
  `ftp>` 提示符、`[时间戳]` 开头的日志行变灰

### vim（`kind: "vim"`）—— 同一个终端内

- 左侧行号列 + 底部状态栏（文件路径 + `-- INSERT --`）
- **多语言自动识别**（按 `path` 的扩展名；spec 里可写 `"lang"` 覆盖）：
  `java` `python` `go` `c` `cpp` `js` `ts` `json` `xml` `yaml` `sh` `sql` `conf` `md` `txt`
- 配色（vim 默认观感）：注释蓝 `#6c9ec7` / 关键字暗黄 `#c4a000` / 内置类型绿 `#5fb95b` /
  字符串淡黄 `#e8e887` / 数字 `#b5cea8` / 函数名 `#8ab4f8` / 键名白 / 标签 `#569cd6`
- **认不出的语言退回 `conf` 规则，不报错**

### 桌面应用（`kind: "win"`）—— Windows 10

- 浅色标题栏 + 居中窗口标题 + 右上窗口按钮
- 底部 **Win10 任务栏**（不是 Win11）：纯黑条 · **最左** Windows 开始按钮（白色四格）·
  应用图标 · **最右**托盘 `▲` / 硬件 / 网络 / 音量 / `中` / **时钟 HH:MM + 日期 YYYY/M/D** / 通知中心
- **任务栏图标用 CSS 方块画，不要用 emoji**（emoji 缺字会变豆腐块）
- `body_html` 可直接用 `GUI_CSS` 的现成类：`.menu` `.mtool` `.panes` `.pane`
  `.phead` `.plist` `.prow` `.bottom` `.btabs` `.status`

---

## 踩过的坑（**每条都实际踩过**）

| 坑 | 现象 | 正确做法 |
|---|---|---|
| **高度算不准** | 底部被截掉，或留一大片黑边 | Chrome 的 `--screenshot` 按 `--window-size` 截，**必须精确算**：`终端高 = 页签栏40 + 上内边距10 + 行数×行高23 + 下内边距14`；`Win10 窗口高 = 标题栏32 + body + 任务栏48` |
| **所有图时间一样** | 一看就是批量生成的 | 走《时间轴》：给足「开始→截止」区间，按天铺开，每张互不相同 |
| **日期跑到未来去了** | 交作业的日期比图里的日期还早 | 末尾 ≤「让我做的时刻」≤ 现在，天然不会越界 |
| **整批图挤在截止当天** | 老师一看就是踩点赶工，态度不端正 | 走《时间轴》：**区间按「开始时间→截止时间」铺满**，不是按截止日 |
| **末尾压在截止那一刻** | 看着像最后十分钟才做完 | 末尾**等比回退**（区间长度 25%、最多 3 天）⇒ 末次明显早于截止 |
| **`white-space:pre` 连 div 之间的换行也渲染** | 行距直接翻倍，一屏只显示一半行 | 逐行 div 的场景（vim 行号列表）改 `white-space:normal`，且元素之间**不要插 `\n`** |
| **emoji 图标缺字** | 任务栏图标变成方块 | 用 CSS 画几何图形（`border-radius:50%` 的圆点、2px 边框的正方形、三横线） |
| **提示符路径没上色** | `<用户名>@<主机名>:~$` 里 `~` 是灰的，不像真终端 | 正则要拆成 `user@host` / `:` / `path` / `$` 四段分别上色，别用 `(:\S*?)` 一把抓 |
| **Word COM 写新文件必挂死** | `SaveAs`/`SaveAs2`/**`ExportAsFixedFormat` 导 PDF**/`PrintOut` 全部 CPU 空转、无弹窗、无报错、300 s 不返回（`Save()` 正常） | **docx→pdf 走 LibreOffice headless**（须带独立 profile）；`.docx` 用 python-docx；`.doc` 走「复制成新文件名 → 就地 `Save()`」 |
| **开工前没查已知坑** | 同一个坑第二次重踩，还白烧一小时重新实测 | Word/Office 自动化、docx→pdf 这类任务**先 grep 记忆 + 读 skill 已知边界表**，别从零试 |
| **在原始文件上试写** | 源 docx 被 Word 重存并嵌了字体，206 KB → 4.8 MB、正文多一个字符 | 验证性操作一律先 `Copy-Item` 到临时副本 |
| **`chrome` 与用户正在跑的实例抢 profile** | 截图打不开 / 串号 | 必须带 `--user-data-dir=<临时目录>` |
| **中文变豆腐块** | 终端里的中文发虚或缺字 | 字体栈写 `Consolas, "Microsoft YaHei", monospace` |
| **文件名带 `\`** | `file://` 路径拼不出来 | 用 `path.replace(os.sep, "/")` 换正斜杠，再拼 `file:///` |
| **GUI_CSS 没注入** | 窗口里全是裸文字，没有菜单栏/分栏 | `win_html()` 已经自动注入 `GUI_CSS`，别再自己拼一遍 |

---

## 依赖

| 依赖 | 用途 | 没有会怎样 |
|---|---|---|
| **Python 3.8+** | 跑脚本 | 必需 |
| **Chrome 或 Edge** | 无头渲染 | 必需（会自动找 Chrome，Edge 也能用） |

只依赖标准库，**不需要装任何 pip 包**。

---

## 目录结构

```
pixel-shot/
├── SKILL.md                      行为规范（Agent 读它执行）
├── README.md  LICENSE  CHANGELOG.md
├── specs/example.json            规格示例
├── scripts/
│   ├── shotkit.py                渲染库（终端/vim/桌面应用 HTML + 时间轴）
│   ├── shoot.py                  按规格批量出图
│   └── contact_sheet.py          联表自检
└── tests/
    ├── check_no_pii.py           ★ 个人信息门禁（推之前必跑）
    └── check_structure.py        结构自检
```

---

## 使用须知

- 这个 skill 生成的是**渲染出来的界面图**，不是真实运行截图。
  用在课程作业里请自行确认是否符合所在学校的要求。
- 画面里的用户名 / 主机名默认取**你自己机器**上的真实值（方便截图自洽）；
  需要别的就用 `ps_prompt(cwd=...)` / `wsl_prompt(user=..., host=...)` 显式传参覆盖。

---

## License

MIT — 见 [LICENSE](LICENSE)。欢迎 fork 与二次开发。

作者：[JolieWu591](https://github.com/JolieWu591)
