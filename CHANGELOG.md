# 更新记录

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
