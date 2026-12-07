# TD-new-version 技能说明（发版收尾流程）

> 这份文档说明 `td-new-version` 这个技能**要求什么、每一步做什么、怎么验收**。
> 技能本体在 `.dsh/skills/td-new-version/SKILL.md`（本机技能，`.dsh/` 已在 `.gitignore` 里，不进版本库）。
> 本文档是它的「需求说明书」，改技能时同步改这里。

---

## 0. 一句话

**当当前版本的开发已经完成时，运行这个技能，把这个版本的更新日志写对、把版本号与更新日期核对到不出错、然后把软件打成 exe 和安装包交付出去。**

---

## 1. 技能身份

| 项 | 值 |
|---|---|
| 技能名 | `td-new-version` |
| 目录 | `.dsh/skills/td-new-version/SKILL.md` |
| 触发时机 | 用户说「这一版做完了 / 要发版 / 要出安装包 / 整理更新日志 / 核对版本号」 |
| 不做什么 | 不自动提升版本号，不编造更新日志，不删历史交付 |

### 为什么名字是 `td-new-version` 而不是 `TD-new-version`

DSH 的技能名只允许 kebab-case（小写字母、数字、连字符），大写会被**静默忽略** —— 技能目录能建好，但永远不会出现在技能列表里。所以口语里说「TD-new-version」，落盘必须是 `td-new-version`。

---

## 2. 四步流程总览

| 步骤 | 做什么 | 出口条件 |
|---|---|---|
| 一、整理 | 把本版本**实际完成**的事收集出来，按新增 / 变更 / 修复 / 说明归类 | 条目都来自可验证的来源，不是编的 |
| 二、写日志 | 更新应用内 `changelog.py` + 生成 `update log/<版本>.txt` + 同步 README / success.md | 两处日志内容一致，测试数量对得上 |
| 三、核对 | 检查启动画面 / 关于对话框 / 设置页的版本号与更新日期，跑一致性检查 | `check_release_consistency.py` 退出码 0 |
| 四、打包 | PyInstaller 出 exe，NSIS 出安装包，压便携 zip，全部进 `release/` | `--artifacts` 检查退出码 0，沙箱自测 `EXIT=0` |

**顺序不能颠倒**：版本号检查不过，不许打包。

---

## 3. 第一步：整理本版本做了什么

### 3.1 先确定「当前版本到底是什么」

版本真源只有一处：`campus_planner/core.py` 的 `APP_VERSION`，界面上的更新日期是同文件的 `APP_RELEASE_DATE`。

```bat
py -c "from campus_planner import core; print(core.APP_VERSION); print(core.APP_RELEASE_DATE)"
```

**不自动升版本。** 用户只说「这版做完了」就保持现值；只有用户明确说「下一个版本 / 升到 Beta 1.6」才改这两个常量。

开工前做两件事：

```bat
py backup.py pre-td-new-version-<版本号，空格换成->
py -m unittest discover -s tests -q
```

### 3.2 素材来源优先级

1. 当前会话里用户明确提出的需求与修复；
2. `git log --oneline` 与 `git diff`（本版本开发以来的提交）；
3. `campus_planner/changelog.py` 里已有的 `RELEASES` 草稿；
4. `docs/` 下计划文档（如 `docs/beta-1.6-plan.md`）里**已经实现**的部分；
5. `backup/` 里本版本开发前的快照（对比差异）。

### 3.3 硬性要求：区分「已做完」与「计划做」

计划文档里的条目，只有能在代码里验证到才算数。没实现的不许写成已完成。
这是发版日志最容易出的错 —— 写得漂亮但有一半没做，用户装上就发现对不上。

### 3.4 写法

- 每条写「用户能感知的行为」，不写「改了某个函数」；
- ✅「待办支持每日 / 每周 / 一次性三种类型」
- ❌「新增 Task dataclass」
- 条目用 `<b>关键短语</b>` 标粗体（应用内会渲染）；
- 不加 emoji —— Microsoft YaHei 会渲染成方框。

---

## 4. 第二步：更新两处更新日志

### 4.1 应用内更新日志 `campus_planner/changelog.py`

