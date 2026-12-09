# 更新记录

## 3.0.1 — 2026-12-09

### 已知边界表：补全「Word COM 写新文件」的全貌

- 原表只写了 `SaveAs`/`SaveAs2` 挂死。**2026-12-09 实测发现 `ExportAsFixedFormat()`（导 PDF）与
  `PrintOut()`（打印）同样挂死**，且 txt / rtf / docx / 旧版 `.doc` / Flat OPC 全中 ——
  判据是「**写不写新文件**」，不是「什么格式」（给非法目标路径会立刻报错返回，给合法路径才挂）。
- 明确写下「**docx → pdf 一律走 LibreOffice headless**」（本机唯一可用路径，须带独立 profile）：
  实测三个文件共 25 s，而 Word COM `ExportAsFixedFormat` 是 300 s 挂死。
- 新增两条：①「**动手前先查已知坑**」（同类任务的坑早写在记忆与本表里，先 grep 再动手）；
  ②「**验证性操作先 `Copy-Item` 到副本**」（别在原始文件上试写）。

### 同步位置

- `SKILL.md`「已知边界」节、`README.md`「踩过的坑」表 —— 两处同步更新。

## 3.0.0 — 2026-12-08（开源首版）

**这一版把「个人信息」彻底从 skill 本体里拆出去**，让仓库可以公开。

### 提示符改为自探

- `shotkit.ps_prompt()` / `shotkit.wsl_prompt()` 不再写死某台机器的家目录、用户名与主机名，
  改为**自动探测**（`detect_user()` / `detect_host()` / `detect_home()`），也可显式传参覆盖
- 新增 `shotkit.detect_user()` / `detect_host()` / `detect_home()` 三个公开函数

### 提示符的默认值不再写死

- `specs/example.json` 的示例值改成通用占位（`<user>@<host>`、`C:\Users\demo`、`/home/demo`），
  实验室内网 IP 换成 RFC1918 通用示例

### 规则自足（外部用户拿不到私有记忆里的细则）

- SKILL.md 里原本指向另一个仓的「两条优先级链」改为**内联简述**（时间优先级 / 格式优先级），
  不再依赖别的仓的文件路径
- 去掉内部纪要口吻（「某日拍板」这类），改成规则本身的陈述

### 随仓走的门禁

- `tests/check_no_pii.py` —— 个人信息 / 内部黑话 / 教学材料扫描（工作树 + git 全历史 + commit 身份），
  **命中即非零退出**。禁词表用 base64 存，避免脚本自己被判成命中
- `tests/check_structure.py` —— frontmatter / 关键文件 / 语法自检

### 其它

- frontmatter `owner` 改为 GitHub ID
- README：中文为主，说明**主要面向计算机专业学生**，并给出加新界面样式的位置
- MIT License
