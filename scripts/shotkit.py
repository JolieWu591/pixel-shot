# -*- coding: utf-8 -*-
"""shotkit — 把「终端 / vim / 桌面应用界面」渲染成像素级 PNG 的工具库。

核心思想：界面截图本质是「带格式的等宽文本 + 几个彩色方块」。
所以不要让图像模型去"画"它（模型会把命令写错），
而是用 HTML+CSS 摆好界面，交给 Chrome 的排版引擎渲染成 PNG ——
文字是真字形，100% 准确，且完全离线、零成本、可复现。

对外入口：
    terminal_html(...)  → Windows Terminal 里的终端页签（PowerShell / WSL Ubuntu 两种样式）
    vim_html(...)       → 同一个终端里跑 vim（行号 + 多语言语法高亮 + 状态栏）
    win_html(...)       → Windows 10 桌面应用窗口（浅色标题栏 + Win10 任务栏）
    plan_times(...)     → 时间轴：按「开始时间 → 截止时间」区间给每张图分配时间戳
每个函数返回 (html, height_px)，height 必须原样传给 Chrome 的 --window-size，
否则底部会被截掉或留黑边。
"""
import datetime
import html
import os
import random
import re
import shutil
import socket
import subprocess
import tempfile

__all__ = [
    "terminal_html", "vim_html", "win_html", "win_html_fixed", "render_items",
    "plan_times", "fmt_clock", "fmt_mtime", "fmt_since", "fmt_logstamp", "fmt_cn_date",
    "ps_prompt", "wsl_prompt", "lang_of_path",
    "detect_user", "detect_host", "detect_home",
    "TERM_WIDTH", "TERM_LINE_H", "WIN_TASKBAR_H", "GUI_CSS",
]

# ---------------------------------------------------------------- 尺寸常量
TERM_WIDTH = 1400      # 终端窗口宽（逻辑像素）
TERM_LINE_H = 23       # 终端行高
TERM_TABS_H = 40       # Windows Terminal 标签栏高
TERM_PAD_T = 10        # 正文上内边距
TERM_PAD_B = 14        # 正文下内边距
VIM_PAD_T = 6
VIM_STATUS_H = 23
VIM_STATUS_MT = 8
WIN_TASKBAR_H = 48     # Win10 任务栏高
WIN_TITLE_H = 32

# 两种终端样式的配色（像素采样实测）
_STYLE_PS = {
    "bg": "#0C0C0C", "fg": "#CCCCCC",
    "user": "#CCCCCC", "path": "#838383", "bold": "#CCCCCC",
    "psk": "#CCCCCC", "pspath": "#838383",
    "tab": "Windows PowerShell", "icon": "ps", "status_bg": "#202020",
}
_STYLE_WSL = {
    "bg": "#300A24", "fg": "#FFFFFF",
    "user": "#26A269", "path": "#729fcf", "bold": "#FFFFFF",
    "psk": "#FFFFFF", "pspath": "#729fcf",
    "tab": "Ubuntu-24.04", "icon": "ubu", "status_bg": "#300A24",
}


def esc(s):
    return html.escape(s, quote=False)


# ---------------------------------------------------------------- 提示符

def detect_user():
    """当前系统用户名（提示符里用）。自探 —— 不写死任何人的真值。"""
    for k in ("USERNAME", "USER", "LOGNAME"):
        v = os.environ.get(k)
        if v:
            return v
    try:
        import getpass
        return getpass.getuser()
    except Exception:
        return "user"


def detect_host():
    """本机主机名（提示符里用）。自探。"""
    return os.environ.get("COMPUTERNAME") or socket.gethostname() or "localhost"


def detect_home():
    """家目录（PowerShell 提示符里用）。自探。"""
    return os.path.expanduser("~")


def ps_prompt(cwd=None):
    """Windows PowerShell 提示符（PS 灰白 / 路径暗灰 / > 灰白）。"""
    return "PS %s> " % (cwd or detect_home())


def wsl_prompt(user=None, host=None, path="~"):
    """WSL Ubuntu 提示符（user@host 绿加粗 / 路径蓝 / $ 白）。"""
    return "%s@%s:%s$ " % (user or detect_user(), host or detect_host(), path)


# ---------------------------------------------------------------- 着色
_PS1 = re.compile(r"^([A-Za-z0-9_.-]+@[A-Za-z0-9_.-]+)(:)([^\s$]*)(\$)(\s?)(.*)$")
_PSPROMPT = re.compile(r"^(PS)(\s+)([A-Za-z]:\\[^\s>]*)(>)(\s?)(.*)$")
_FTP = re.compile(r"^(ftp)>\s?(.*)$")
_LABEL = re.compile(r"^(\s*)([A-Za-z][A-Za-z ]*?):(\s.*)$")
_SYSCTL_LABELS = ("Loaded", "Active", "Main PID", "Docs", "Process", "Tasks",
                  "Memory", "CGroup", "Control")


def colorize_terminal_line(line):
    """把一行终端文本转成带颜色的 HTML。

    识别的模式：
      · bash 提示符  `user@host:path$ cmd`（user@host 绿 / path 蓝 / $ 白）
      · PowerShell  `PS C:\\path> cmd`（PS 灰白 / path 暗灰 / > 灰白）
      · `ftp>` 提示符
      · systemctl status 的 ● 与粗体标签
      · `[时间戳]` 开头的日志行
    其余原样转义。
    """
    m = _PSPROMPT.match(line)
    if m:
        kw, sp, path, gt, gap, cmd = m.groups()
        return ('<span class="psk">%s</span>%s<span class="psp">%s</span>'
                '<span class="b">%s</span>%s%s'
                % (esc(kw), esc(sp), esc(path), esc(gt), esc(gap), esc(cmd)))
    m = _PS1.match(line)
    if m:
        user, colon, path, dollar, sp, cmd = m.groups()
        return ('<span class="u">%s</span>%s<span class="p">%s</span>'
                '<span class="b">%s</span>%s%s'
                % (esc(user), colon, esc(path), dollar, sp, esc(cmd)))
    m = _FTP.match(line)
    if m:
        return '<span class="b">ftp&gt;</span> %s' % esc(m.group(2))
    if line.startswith("\u25cf "):
        return '<span class="g">\u25cf</span> %s' % esc(line[2:])
    m = _LABEL.match(line)
    if m and m.group(2) in _SYSCTL_LABELS:
        return '%s<span class="b">%s:</span>%s' % (m.group(1), esc(m.group(2)), esc(m.group(3)))
    if re.match(r"^\[[^\]]+\]\s", line):
        return '<span class="dim">%s</span>' % esc(line)
    return esc(line)