| 要求 | 细节 |
|---|---|
| 位置 | 当前版本必须是 `RELEASES` 的**第一项**（`latest()` 取第一项） |
| 版本号 | 与 `core.APP_VERSION` **完全一致**（`Beta 1.6`，带空格；不是 `Beta1.6`） |
| 日期 | 与 `core.APP_RELEASE_DATE` 一致，格式 `YYYY-MM-DD` |
| 分类标签 | 只能用 `TAG_COLORS` 里已有的键：新增 / 变更 / 修复 / 移除 / 说明 |
| 排版 | 沿用「拾光 ShiGuang」式：版本号 + 日期 + 一句话标题、slogan、分类标签 + 列表 |
| 重复 | 已有草稿就用事实校正，**不重复堆叠** |

> **有测试盯着**：`tests/test_tasks.py` 断言 `changelog.latest().version == core.APP_VERSION`。
> 改了 `APP_VERSION` 忘改 changelog，测试立刻红。

### 4.2 `update log/` 目录的 txt

一个版本一个 txt，文件名是版本号去掉空格：`update log/Beta1.6.txt`。

**必须用模块自己生成**，与应用内保持一致：

```bat
py -c "from pathlib import Path; from campus_planner import changelog; v=changelog.latest(); (Path('update log')/(v.version.replace(' ','')+'.txt')).write_text(changelog.release_plain_text(v), encoding='utf-8')"
```

命令永远作用于「当前版本」，不需要手改版本号，也就不会写错文件名。

输出格式（`release_plain_text`）：标题行 → `发布日期：…` → headline → slogan → `【分类】` → `- 条目`。
`<b>` 与反引号会被自动剥掉。

### 4.3 同步文档

- `README.md`：当前版本号与日期、功能清单、安装说明里的文件名、测试数量；
- `success.md`：当前版本、版本沿革、测试数量。

测试数量是**现场数的**，不手写：

```bat
py -c "import unittest; l=unittest.TestLoader(); print(l.discover('tests', top_level_dir='tests').countTestCases())"
```

`tests/test_regression_debt.py` 的 `TestDocsTestCount` 会现场数一遍并断言 README 与 success.md 两处都对得上。

---

## 5. 第三步：核对版本号与更新日期（不得出错）

### 5.1 为什么这一步最要紧

版本号散落在十几个地方。手工改漏一处，就会装出「界面说 1.6、安装包说 1.5」这种事故 —— 用户装上看到的版本对不上，比不更新还糟。

### 5.2 三处界面都必须显示版本号 + 更新日期

| 位置 | 文件 | 当前写法 |
|---|---|---|
| 启动画面 | `campus_planner/splash.py` | `f"{core.APP_VERSION}  ·  {core.APP_RELEASE_DATE}"` |
| 关于对话框 | `campus_planner/about_dialogs.py` | hero 行版本 + 日期；信息表两行「版本」「发布日期」 |
| 设置页 | `campus_planner/pages/settings.py` | `f"版本 {core.APP_VERSION} · 更新于 {core.APP_RELEASE_DATE} · {core.APP_NAME}"` |

> **设置页这一行原本只写了版本号、漏了更新日期**，2026-12-07 已补齐。
> 补齐的同时暴露了更重要的问题：**这三处一旦有人写成硬编码字符串，下一次发版就会漏改**。
> 所以检查规则是 —— 必须确认它们引用 `core.APP_VERSION` / `core.APP_RELEASE_DATE`，而不是写死文字。

### 5.3 一致性检查脚本（只读，不改文件）

```bat
py tools/check_release_consistency.py
```

它把「不该错的地方」列成一张表逐条核对：

- 版本真源（`APP_VERSION` 非空、`APP_RELEASE_DATE` 是 `YYYY-MM-DD`）；
- 三处界面是否引用了两个常量；
- 应用内更新日志：首项版本号 / 日期与真源一致、有内容分类、无重复版本、有标题与 slogan；
- `update log/<版本后缀>.txt`：存在、首行含版本号、第二行含日期、内容不是空壳；
- `installer/TonyDash.nsi`：`APP_VERSION` / `APP_EXE` / `OutFile` 三个宏一致，**且仍是 UTF-8 带 BOM**；
- `installer/EULA.txt` / `installer/EULA.rtf`：与 `campus_planner/eula.py` 的正文一致，含当前版本与日期；
- `installer/sync_version.py --check` 通过；
- `README.md` / `success.md`：提到当前版本号与日期，测试数量与实际一致。