# ---------------------------------------------------------------- vim 语法高亮
# 每种语言：行注释前缀 / 块注释对 / 关键字 / 内置类型 / 字符串引号
_LANG_RULES = {
    "java": {
        "line_cmt": ("//",), "block_cmt": ("/*", "*/"), "quotes": "\"",
        "kw": {"public", "private", "protected", "static", "final", "void", "class", "interface",
               "extends", "implements", "new", "return", "if", "else", "for", "while", "do",
               "switch", "case", "break", "continue", "try", "catch", "finally", "throw",
               "throws", "import", "package", "instanceof", "synchronized", "abstract", "enum",
               "super", "this", "null", "true", "false", "assert", "native", "strictfp"},
        "types": {"String", "int", "long", "double", "float", "boolean", "char", "byte", "short",
                  "Object", "Integer", "Double", "Long", "Boolean", "Character", "List", "Map",
                  "Set", "ArrayList", "HashMap", "Exception", "RuntimeException", "System",
                  "Math", "Arrays", "Collections", "Scanner", "File", "Thread"},
    },
    "python": {
        "line_cmt": ("#",), "quotes": "\"'",
        "kw": {"def", "class", "if", "elif", "else", "for", "while", "return", "import", "from",
               "as", "try", "except", "finally", "raise", "with", "lambda", "None", "True",
               "False", "and", "or", "not", "in", "is", "pass", "break", "continue", "global",
               "nonlocal", "yield", "assert", "del", "async", "await", "print"},
        "types": {"int", "str", "float", "bool", "list", "dict", "set", "tuple", "bytes",
                  "object", "range", "enumerate", "zip", "len", "open", "sorted", "sum",
                  "min", "max", "abs", "round", "input", "type", "super", "self"},
    },
    "go": {
        "line_cmt": ("//",), "block_cmt": ("/*", "*/"), "quotes": "\"`",
        "kw": {"package", "import", "func", "var", "const", "type", "struct", "interface",
               "map", "chan", "go", "defer", "return", "if", "else", "for", "range", "switch",
               "case", "default", "break", "continue", "fallthrough", "select", "nil", "true",
               "false", "goto"},
        "types": {"string", "int", "int8", "int16", "int32", "int64", "uint", "uint8", "uint64",
                  "float32", "float64", "bool", "byte", "rune", "error", "any", "make", "new",
                  "len", "cap", "append", "copy", "panic", "recover", "print", "println"},
    },
    "c": {
        "line_cmt": ("//",), "block_cmt": ("/*", "*/"), "quotes": "\"",
        "kw": {"if", "else", "for", "while", "do", "switch", "case", "default", "break",
               "continue", "return", "goto", "sizeof", "struct", "union", "enum", "typedef",
               "static", "extern", "const", "volatile", "register", "inline", "NULL"},
        "types": {"int", "char", "long", "short", "float", "double", "void", "unsigned",
                  "signed", "size_t", "FILE", "bool"},
    },
    "cpp": {
        "line_cmt": ("//",), "block_cmt": ("/*", "*/"), "quotes": "\"",
        "kw": {"if", "else", "for", "while", "do", "switch", "case", "default", "break",
               "continue", "return", "goto", "sizeof", "struct", "class", "namespace", "using",
               "template", "typename", "new", "delete", "this", "nullptr", "true", "false",
               "try", "catch", "throw", "virtual", "override", "friend", "public", "private",
               "protected", "explicit", "constexpr", "auto", "NULL"},
        "types": {"int", "char", "long", "short", "float", "double", "void", "bool",
                  "unsigned", "signed", "size_t", "string", "vector", "map", "set", "cout",
                  "cin", "endl", "std"},
    },
    "js": {
        "line_cmt": ("//",), "block_cmt": ("/*", "*/"), "quotes": "\"'`",
        "kw": {"const", "let", "var", "function", "return", "if", "else", "for", "while", "do",
               "switch", "case", "default", "break", "continue", "new", "class", "extends",
               "super", "this", "typeof", "instanceof", "async", "await", "try", "catch",
               "finally", "throw", "import", "export", "from", "as", "delete", "in", "of",
               "yield", "null", "undefined", "true", "false"},
        "types": {"string", "number", "boolean", "any", "void", "object", "Array", "Object",
                  "Promise", "Map", "Set", "JSON", "Math", "Date", "console", "document",
                  "window", "require", "module", "exports"},
    },
    "sh": {
        "line_cmt": ("#",), "quotes": "\"'",
        "kw": {"if", "then", "else", "elif", "fi", "for", "while", "until", "do", "done",
               "case", "esac", "function", "return", "export", "local", "source", "echo",
               "cd", "set", "unset", "exit", "trap", "shift", "read", "test", "alias",
               "sudo", "apt", "apt-get", "yum", "systemctl", "ls", "cd", "mkdir", "rm",
               "cp", "mv", "cat", "grep", "chmod", "chown", "sudo"},
        "types": {"$HOME", "$PATH", "$USER", "$?"},
    },
    "sql": {
        "line_cmt": ("--",), "block_cmt": ("/*", "*/"), "quotes": "'",
        "kw": {"SELECT", "FROM", "WHERE", "INSERT", "INTO", "VALUES", "UPDATE", "SET",
               "DELETE", "CREATE", "TABLE", "ALTER", "DROP", "INDEX", "VIEW", "JOIN", "LEFT",
               "RIGHT", "INNER", "OUTER", "ON", "GROUP", "BY", "ORDER", "HAVING", "LIMIT",
               "OFFSET", "AND", "OR", "NOT", "NULL", "AS", "DISTINCT", "COUNT", "SUM",
               "AVG", "MIN", "MAX", "PRIMARY", "KEY", "FOREIGN", "REFERENCES", "DEFAULT"},
        "types": {"INT", "VARCHAR", "CHAR", "TEXT", "DATE", "DATETIME", "TIMESTAMP",
                  "BOOLEAN", "DECIMAL", "FLOAT", "DOUBLE", "SERIAL"},
    },
}
# js / ts 共用一套
_LANG_RULES["ts"] = dict(_LANG_RULES["js"])
_LANG_RULES["ts"]["kw"] = set(_LANG_RULES["js"]["kw"]) | {
    "interface", "type", "enum", "implements", "readonly", "public", "private",
    "protected", "abstract", "declare", "namespace", "as", "infer", "keyof"}
_LANG_RULES["ts"]["types"] = set(_LANG_RULES["js"]["types"]) | {
    "string", "number", "boolean", "any", "unknown", "never", "void"}