退出码 0 = 全部一致；非 0 = 逐条打印 `[FAIL]`，修完再往下走。

**这一步不过，不许打包。**

### 5.4 同步安装脚本与用户协议

```bat
py installer/sync_version.py
```

它把 `core.APP_VERSION` 写进 `installer/TonyDash.nsi`（注释行 / `APP_VERSION` / `APP_EXE` / `APP_SRC` / `OutFile` / `VIProductVersion` / 两个 `VIAddVersionKey`）。
脚本用 `newline=""` 读写，保留原换行符。

**用户协议不用手改了**（2026-12-07 起）：协议正文搬到了 `campus_planner/eula.py`，
「版本：」「更新日期：」两行在调用时从 `core.APP_VERSION` / `core.APP_RELEASE_DATE`
直接取。发版时重新生成产物即可：

```bat
py installer/make_eula.py
```

产物与正文是否一致，用 `py installer/make_eula.py --check` 确认。

**协议正文改了也要重新生成** —— 新增功能（新的联网行为、新的系统权限、
新的第三方组件）时要同步改 `campus_planner/eula.py` 的 `SECTIONS`，
否则安装包里还是旧协议。

### 5.5 目检

把关于对话框与更新日志弹窗渲染成截图，确认版本号无多余空格、无方框、无溢出、无截断，当前版本在最上方。启动画面与设置页同样要看一眼。

---

## 6. 第四步：打包（exe + 安装包 + 便携包）

### 6.1 版本后缀

`Beta 1.6` → `Beta1.6`。**从 `core.APP_VERSION` 生成，不手写**：

```bat
py -c "from campus_planner import core; print(core.APP_VERSION.replace(' ',''))"
```

### 6.2 清理环境（必做）

`campus_planner/_data/` 里可能含已安装的 OCR runtime（约 114 MB），不打理会让包胖到 178 MB。

打包前临时移走，打完移回。

### 6.3 PyInstaller（onedir）

**用 onedir，不用 onefile** —— 当前环境下 onefile 会因临时解包 / 子进程限制失败。

要排除的重依赖：`onnxruntime`、`rapidocr_onnxruntime`、`cv2`、`torch`、`torchvision`、`llvmlite`、`numba`、`scipy`、`matplotlib`、`IPython`。
OCR 组件是运行时另装的，不打进包。

构建后确认：`dist/<名字>/<名字>.exe` 存在、`_internal/` 存在、`_internal/assets/` 含 `app_256.png` / `github_avatar.png` / `github_logo.png`。

### 6.4 沙箱 APPDATA 自测

用独立 APPDATA 跑打包后的 exe `--selftest`，必须 `EXIT=0` 且生成三张 selftest 截图。
这是为了验证不是「源码能跑、打包不能跑」。

> 环境提示：DSH 沙箱是 Low 完整性标签，NSIS / Windows Installer 往 `%TEMP%` 写文件常报「Error writing temporary file」。
> 那是沙箱限制，不是包坏了 —— 用重建法绕过（旧目录 `mv` 走 → `mkdir` → `cp` 回 → 核对文件数 → 删旧目录），最终在真机复验。

### 6.5 交付三件套

```
release/
  TonyDash学习终端-<版本后缀>/
    TonyDash学习终端-<版本后缀>.exe
    _internal/
  TonyDash学习终端-<版本后缀>-Setup.exe
  TonyDash学习终端-<版本后缀>.zip
```

**先拷 onedir 目录，再 makensis** —— NSIS 从 `..\release\TonyDash学习终端-<版本后缀>` 取源文件，顺序反了会打出一个空包。

`release/` 里已有历史版本（Beta1.0–1.5），**保留旧的，只新增当前版本**。

zip 内含一层版本目录 + `_internal/`，与历史版本结构一致。

### 6.6 复核

```bat
py tools/check_release_consistency.py --artifacts
```

额外查：release 里的 onedir 目录、exe、`_internal/`、安装包、便携 zip 是否存在，安装包体积是否正常。