_LANG_BY_EXT = {
    ".java": "java", ".py": "python", ".pyw": "python", ".go": "go",
    ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp", ".hpp": "cpp",
    ".js": "js", ".mjs": "js", ".cjs": "js", ".ts": "ts", ".tsx": "ts",
    ".json": "json", ".xml": "xml", ".xsd": "xml", ".yaml": "yaml", ".yml": "yaml",
    ".sh": "sh", ".bash": "sh", ".zsh": "sh", ".sql": "sql",
    ".conf": "conf", ".cfg": "conf", ".ini": "conf", ".properties": "conf",
    ".md": "md", ".markdown": "md", ".txt": "txt", ".text": "txt",
}


def lang_of_path(path):
    """按扩展名猜语言；认不出 → 'conf'（不报错）。"""
    ext = os.path.splitext(path or "")[1].lower()
    return _LANG_BY_EXT.get(ext, "conf")


def _frag(kind, text):
    return '<span class="%s">%s</span>' % (kind, esc(text))


def _code_fragments(line, rules):
    """C 家族通用分词：注释 / 字符串 / 数字 / 关键字 / 类型 / 函数名 / 其它。"""
    line_cmt = rules.get("line_cmt", ())
    block_cmt = rules.get("block_cmt")
    quotes = rules.get("quotes", "\"")
    kw = rules.get("kw", set())
    types = rules.get("types", set())
    out = []
    buf = []
    i, n = 0, len(line)

    def flush():
        if buf:
            out.append(("plain", "".join(buf)))
            del buf[:]

    while i < n:
        ch = line[i]
        if block_cmt:
            start, end = block_cmt
            if line.startswith(start, i):
                j = line.find(end, i + len(start))
                if j == -1:
                    flush()
                    out.append(("cmt", line[i:]))
                    i = n
                    break
                flush()
                out.append(("cmt", line[i:j + len(end)]))
                i = j + len(end)
                continue
        hit = None
        for p in line_cmt:
            if p and line.startswith(p, i):
                hit = p
                break
        if hit:
            flush()
            out.append(("cmt", line[i:]))
            i = n
            break
        if ch in quotes:
            j = i + 1
            while j < n:
                if line[j] == "\\":
                    j += 2
                    continue
                if line[j] == ch:
                    break
                j += 1
            flush()
            out.append(("str", line[i:min(j + 1, n)]))
            i = min(j + 1, n)
            continue
        if ch.isdigit():
            j = i
            while j < n and (line[j].isdigit() or line[j] in "._xXaAbBcCdDeEfF"):
                j += 1
            flush()
            out.append(("num", line[i:j]))
            i = j
            continue
        if ch.isalpha() or ch == "_":
            j = i
            while j < n and (line[j].isalnum() or line[j] in "_$"):
                j += 1
            word = line[i:j]
            if word in kw:
                kind = "kw"
            elif word in types:
                kind = "typ"
            elif j < n and line[j] == "(":
                kind = "fn"
            else:
                kind = "plain"
            flush()
            out.append((kind, word))
            i = j
            continue
        buf.append(ch)
        i += 1
    flush()
    return out


def _json_fragments(line):
    out = []
    for m in re.finditer(r'"(?:[^"\\]|\\.)*"|\b(?:true|false|null)\b|-?\d+(?:\.\d+)?', line):
        text = m.group(0)
        kind = "str"
        if text.startswith('"'):
            rest = line[m.end():]
            if re.match(r"\s*:", rest):
                kind = "key"
        elif text in ("true", "false", "null"):
            kind = "kw"
        else:
            kind = "num"
        if m.start() > 0:
            out.append(("plain", line[:m.start()]))
        out.append((kind, text))
        line = line[m.end():]
    if line:
        out.append(("plain", line))
    return out


def _xml_fragments(line):
    out = []
    pos = 0
    for m in re.finditer(r"<!--.*?-->|<\s*/?\s*[A-Za-z_][\w:.-]*|\S+?=\"[^\"]*\"|\"[^\"]*\"|[^<]+", line):
        text = m.group(0)
        if text.startswith("<!--"):
            kind = "cmt"
        elif text.startswith("<"):
            kind = "tag"
        elif text.endswith('"') and "=" in text:
            kind = "attr"
        elif text.startswith('"'):
            kind = "str"
        else:
            kind = "plain"
        if m.start() > pos:
            out.append(("plain", line[pos:m.start()]))
        out.append((kind, text))
        pos = m.end()
    if pos < len(line):
        out.append(("plain", line[pos:]))
    return out


def _yaml_fragments(line):
    out = []
    m = re.match(r"^(\s*)(-\s+)?([^:#]+?)(:)(\s*)(.*)$", line)
    if m and not line.lstrip().startswith("#"):
        ind, dash, key, colon, sp, val = m.groups()
        out.append(("plain", ind + (dash or "")))
        out.append(("key", key))
        out.append(("plain", colon + sp))
        v = val.strip()
        if v.startswith('"') or v.startswith("'"):
            out.append(("str", v))
        elif v in ("true", "false", "null", "yes", "no"):
            out.append(("kw", v))
        elif v:
            out.append(("val", v))
        return out
    if line.lstrip().startswith("#"):
        return [("cmt", line)]
    return [("plain", line)]


def _md_fragments(line):
    out = []
    st = line.lstrip()
    if st.startswith("#"):
        return [("kw", line)]
    if st.startswith(">"):
        return [("cmt", line)]
    pos = 0
    for m in re.finditer(r"\*\*[^*]+\*\*|`[^`]+`|\[[^\]]*\]\([^)]*\)", line):
        if m.start() > pos:
            out.append(("plain", line[pos:m.start()]))
        t = m.group(0)
        kind = "kw" if t.startswith("**") else ("str" if t.startswith("`") else "fn")
        out.append((kind, t))
        pos = m.end()
    if pos < len(line):
        out.append(("plain", line[pos:]))
    return out


def _conf_fragments(line):
    if line.lstrip().startswith("#"):
        return [("cmt", line)]
    m = re.match(r"^(\s*)([A-Za-z_][A-Za-z0-9_.\-]*)(\s*=\s*)(.*)$", line)
    if m:
        ind, k, eq, v = m.groups()
        return [("plain", ind), ("key", k), ("plain", eq), ("val", v)]
    m = re.match(r"^(\s*)(</?)([A-Za-z0-9]+)(.*)$", line)
    if m:
        ind, br, name, rest = m.groups()
        return [("plain", ind), ("tag", br + name), ("attr", rest)]
    if '"' in line:
        parts = re.split(r'("[^"]*")', line)
        return [("str" if p.startswith('"') else "plain", p) for p in parts]
    return [("plain", line)]


def _txt_fragments(line):
    return [("plain", line)]


_SPECIAL_FRAG = {
    "json": _json_fragments, "xml": _xml_fragments, "yaml": _yaml_fragments,
    "md": _md_fragments, "conf": _conf_fragments, "txt": _txt_fragments,
}


def colorize_vim_line(line, idx, lang="conf"):
    """vim 的一行 → HTML（行号 + 语法高亮）。

    支持：java python go c cpp js ts json xml yaml sh sql conf md txt
    认不出的语言退回 conf 规则（**不报错**）。
    """
    rules = _LANG_RULES.get(lang)
    if rules is None:
        frags = _SPECIAL_FRAG.get(lang, _conf_fragments)(line)
    else:
        frags = _code_fragments(line, rules)
    if not frags:
        frags = [("plain", "")]
    body = "".join(_frag(k, t) for k, t in frags)
    return ('<div class="vl"><span class="ln">%d</span>'
            '<span class="cd">%s</span></div>' % (idx, body or "&nbsp;"))


# ---------------------------------------------------------------- CSS
_TERM_BASE_CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:#000}
.wt{width:%(w)dpx;overflow:hidden;background:%(bg)s;
     font-family:"Segoe UI","Microsoft YaHei",sans-serif}
.wt-tabs{height:%(tabs)dpx;background:#202020;display:flex;align-items:flex-end;padding-left:8px}
.wt-tab{height:%(tabh)dpx;display:flex;align-items:center;gap:9px;padding:0 10px 0 12px;
     background:%(bg)s;color:#eaeaea;font-size:12.5px;border-radius:8px 8px 0 0}
.wt-tab .ico{width:14px;height:14px;flex:none;display:block}
.wt-tab .ico.ps{background:#2f7bd4;border-radius:3px}
.wt-tab .ico.ubu{background:#e95420;border-radius:50%%}
.wt-tab .x{color:#9a9a9a;font-size:13px}
.wt-actions{display:flex;align-items:center;gap:14px;color:#c6c6c6;padding:0 10px;
     height:%(tabh)dpx;font-size:15px}
.wt-ctrl{margin-left:auto;display:flex;gap:22px;padding-right:14px;height:%(tabh)dpx;
     align-items:center;color:#c6c6c6;font-size:13px}
.term{padding:%(padt)dpx 14px %(padb)dpx 14px;background:%(bg)s;color:%(fg)s;font-size:16px;
     line-height:%(lh)dpx;white-space:pre}
.u{color:%(user)s;font-weight:bold}
.p{color:%(path)s;font-weight:bold}
.b{color:%(bold)s;font-weight:bold}
.g{color:%(user)s}
.dim{color:#8f8f8f}
.psk{color:%(psk)s;font-weight:bold}
.psp{color:%(pspath)s}
.vim .term{padding:%(vpad)dpx 0 0 0;line-height:%(lh)dpx;white-space:normal}
.vl{display:flex}
.ln{width:46px;text-align:right;padding-right:14px;color:#5f5f5f}
.cd{white-space:pre;padding-right:20px}
.cmt{color:#6c9ec7}
.kw{color:#c4a000}
.typ{color:#5fb95b}
.str{color:#e8e887}
.num{color:#b5cea8}
.fn{color:#8ab4f8}
.key{color:#f8f8f2}
.val{color:#e8e887}
.tag{color:#569cd6}
.attr{color:#9cdcfe}
.status{margin-top:%(vsmt)dpx;background:%(vstat)s;color:#d0d0d0;padding:2px 12px;
     font-size:13px;line-height:1.45;display:flex;justify-content:space-between}
"""


def _term_css(style):
    s = _STYLE_PS if style == "ps" else _STYLE_WSL
    return _TERM_BASE_CSS % dict(
        w=TERM_WIDTH, tabs=TERM_TABS_H, tabh=TERM_TABS_H - 8, padt=TERM_PAD_T,
        padb=TERM_PAD_B, lh=TERM_LINE_H, vpad=VIM_PAD_T, vsmt=VIM_STATUS_MT,
        bg=s["bg"], fg=s["fg"], user=s["user"], path=s["path"], bold=s["bold"],
        psk=s["psk"], pspath=s["pspath"], vstat=s["status_bg"])


WIN_CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:#0a0a0a}
.win{width:%(w)dpx;background:#f3f3f3;border-radius:8px 8px 0 0;overflow:hidden;
     box-shadow:0 0 0 1px #3a3a3a;
     font-family:"Segoe UI","Microsoft YaHei",sans-serif}
.tbar{height:%(th)dpx;background:#f3f3f3;display:flex;align-items:center;
      font-size:12.5px;color:#1a1a1a}
.tbar .app{padding-left:12px;display:flex;align-items:center}
.tbar .app .ico{width:15px;height:15px;border-radius:3px;background:#2f7bd4;
      display:inline-block}
.tbar .ttl{flex:1;text-align:center;color:#3b3b3b}
.tbar .wb{width:112px;display:flex;justify-content:flex-end;gap:20px;
      padding-right:14px;color:#1a1a1a}
.body{background:#fff;font-size:13px;color:#1c1c1c}
.taskbar{height:%(tb)dpx;background:#000;display:flex;align-items:center;padding-right:6px}
.tb-start{width:46px;height:%(tb)dpx;display:grid;grid-template-columns:9px 9px;
      grid-gap:2px;place-content:center}
.tb-start i{width:9px;height:9px;background:#e6e6e6;display:block}
.tb-app{width:36px;height:36px;margin:0 2px;border-radius:5px;background:#1c2330;
      display:flex;align-items:center;justify-content:center}
.tb-app .sq{width:14px;height:14px;border:2px solid #cfd3da;border-radius:2px}
.tb-app .cir{width:14px;height:14px;border-radius:50%%;border:2px solid #cfd3da}
.tb-app .tri{width:0;height:0;border-left:11px solid #cfd3da;
      border-top:6px solid transparent;border-bottom:6px solid transparent}
.tb-gap{flex:1}
.tb-tray{display:flex;align-items:center;gap:11px;color:#d6d8dd;font-size:12px;height:%(tb)dpx}
.tb-chevron{font-size:9px;color:#c9ccd3}
.tb-sq{width:14px;height:11px;border:1px solid #cfd3da;display:block}
.tb-net{width:15px;height:11px;border:1px solid #cfd3da;position:relative;display:block}
.tb-net:after{content:"";position:absolute;left:6px;top:6px;width:1px;height:7px;
      background:#cfd3da}
.tb-vol{width:15px;height:12px;display:flex;align-items:center;justify-content:flex-end}
.tb-vol .cone{width:0;height:0;border-right:9px solid #cfd3da;
      border-top:5px solid transparent;border-bottom:5px solid transparent}
.tb-vol .wave{width:7px;height:9px;border-right:2px solid #cfd3da;border-radius:0 50%% 50%% 0}
.tb-lang{font-size:12px;color:#d6d8dd;padding:0 2px}
.tb-clock{text-align:right;line-height:1.3;color:#d6d8dd;font-size:12px;padding:0 4px}
.tb-bell{width:15px;height:13px;border:1px solid #cfd3da;border-radius:2px;display:block;
      position:relative}
.tb-bell:after{content:"";position:absolute;left:3px;bottom:-4px;width:7px;height:3px;
      background:#cfd3da}
""" % dict(w=TERM_WIDTH, th=WIN_TITLE_H, tb=WIN_TASKBAR_H)

# 桌面应用常用类（FileZilla / 浏览器 这类界面直接拼）
GUI_CSS = """
.menu{height:26px;background:#f3f3f3;border-bottom:1px solid #e2e2e2;display:flex;
      align-items:center;gap:18px;padding:0 12px;font-size:12.5px;color:#222}
.mtool{height:30px;background:#f9f9f9;border-bottom:1px solid #e2e2e2;display:flex;
      align-items:center;gap:22px;padding:0 12px;font-size:12px;color:#333}
.panes{display:flex}
.pane{flex:1;border-right:1px solid #dcdcdc;display:flex;flex-direction:column}
.pane:last-child{border-right:none}
.phead{height:28px;background:#f0f0f0;border-bottom:1px solid #dcdcdc;display:flex;
      align-items:center;justify-content:space-between;padding:0 10px;
      font-size:12.5px;font-weight:600;color:#222}
.plist{flex:1;overflow:hidden;font-size:12.5px}
.prow{display:flex;align-items:center;gap:8px;padding:3px 10px;
      border-bottom:1px solid #f4f4f4}
.prow.sel{background:#dbe9fb}
.prow .ic{width:14px;height:14px;flex:none}
.prow .nm{flex:1;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.prow .sz{color:#8a8a8a;font-size:11.5px}
.bottom{border-top:1px solid #dcdcdc;background:#fff;display:flex;flex-direction:column}
.btabs{height:26px;background:#f0f0f0;border-bottom:1px solid #dcdcdc;display:flex;
      align-items:center;gap:20px;padding:0 12px;font-size:12.5px;color:#333}
.btabs .on{font-weight:700;color:#111;border-bottom:2px solid #2f7bd4;height:100%%;
      display:flex;align-items:center}
.bbody{padding:6px 12px;font-size:12px;color:#222;
      font-family:Consolas,monospace;line-height:1.5}
.status{height:24px;background:#f0f0f0;border-top:1px solid #dcdcdc;display:flex;
      align-items:center;justify-content:space-between;padding:0 12px;
      font-size:12px;color:#222}
"""


# ---------------------------------------------------------------- 时间轴
_DL_RE = re.compile(r"(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})")
_WD = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# ★ 《时间轴》常量（用户 2026-11-25 拍板）
DAY_START_HOUR = 8          # 作息起点：当天 08:00
DAY_END_HOUR = 23           # 作息终点：当天 23:00（绝不跨午夜）
GAP_MIN = 3                 # 同一天内两张图的最小间隔（分钟）
GAP_MAX = 25                # 同一天内两张图的最大间隔（分钟）
PULL_RATIO = 0.25           # 末尾回退比例（区间长度的百分比）
PULL_CAP_DAYS = 3           # 末尾回退上限（天）


def fmt_clock(dt):
    """Win10 任务栏时钟：两行「时:分」+「年/月/日」。"""
    if isinstance(dt, datetime.datetime):
        pass
    elif isinstance(dt, datetime.date):
        dt = datetime.datetime.combine(dt, datetime.time())
    return "%s<br>%d/%d/%d" % (dt.strftime("%H:%M"), dt.year, dt.month, dt.day)


def fmt_mtime(dt):
    """ls -l 的文件时间：2026-11-19 14:03"""
    if isinstance(dt, datetime.date) and not isinstance(dt, datetime.datetime):
        dt = datetime.datetime.combine(dt, datetime.time())
    return dt.strftime("%Y-%m-%d %H:%M")


def fmt_since(dt):
    """systemctl 的 'Active: since ...'：Wed 2026-11-19 14:03:22"""
    if isinstance(dt, datetime.date) and not isinstance(dt, datetime.datetime):
        dt = datetime.datetime.combine(dt, datetime.time())
    return "%s %s %s" % (_WD[dt.weekday()], dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M:%S"))


def fmt_logstamp(dt):
    """日志行时间戳：2026-11-19 14:03:22"""
    if isinstance(dt, datetime.date) and not isinstance(dt, datetime.datetime):
        dt = datetime.datetime.combine(dt, datetime.time())
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def fmt_cn_date(dt):
    """中文日期：2026年11月19日"""
    if isinstance(dt, datetime.datetime):
        pass
    elif isinstance(dt, datetime.date):
        dt = datetime.datetime.combine(dt, datetime.time())
    return "%d年%d月%d日" % (dt.year, dt.month, dt.day)


def _as_moment(v, default_hhmm=(9, 0)):
    """把「日期 / 时刻」解析成 datetime。

    接受：datetime / date / "YYYY-MM-DD" / "YYYY-MM-DD HH:MM"。
    ★ 只给日期时用 default_hhmm 补时刻：
      开始默认 09:00、截止默认 23:59（用户 2026-11-25 拍板）。
    """
    if v is None:
        return None
    if isinstance(v, datetime.datetime):
        return v
    if isinstance(v, datetime.date):
        return datetime.datetime.combine(v, datetime.time(*default_hhmm))
    s = str(v).strip()
    m = _DL_RE.search(s)
    if not m:
        raise ValueError("看不懂的日期: %r（要 YYYY-MM-DD 或 YYYY-MM-DD HH:MM）" % (v,))
    y, mo, d = (int(x) for x in m.groups())
    hm = re.search(r"(\d{1,2}):(\d{2})", s)
    if hm:
        hh, mm = int(hm.group(1)), int(hm.group(2))
    else:
        hh, mm = default_hhmm
    return datetime.datetime(y, mo, d, hh, mm)


def _moment_with_anchor(v, anchor):
    """把 '18:00' 或 '2026-11-24 18:00' 解析成 datetime。

    ★ 裸时刻（只有 HH:MM）挂在 anchor 那一天 —— 用于弃用的 window 别名。
    """
    if v is None:
        return None
    s = str(v).strip()
    if _DL_RE.search(s):
        return _as_moment(s)
    hm = re.search(r"(\d{1,2}):(\d{2})", s)
    if not hm:
        raise ValueError("看不懂的时刻: %r（要 HH:MM 或 'YYYY-MM-DD HH:MM'）" % (v,))
    day = anchor.date() if isinstance(anchor, datetime.datetime) else datetime.date.today()
    return datetime.datetime.combine(day, datetime.time(int(hm.group(1)), int(hm.group(2))))


def _pick_days(ndays, count):
    """从 ndays 天里挑 count 天（均匀铺开，含首尾）。"""
    if count <= 0:
        return []
    if count >= ndays:
        return list(range(ndays))
    if count == 1:
        return [ndays - 1]
    idx, used = [], set()
    for i in range(count):
        j = int(round(i * (ndays - 1) / float(count - 1)))
        while j in used and j < ndays - 1:
            j += 1
        used.add(j)
        idx.append(j)
    return idx


def _session(rng, q, lo, hi, anchor):
    """同一天内 q 个递增时刻（分钟级），全部落在 [lo, hi] 内。

    anchor: "first"（贴 lo）/ "last"（贴 hi）/ "free"（窗内随机）。
    """
    if q <= 0:
        return []
    avail = int((hi - lo).total_seconds() // 60)
    if avail < 0:
        raise ValueError("时间窗异常：%s ~ %s" % (lo, hi))
    if q == 1:
        if anchor == "last":
            return [hi]
        if anchor == "first":
            return [lo]
        return [lo + datetime.timedelta(minutes=rng.randint(0, avail))]
    need = q - 1
    if avail < need:
        raise ValueError("一天 %s 内放不下 %d 张图（至少要 %d 分钟，实际 %d 分钟）"
                         % (lo.strftime("%Y-%m-%d"), q, need, avail))
    gaps = [rng.randint(GAP_MIN, GAP_MAX) for _ in range(need)]
    total = sum(gaps)
    if total > avail:                                # 间隔太长 → 压缩
        scale = avail / float(total)
        gaps = [max(1, int(round(g * scale))) for g in gaps]
        while sum(gaps) > avail:
            big = max(range(len(gaps)), key=lambda i: gaps[i])
            if gaps[big] <= 1:
                break
            gaps[big] -= 1
        if sum(gaps) > avail:
            raise ValueError("一天 %s 内放不下 %d 张图" % (lo.strftime("%Y-%m-%d"), q))
    if anchor == "last":
        start = hi - datetime.timedelta(minutes=sum(gaps))
    elif anchor == "first":
        start = lo
    else:
        start = lo + datetime.timedelta(minutes=rng.randint(0, avail - sum(gaps)))
    out = []
    t = start
    for i in range(q):
        out.append(t)
        if i < len(gaps):
            t = t + datetime.timedelta(minutes=gaps[i])
    return out


def _spread_by_day(rng, count, S, E):
    """把 count 个时间戳铺在 [S, E] 内（★ 区间内分配的唯��实现）。

    · 按天配额：各天可用时长按比例，余数摊开；某天装不下就挪给装得下的日子
    · 同一天内按顺序分钟级递增（3~25 分钟，挤时压到最小 1 分钟）
    · 绝不跨午夜；首日贴 S、末日贴 E
    返回：长度 count 的 datetime 列表（时间递增）。
    """
    if count <= 0:
        return []
    days = []
    d = S.date()
    while d <= E.date():
        days.append(d)
        d += datetime.timedelta(days=1)
    ndays = len(days)

    # ---- 每天的可用窗口（作息 08:00~23:00；装不下就退回自然窗口）
    wins = []
    for d in days:
        d0 = datetime.datetime.combine(d, datetime.time(0, 0))
        d1 = datetime.datetime.combine(d, datetime.time(23, 59))
        nat_lo, nat_hi = max(S, d0), min(E, d1)
        lo = max(nat_lo, datetime.datetime.combine(d, datetime.time(DAY_START_HOUR, 0)))
        hi = min(nat_hi, datetime.datetime.combine(d, datetime.time(DAY_END_HOUR, 0)))
        if lo > hi:
            lo, hi = nat_lo, nat_hi
        wins.append((lo, hi))
    caps = []
    for lo, hi in wins:
        mins = int((hi - lo).total_seconds() // 60)
        caps.append(mins + 1 if mins >= 0 else 0)

    # ---- 按天配额
    if count >= ndays:
        base, rem = divmod(count, ndays)
        quota = [base] * ndays
        if rem:
            for i in range(rem):
                quota[(i * ndays) // rem] += 1
    else:
        quota = [0] * ndays
        for j in _pick_days(ndays, count):
            quota[j] += 1
    # 末日必须有一张 —— 末次时间戳要落在 E（回退后的末尾）
    if quota[-1] == 0 and count > 0:
        donor = None
        for i in range(ndays - 2, -1, -1):          # 优先从中间的日子挪，保住首日锚点
            if quota[i] > 0:
                donor = i
                break
        if donor is None:
            for i in range(ndays - 1):
                if quota[i] > 0:
                    donor = i
                    break
        if donor is not None:
            quota[donor] -= 1
            quota[-1] += 1

    # ---- 某天装不下 → 挪给装得下的日子
    for i in range(ndays):
        if quota[i] <= caps[i]:
            continue
        excess = quota[i] - caps[i]
        quota[i] = caps[i]
        while excess > 0:
            j, best = -1, 0
            for k in range(ndays):
                if k == i:
                    continue
                spare = caps[k] - quota[k]
                if spare > best:
                    best, j = spare, k
            if j < 0:
                raise ValueError("时间区间 %s ~ %s 放不下 %d 张图（单日最多 %d 张）"
                                 % (S.strftime("%Y-%m-%d %H:%M"), E.strftime("%Y-%m-%d %H:%M"),
                                    count, caps[i]))
            take = min(excess, best)
            quota[j] += take
            excess -= take

    # ---- 逐日排
    out = []
    for i, d in enumerate(days):
        q = quota[i]
        if q <= 0:
            continue
        lo, hi = wins[i]
        if i == ndays - 1:
            anchor = "last"
        elif i == 0:
            anchor = "first"
        else:
            anchor = "free"
        out.extend(_session(rng, q, lo, hi, anchor))
    return out


def plan_times(items, start=None, deadline=None, n_experiments=None, seed=None,
               started_at=None, extension_granted=False, now=None,
               pull_ratio=PULL_RATIO, pull_cap_days=PULL_CAP_DAYS,
               window=None):
    """按《时间轴》给每张图分配时间戳。

    ★ 唯一权威实现（规范见 SKILL.md《时间轴》）。
    模型：**开始时间 → 截止时间**一个区间；末尾由「我让你做的时刻」与截止时间
    的关系判定；判定完再按区间长度**等比回退**；区间内按天铺开、天内分钟级递增。

    参数
      start        : **开始时间**（老师把实验材料给我们的时刻）——
                     "YYYY-MM-DD" 或 "YYYY-MM-DD HH:MM"；只给日期按当天 09:00 起算。
                     缺省 → 退化为「截止当天 09:00」（由调用方提示「该问用户了」）。
      deadline     : **截止时间**（提交时刻）—— 同上；只给日期按当天 23:59。
                     缺省 → ValueError。
      started_at   : **我让你做的时刻**（用户开口让我做的那一刻）—— 缺省 = 当前时间。
      extension_granted : 已跟老师申请延期、**老师知道我没按时完成** → 区间起点改成原截止日期。
      n_experiments: 实验个数 N（任意 ≥1）；不给就从 item 的 "exp" 推。
      seed         : 随机种子（便于复现）。
      now          : 覆盖「当前时间」（测试用）。
      pull_ratio   : 末尾回退比例（默认 0.25）。
      pull_cap_days: 末尾回退上限（天，默认 3）。
      window       : ★ **已弃用** —— {"start": "18:00", "end": "21:00"}；
                     等价于 start/deadline（裸时刻挂在截止那天）。

    末尾判定（三种情形）
      ① started_at ≤ deadline            → 区间 [start, started_at]
      ② started_at > deadline 且未获权限  → 区间 [start, deadline]
      ③ started_at > deadline 且已获权限  → 区间 [deadline, started_at]

    回退：pull = min(区间长度 × pull_ratio, pull_cap_days 天) → 末次落在 E_real − pull。
    区间内：按天铺开；同一天内分钟级递增（3~25 分钟）；绝不跨午夜。

    返回 [{"id":…, "exp":…, "time": datetime}, …]
    """
    items = list(items)

    # ---- 弃用别名：window → start / deadline
    if window:
        w = window or {}
        anchor = _as_moment(deadline, (23, 59)) or datetime.datetime.now()
        if start is None and w.get("start"):
            start = _moment_with_anchor(w["start"], anchor)
        if deadline is None and w.get("end"):
            deadline = _moment_with_anchor(w["end"], anchor)

    T = _as_moment(deadline, (23, 59))
    if T is None:
        raise ValueError("缺少截止日期 —— 先问用户「这次作业的截止日期是什么时候？」")

    now = now or datetime.datetime.now()
    A = _as_moment(started_at, (9, 0)) or now

    S_in = _as_moment(start, (9, 0))
    if S_in is None:
        # 缺开始时间 → 退化为「截止当天 09:00 起算」（调用方负责提示回头问用户）
        S_in = T.replace(hour=9, minute=0, second=0, microsecond=0)
        if S_in >= A:
            # 「我让你做的时刻」早于截止日 ⇒ 起点不能晚于末尾，改用末尾当天 08:00
            S_in = A.replace(hour=DAY_START_HOUR, minute=0, second=0, microsecond=0)
            if S_in >= A:
                raise ValueError("缺少开始时间，且无法退化为合法区间 —— "
                                 "请问用户「实验材料是哪天发下来的？」")

    # ---- 末尾判定（§2.2 判定表）
    if A <= T:
        S, E_real = S_in, A
    elif extension_granted:
        S, E_real = T, A
    else:
        S, E_real = S_in, T

    span = E_real - S
    if span <= datetime.timedelta(0):
        raise ValueError("时间区间异常：真实末尾 %s 不晚于区间起点 %s" % (E_real, S))
    pull = min(span * pull_ratio, datetime.timedelta(days=pull_cap_days))
    E = E_real - pull
    # ★ 回退后若末尾落进凌晨（< 08:00）而真实末尾仍在当天 08:00 之后
    #   → 夹到当天 08:00。理由：末尾代表「收尾时刻」，压在凌晨不合作息；
    #   夹紧后仍然严格早于 E_real（回退语义不变）。
    day8 = E.replace(hour=DAY_START_HOUR, minute=0, second=0, microsecond=0)
    if E < day8 <= E_real:
        E = day8
    if E < S:
        E = S

    rng = random.Random(seed)

    # ---- 判定实验个数 N 与每张图属于第几次实验
    exp_of = []
    has_exp = False
    for it in items:
        e = it.get("exp")
        if e is None:
            exp_of.append(None)
        else:
            has_exp = True
            exp_of.append(int(e))
    if has_exp:
        N = max([e for e in exp_of if e is not None]) + 1
        if n_experiments:
            N = max(N, int(n_experiments))
        for i, e in enumerate(exp_of):
            if e is None:
                exp_of[i] = 0
    else:
        N = int(n_experiments) if n_experiments else 1
        if N > 1:
            # 按提交顺序切成 N 段（报告里实验是连着排的）
            n = len(items)
            base, extra = divmod(n, N)
            pos = 0
            for e in range(N):
                size = base + (1 if e < extra else 0)
                for k in range(pos, pos + size):
                    exp_of[k] = e
                pos += size
        else:
            exp_of = [0] * len(items)

    # ---- 区间内分配：按 (exp, 原始下标) 排序 → 保证实验先后
    order = sorted(range(len(items)), key=lambda i: (exp_of[i], i))
    times_sorted = _spread_by_day(rng, len(items), S, E)
    times = [None] * len(items)
    for slot, idx in enumerate(order):
        times[idx] = times_sorted[slot]

    # ---- 回填
    out = []
    for i, it in enumerate(items):
        dt = times[i]
        it["time"] = dt
        it["exp"] = exp_of[i]
        it["clock"] = fmt_clock(dt)
        out.append({"id": it.get("id"), "exp": exp_of[i], "time": dt})
    return out


# ---------------------------------------------------------------- 三个渲染器
def _wt_tabs_html(title, icon):
    return (
        '<div class="wt-tabs">'
        '<div class="wt-tab"><span class="ico %s"></span><span>%s</span>'
        '<span class="x">&#10005;</span></div>'
        '<div class="wt-actions"><span>&#43;</span><span>&#9662;</span></div>'
        '<div class="wt-ctrl"><span>&#8210;</span><span>&#9633;</span>'
        '<span>&#10005;</span></div>'
        '</div>' % (icon, esc(title)))


def terminal_html(lines, title=None, user=None, host=None, style="wsl"):
    """Windows Terminal 里的终端页签。

    style='wsl' → WSL Ubuntu-24.04（紫底 #300A24 / 绿提示符）
    style='ps'  → Windows PowerShell（近黑底 #0C0C0C / 灰提示符）
    提示符写在 lines 的首行里（调用方自己拼，见 ps_prompt / wsl_prompt），这里负责上色。
    """
    s = _STYLE_PS if style == "ps" else _STYLE_WSL
    if title is None:
        title = s["tab"]
    body = "\n".join(colorize_terminal_line(l) for l in lines)
    h = TERM_TABS_H + TERM_PAD_T + len(lines) * TERM_LINE_H + TERM_PAD_B
    html_doc = (
        '<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s</style></head>'
        '<body><div class="wt">%s'
        '<div class="term">%s</div></div></body></html>'
        % (_term_css(style), _wt_tabs_html(title, s["icon"]), body))
    return html_doc, h


def vim_html(lines, path=None, title=None, user=None, host=None, lang=None, style="wsl"):
    """终端里跑 vim：左侧行号、多语言语法高亮、底部状态栏。

    lang 不给就按文件后缀猜（.java → java，.py → python…）；认不出退回 conf。
    """
    s = _STYLE_PS if style == "ps" else _STYLE_WSL
    if title is None:
        title = s["tab"]
    if lang is None:
        lang = lang_of_path(path)
    rows = "".join(colorize_vim_line(l, i, lang) for i, l in enumerate(lines, 1))
    h = TERM_TABS_H + VIM_PAD_T + len(lines) * TERM_LINE_H + VIM_STATUS_MT + VIM_STATUS_H
    html_doc = (
        '<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s</style></head>'
        '<body><div class="wt vim">%s'
        '<div class="term">%s<div class="status"><span>%s</span>'
        '<span>-- INSERT --</span></div></div></div></body></html>'
        % (_term_css(style), _wt_tabs_html(title, s["icon"]), rows, esc(path or "")))
    return html_doc, h


def win_html(body_html, title="", app_icon="#2f7bd4", extra_css="", clock=None):
    """Windows 10 桌面应用窗口：浅色标题栏 + Win10 任务栏（左侧开始按钮/应用，右侧托盘+时钟）。"""
    if clock is None:
        clock = fmt_clock(datetime.datetime.now())
    h = WIN_TITLE_H + WIN_TASKBAR_H
    html_doc = (
        '<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s%s%s</style></head>'
        '<body><div class="win">'
        '<div class="tbar"><div class="app"><span class="ico" style="background:%s"></span></div>'
        '<div class="ttl">%s</div>'
        '<div class="wb"><span>&#8210;</span><span>&#9633;</span><span>&#10005;</span></div></div>'
        '<div class="body">%s</div></div>'
        '<div class="taskbar">'
        '<div class="tb-start"><i></i><i></i><i></i><i></i></div>'
        '<div class="tb-app"><span class="cir"></span></div>'
        '<div class="tb-app"><span class="tri"></span></div>'
        '<div class="tb-app"><span class="sq"></span></div>'
        '<div class="tb-gap"></div>'
        '<div class="tb-tray">'
        '<span class="tb-chevron">&#9650;</span>'
        '<span class="tb-sq"></span><span class="tb-net"></span>'
        '<span class="tb-vol"><span class="cone"></span><span class="wave"></span></span>'
        '<span class="tb-lang">&#20013;</span>'
        '<span class="tb-clock">%s</span>'
        '<span class="tb-bell"></span>'
        '</div></div>'
        '</body></html>' % (WIN_CSS, GUI_CSS, extra_css, app_icon, esc(title),
                            body_html, clock))
    return html_doc, h


def win_html_fixed(body_html, title="", body_height=300, app_icon="#2f7bd4",
                   extra_css="", clock=None):
    """同上，但 body 区域高度固定（避免内容长短影响整图高度）。"""
    css = ".body{height:%dpx;overflow:hidden}" % body_height
    doc, _ = win_html(body_html, title=title, app_icon=app_icon,
                       extra_css=css + extra_css, clock=clock)
    return doc, WIN_TITLE_H + body_height + WIN_TASKBAR_H


# ---------------------------------------------------------------- 批量渲染
def _find_chrome():
    cands = [
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"),
                     "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
                     "Microsoft", "Edge", "Application", "msedge.exe"),
        shutil.which("chrome"), shutil.which("google-chrome"),
        shutil.which("chromium"), shutil.which("msedge"),
    ]
    for c in cands:
        if c and os.path.exists(c):
            return c
    return None


def render_items(items, out_dir, width=TERM_WIDTH, scale=2, work_dir=None,
                 progress=True):
    """items: [{id, kind, ...}]，按 kind 分派到 terminal/vim/win 渲染器。

    kind='term' → lines, style('ps'|'wsl')
    kind='vim'  → lines, path, lang
    kind='win'  → body_html, title, extra_css, body_height
    每张图可带 "time"（datetime）→ win 类自动用它当任务栏时钟；没带就用当前时间。
    返回 [(id, png_path)]，失败的 id 不出现在结果里。
    """
    chrome = _find_chrome()
    if not chrome:
        raise RuntimeError("找不到 Chrome/Edge，无法渲染截图")
    os.makedirs(out_dir, exist_ok=True)
    work_dir = work_dir or tempfile.mkdtemp(prefix="pixelshot_")
    os.makedirs(work_dir, exist_ok=True)
    profile = os.path.join(work_dir, "_profile")
    ok = []
    for it in items:
        kind = it.get("kind", "term")
        dt = it.get("time")
        if dt is None:
            dt = datetime.datetime.now()
        if kind == "term":
            page, h = terminal_html(it["lines"], title=it.get("title"),
                                    user=it.get("user"), host=it.get("host"),
                                    style=it.get("style", "wsl"))
        elif kind == "vim":
            page, h = vim_html(it["lines"], path=it.get("path"),
                               title=it.get("title"), user=it.get("user"),
                               host=it.get("host"), lang=it.get("lang"),
                               style=it.get("style", "wsl"))
        elif kind == "win":
            page, h = win_html_fixed(it.get("body_html", ""),
                                     title=it.get("title", ""),
                                     body_height=it.get("body_height", 300),
                                     app_icon=it.get("app_icon", "#2f7bd4"),
                                     extra_css=it.get("extra_css", ""),
                                     clock=it.get("clock") or fmt_clock(dt))
        else:
            raise ValueError("未知 kind: %s" % kind)
        hp = os.path.join(work_dir, it["id"] + ".html")
        with open(hp, "w", encoding="utf-8") as f:
            f.write(page)
        png = os.path.join(out_dir, it["id"] + ".png")
        if os.path.exists(png):
            os.remove(png)
        cmd = [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
               "--no-first-run", "--no-default-browser-check", "--disable-extensions",
               "--user-data-dir=" + profile,
               "--force-device-scale-factor=%d" % scale,
               "--window-size=%d,%d" % (width, h),
               "--screenshot=" + png,
               "file:///" + hp.replace(os.sep, "/")]
        try:
            subprocess.run(cmd, capture_output=True, timeout=120)
        except subprocess.TimeoutExpired:
            pass
        if os.path.exists(png) and os.path.getsize(png) > 2000:
            ok.append((it["id"], png))
            if progress:
                print("OK   %-24s %6.1f KB  h=%d" %
                      (it["id"], os.path.getsize(png) / 1024.0, h))
        else:
            print("FAIL %-24s (chrome rc/timeout)" % it["id"])
    return ok