### 6.7 清理与归档

删 `build/`、临时截图、`tests/_release_appdata`；把 `_data.bak` 移回；`py backup.py final-<版本后缀>`。

git 提交**必须显式列路径** —— `git add -A` 会遍历 `backup/` / `dist/` / `release/` 成千上万份历史副本而卡死。

---

## 7. 收尾自检清单

全部满足才算完成：

- [ ] `py -m unittest discover -s tests -q` 全绿，条数与 README / success.md 写的数字一致
- [ ] `py main.py --selftest` 输出 `SELFTEST OK`
- [ ] `py tools/check_release_consistency.py` 退出码 0
- [ ] 启动画面 / 关于对话框 / 设置页：版本号与更新日期都对得上 `core.py`
- [ ] 应用内更新日志首项是当前版本；`update log/<版本后缀>.txt` 已生成
- [ ] `py installer/sync_version.py --check` 通过；`py installer/make_eula.py --check` 通过（协议产物与正文一致）
- [ ] `release/` 下有 onedir 目录 + Setup.exe + zip；沙箱 APPDATA 跑 exe `--selftest` 是 `EXIT=0`
- [ ] `py tools/check_release_consistency.py --artifacts` 退出码 0
- [ ] `py backup.py final-<版本后缀>` 已执行；改动已提交

---

## 8. 禁止事项

- **不自动提升版本号**；用户没说「下一个版本」就保持 `APP_VERSION` / `APP_RELEASE_DATE` 现值。
- 不编造更新日志，不把「计划做」写成「已完成」。
- 不为了通过测试删测试或改断言。
- 不在 `release/` 里删掉历史版本交付。
- 不只拷 exe —— `_internal/` 是运行必需。
- 不用 onefile。
- 不在没备份的情况下批量改代码。
- **不在一致性检查失败时继续打包。**

---

## 9. 常见坑速查

| 症状 | 原因 | 处理 |
|---|---|---|
| 界面是新版本、安装包还是旧版本 | 忘了 `py installer/sync_version.py` | 跑该脚本，再 `--check` 确认 |
| 用户协议里的日期还是旧的 | 协议产物没重新生成 | 跑 `py installer/make_eula.py`；正文本身在 `campus_planner/eula.py`，版本与日期自动跟随 |
| git 里整个文件显示全量改动 | 用 `Path.write_text` 写回，Windows 上 CRLF 被改成 LF | 用 `open(..., newline="")` 读写；或 `git diff --ignore-cr-at-eol` 确认真实改动 |
| `makensis` 报 "Bad text encoding" | nsi 丢了 UTF-8 BOM | 恢复 BOM 后再打包 |
| 包体积暴涨到 178 MB+ | 打包时 `campus_planner/_data/` 没移走 | 移走 `_data` 再打包，打完移回 |
| 装到一半报「Error writing temporary file」 | DSH 沙箱 Low 完整性标签 | 用重建法绕过；真机复验 |
| 改了测试数量但测试红了 | README / success.md 里的数字没跟着改 | 现场数一遍再改两处 |
| 安装包打出来是空的 | 先 makensis 后拷 onedir 目录 | 先拷目录，再 makensis |

---

## 10. 配套文件位置

| 文件 | 作用 |
|---|---|
| `.dsh/skills/td-new-version/SKILL.md` | 技能本体（模型读的那份） |
| `tools/check_release_consistency.py` | 一致性检查脚本（只读） |
| `campus_planner/changelog.py` | 应用内更新日志数据源（`Release` / `RELEASES` / `TAG_COLORS`） |
| `update log/` | 每版本一个 txt，由 `changelog.release_plain_text` 生成 |
| `installer/sync_version.py` | 版本号同步到 nsi 与用户协议（真源 = `core.APP_VERSION`） |
| `campus_planner/eula.py` | **用户协议正文真源**（版本与日期从 `core` 取）；`installer/make_eula.py` 只负责生成产物 |
| `installer/TonyDash.nsi` | NSIS 安装脚本（UTF-8 带 BOM） |
| `campus_planner/splash.py` / `about_dialogs.py` / `pages/settings.py` | 三处显示版本号与更新日期的界面 |
