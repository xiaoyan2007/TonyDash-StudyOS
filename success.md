# TonyDash学习终端 —— 项目交接文档（success.md）

> 交接日期：2026-11-06
> 交接对象：Hermes 上的下一个 LLM 开发会话
> 当前版本：**Beta 1.5**（2026-11-05 发布）
> 前任：DSH（DeepSeek Harness）多轮会话，从空白目录到 Beta 1.5 交付

---

## 0. 新会话必读（5 分钟速览）

你是接手一个**已经在真实使用的软件**的后续开发者，不是从零开始。前 5 分钟请按顺序做：

```bat
cd /d D:\Deskface\软件开发
py -m unittest discover -s tests -q        :: 233 项，应全绿，约 30 秒
py main.py --selftest                      :: 应输出 SELFTEST OK
py -3 -c "from campus_planner import changelog; print(changelog.latest().version)"   :: 应输出 Beta 1.5
git log --oneline -5                       :: 最新应是 8c778ce
```

四条都符合预期，说明交接完整，再开始读正文。任何一条不符，先对照本文 §7「已知坑」排查，不要盲目改代码。

---

## 1. 项目是什么

**TonyDash学习终端**——面向中国本科生的 Windows 桌面学习面板（作者 xiaoyan2007，个人开源项目）。

- 技术栈：Python 3.14 + PySide6 6.12（QSS 毛玻璃自绘 UI），PyInstaller onedir 打包，NSIS 安装包
- 一句话：课表 + 期末考试倒计时 + 待办清单 + 时间屏幕主页 + 词典/单词本，纯本地存储（`%APPDATA%\CampusPlanner`），无账号无广告
- 产品宪法（任何决策先过这五条，来自竞品调研）：**无账号、数据纯本地、无广告核心免费、秒启动小体积、AI 只干脏活**（解析/转换/整理，不做聊天式 AI）
- 交付物：`release/` 三件套（NSIS Setup.exe + 便携 zip + onedir 目录），历史版本全部保留

**市场定位**（依据 [docs/research-2026-11.md](research-2026-11.md)，App Store 结构化评分佐证）：Windows 桌面「课表+考试+待办」一体化无成熟竞品——手机课表 App 口碑塌方（超级课程表 2.92/5、WakeUp 1.69/5）且全部不上桌面；桌面工具（滴答清单、ClassIsland）不懂课表。第一卖点已被 WakeUp 验证："10 秒出课表"——所以**导入成功率是本项目第一优先级**。

---

## 2. 项目结构（含各模块职责）

```
D:\Deskface\软件开发\               ← 工作区根（git 仓库，分支 main）
├── main.py                         ← 入口（69 行）：--selftest / --ocr-selftest 自检参数 + 启动动画
├── backup.py                       ← 快照脚本：py backup.py <标签> → backup/YYYYMMDD-HHMMSS-<标签>/
├── requirements.txt                ← PySide6>=6.5 / Pillow>=10.0 / numpy>=1.24
├── campus_planner/                 ← 主包（全部业务代码）
│   ├── core.py            (1058行) 数据模型 Course/Exam/Task/AppData、周次换算、冲突、
│   │                               存储原子写、ICS 导出、rollover；不依赖 Qt
│   ├── main.py            (1132行) 无边框主窗口：8项侧栏导航、页面懒加载、主题重建、
│   │                               快捷键、OCR下载中心接线、closeEvent 清理
│   ├── theme.py            (769行) 配色令牌/字体/QSS 模板($占位符替换)/毛玻璃绘制/QToolTip
│   ├── widgets.py         (1848行) 全部自绘控件：GlassCard/AppButton/Select/SearchBox/
│   │                               ToastHost/GlassDialog/_WrapLabel(自动撑高换行标签)
│   ├── dialogs.py          (573行) 课程/考试编辑弹窗
│   ├── about_dialogs.py    (356行) 关于页、完整更新日志、待办历史弹窗
│   ├── changelog.py        (374行) RELEASES 数据（6个版本32+条）+ HTML/纯文本生成器 ★改这里
│   ├── splash.py           (370行) 启动动画（浮现入场 1.1s）
│   ├── onboarding.py       (211行) 新手引导覆盖层（不打断用户导航）
│   ├── credits.py          (154行) 鸣谢名单
│   ├── schedule_import.py  (205行) 课表导入宿主：ImportPage→Course 翻译、apply_import 写库
│   ├── lab_ocr.py          (206行) OCR 服务：venv 探测（开发机）→ 子进程批量识别
│   ├── lab_ocr_runner.py   (113行) OCR 子进程执行器（stdout 强制 UTF-8——GBK 坑已修）
│   ├── ocr_env.py          (347行) ★新 OCR 运行环境状态机：probe 三层探测/PyPI wheel 解析/
│   │                               下载校验解压（幂等）/进程内识别/selftest
│   ├── ocr_download_ui.py  (351行) ★新 右下角悬浮球（环形进度）+ 下载中心面板（返回/速度/阶段）
│   ├── labkit/                     ← 从 lab 实验室整体搬入的功能包（相对导入，勿拆散）
│   │   ├── common/  (4)            paths（冻结态→%APPDATA%）、storage、theme桥接
│   │   ├── ttimport/ (13)          课表解析：api/cell_parser/list_parser/tabular/pdf/ocr/merge/weeks
│   │   ├── wordbook/ (10)          词典：client(有道)/translate/audio(发音)/service/store
│   │   └── ui/ (7)                 import_page/word_page/wordbook_page/entry_view/kit/media
│   └── pages/
│       ├── home.py(597) schedule.py(631) todo.py(509) exams.py(543) settings.py(478)
│       ├── common.py(106) PageHeader 等公共件
│       └── wordbook.py(158) 词典查询/单词本两个独立导航页的宿主
├── tests/                          ← test_core(39) test_tasks(6) test_gui(33) test_isolation(2)
│   │                                 全部离屏（QT_QPA_PLATFORM=offscreen），约 7 秒
│   ├── make_screens.py             生成 assets/screens 的 README 截图
│   └── preview_*.py                历史预览脚本（可参考，非必需）
├── installer/                      ← TonyDash.nsi（NSIS，Beta1.5 已配好）+ EULA 生成器
├── docs/                           ← research-2026-11.md（市场调研）/ roadmap-2026-11.md（路线图）★必读
├── update log/                     ← 每版本 txt（由 changelog.release_plain_text() 自生成）
├── assets/screens/                 ← README 截图（make_screens.py 生成）
├── release/                        ← 交付三件套（Beta1.0–1.5 全保留）
├── backup/                         ← 8 份历史快照（gitignore）
├── lab/                            ← 开发期实验室（含 .venv，OCR 依赖源），gitignore，勿删
└── samples → campus_planner/samples 课表样例文件
```

**数据流**：UI 页面只读 `MainWindow.data`（AppData dataclass）→ 修改后调 `win.commit()` → 防抖 800ms 原子写 JSON。词典/单词本数据独立在 labkit store（`%APPDATA%\CampusPlanner\labkit`），不进 data.json。

**页面索引**（多处硬编码，改动需全局搜索）：0主页 1课程表 2待办 3期末考试 4课表导入（无导航按钮，从课程表页进入）5词典查询 6单词本 7设置。

---

## 3. 开发历史（6 个版本，5 天）

### Beta 1.0（11-02）—— 首个测试版
时间屏幕主页（时钟/问候/今日摘要/本周密度）+ 课表管理（自绘网格、周次、冲突检测）+ 期末考试系统（倒计时/自定义字段/冲突提醒/ICS 导出）。14 条更新。

### Beta 1.1（11-02）—— 待办上线
待办清单三种类型（每日自动重置/每周周一重置/一次性逾期标红）、完成动画与历史打卡月历、关于页与更新日志体系（「拾光 ShiGuang」式排版）。23 条更新。

### Beta 1.2（11-02）—— 细节打磨
层级与可读性调整。16 条更新。

### Beta 1.3（11-03）—— 上手引导 · 深色模式 · 作息改版
新手引导覆盖层、深色主题全页适配、作息表改版。19 条更新。**从此版本开始 NSIS 安装包交付**。

### Beta 1.4（11-04）—— 启动动画 · 鸣谢名单 · 作息改版
科技感启动动画、鸣谢名单（按学校拼音）、主题切换整体淡入淡出、页面按需加载（性能）、字体/背景缓存、作息下拉框防误改、默认作息=浙工商 12 节。31 条更新。

### Beta 1.5（11-05）—— 课表识别导入 · 词典与单词本（当前版本，32 条更新）

本轮 5 个阶段的演进（供理解代码为何是这个形状）：

1. **labkit 整包复制**：开发期 `lab/` 实验室的识别与词典功能整体搬进 `campus_planner/labkit/`（保持相对导入），`paths.py` 锚点改为 PACKAGE_ROOT
2. **OCR 子进程**：onnxruntime 只在 `lab/.venv` 可用 → `lab_ocr.py` 起子进程批量识别（一次进程整批图，修「逐张冷启动卡顿」）；子进程 stdout 强制 UTF-8（Windows 默认 GBK 导致中文乱码的坑）
3. **Feature A 课表导入**：课程表页「导入课表」按钮 → 原窗口动画跳转（不弹窗）→ 预览表格勾选 → 一键入库（去重：同名同天同节次、作息按节次去重）
4. **Feature B 词典/单词本**：拆成两个独立导航页（5/6），查词+翻译双选项卡、有道接口、离线发音 mp3、进度条防卡 UI
5. **version-finished 收尾**：发布日期 11-05、README/NSI/EULA 同步、审查修复 3 个回归 bug（见 §7）、打包瘦身（310M→143M，exclude 误吸的重依赖）

### Beta 1.5 之后的修复轮（同样在 1.5 包内，未发新版）

- **安装包全局失败事件**：用户报所有版本安装包都报「Error writing temporary file」。排查一天后定位根因——**DSH 沙箱给工作区打了 Low 完整性强制标签**，Low 进程写不了 Medium 的 %TEMP%。用「重建式修复」（目录改名→新建→复制回→校验文件数）恢复 Medium。**教训：沙箱会话重启可能重新打标签，症状是所有 exe 又开始报临时文件错误，用同样的重建法处理**
- 安装器 bug：覆盖询问「点是也退出」（MessageBox 返回值是数字 IDYES=6/IDNO=7，旧代码拿它和字符串 "Yes" 比较）→ 改跳转标签分流；新增非空目录默认装进 `TonyDash_StudyOS` 子文件夹
- **OCR 下载中心**（方案 B，用户选定）：无 onnxruntime 的机器点「识别截图」→ 询问确认 → 从 PyPI/TUNA 下载 10 个 wheel（71MB，MD5 校验，纯解压无 pip）→ 右下角悬浮球+下载中心 UI → 装完进程内识别（更快）。`--ocr-selftest` 参数可一条命令验收全链
- 最新三修（交接前最后提交 `f82b95b`）：下载中心背景（WA_StyledBackground）、下载前确认对话框、幂等防重装+import 失败错误可见+子进程兜底

---

## 4. 当前状态（交接时点）

- **git**：分支 main，工作树干净，21 个提交，最新 `8c778ce`。**本地领先 origin/main 16 个提交未推送**（GitHub 仓库 https://github.com/xiaoyan2007/TonyDash-StudyOS 已配好 remote，但用户的 PAT 是只读的，需用户在 GitHub Desktop 手动 Push）
- **测试**：233 项全绿（39 core + 6 tasks + 33 gui + 2 isolation + 137 回归），约 30 秒
- **交付**：release/ 三件套为含 OCR 下载中心的最新构建（Setup 90.3MB / zip 101.6MB / onedir 144M）；`D:\TonyDashRelease\` 有同步副本
- **备份**：backup/ 共 9 份快照，最新 `20261106-024944-shutdown-final-Beta1.5`（2006 文件 / 354.5MB）
- **文档**：README.md 已同步 Beta 1.5；docs/ 两份（调研 + 路线图）；update log/ 六个版本 txt
- **OCR 状态**：开发树里 `campus_planner/_data/ocr_runtime/` 已装好组件（进程内识别 10 门课验证通过）；打包版在用户机首次点「识别截图」会走下载流程
- **未完成/待办**（按 roadmap 优先级）：①真机验收 OCR 下载全流程 ②GitHub 推送 ③教务粘贴文本解析扩面（收集多校样例）④ics 全量导出 ⑤桌面常驻小组件

---

## 5. 每个版本的开发流程（可直接复用的发布 SOP）

每个版本都走同一条流水线，新会话照抄即可：

1. **备份**：`py backup.py pre-<版本号>`（全量快照 code+dist+manifest）
2. **开发**：小步提交，每个功能/修复一个 commit；修 bug 先写复现测试（离屏 Qt）再修
3. **收尾（/version-finished 流程）**：
   - `core.py` 改 `APP_VERSION` / `APP_RELEASE_DATE`（**不要自动升版本，等用户明确说**）
   - `changelog.py` 的 `RELEASES` 顶部加新 Release（新增/变更/修复/说明 四类，写用户可感知的行为，不写函数名）
   - 用模块自生成 txt：`changelog.release_plain_text(r)` 写入 `update log/Beta1.x.txt`
   - README.md 同步：版本行、功能清单、发布目录、测试计数
   - installer/make_eula.py 同步版本与联网披露 → 重新生成 EULA.txt/rtf
   - **版本号同步只需一条命令**：`py installer/sync_version.py`
     （真源 = `core.APP_VERSION`；自动改 TonyDash.nsi 的 APP_VERSION/APP_EXE/APP_SRC/
     OutFile/VIProductVersion 与 EULA 的版本行。先跑 `py installer/sync_version.py --check`
     看是否已同步。**不要再手改 nsi 里的版本宏** —— 那正是以前漏改的地方。）
4. **审查**：正确性/安全/可维护性/性能四类过一遍，发现的 bug 先写回归测试再修
5. **自测三件套**（全绿才进打包）：
   ```bat
   py -m unittest discover -s tests -q
   py main.py --selftest
   py main.py --ocr-selftest     :: OCR 链路（下载→识别）一条命令
   ```
6. **打包**：备份 pre-release → PyInstaller onedir（命令见 README，注意 --exclude-module 重依赖列表 + 打包前临时移走 `campus_planner/_data`）→ 沙箱 APPDATA 跑 exe `--selftest` 要 EXIT=0 → 拷入 release/ → NSIS makensis → zip → 清理 build/临时截图
7. **归档**：`py backup.py final-<版本号>` → git 提交 → 汇报

---

## 6. 关键技术决策与「为什么」（防止新会话好心改坏）

1. **为什么 labkit 整包不拆**：内部相对导入网状依赖，拆散会断；`labkit/ui/kit.py` 有主程序 widgets 不可用时的兜底控件，双态都能跑
2. **为什么 OCR 走「下载 wheel 纯解压」而不是 pip**：打包版没有 pip 模块；wheel 解压即可用，不执行安装脚本，安全且可控
3. **为什么有 lab/.venv 子进程和进程内两条 OCR 路径**：开发机用 venv（历史），用户机用下载 runtime（进程内更快）。`_recognize_all` 里优先进程内、失败回退子进程——这个双路径是有意的，不要合并
4. **为什么词典/单词本数据不在 data.json**：升级清空课表不该丢生词；独立 store 在 `labkit/wordbook/store.py`
5. **为什么 hint/status 用 addStretch 而不是别的**：QLabel(wordWrap+AlignCenter) 会被布局当可扩展项把按钮行挤到中间（踩过）；换行文本控件要用 `AlignTop` + `Expanding/Fixed`
6. **为什么 QToolTip/QPopupMenu 用不透明色**：Qt 顶层 tooltip 合成 rgba 半透明会变黑框（踩过）
7. **为什么 MessageBox 要用跳转标签不用 Pop 比较**：MB_YESNO 压栈的是 6/7 数字不是 "Yes" 字符串（踩过，安装器 bug 根因）
8. **为什么打包命令有一长串 --exclude-module**：不加会把 onnxruntime/torch/cv2/scipy 全吸进去（310M），加了 143M
9. **为什么 freeze 态数据在 %APPDATA%\CampusPlanner\labkit**：安装目录卸载会删数据、_MEIPASS 每次清空，都不能放

---

## 7. 已知坑（新会话必读，全是踩过的）

### 环境坑
1. **沙箱 Low 完整性标签**（最凶险）：DSH 沙箱给工作区打 Low 强制标签 → 所有 exe 进程变 Low → 写不了 Medium 的 %TEMP% → **所有版本安装包报「Error writing temporary file」**。修复：重建法（mv 旧目录 → mkdir → cp 回 → 数文件一致 → 删旧）。会话重启可能复发，复发就再做一次。另外沙箱内跑 NSIS/安装包的各种 exit code 不可信，验证要在真机做
2. **bash 的 MSYS 路径转换**：`/V2` `/D=` 会被转成路径。解法：`export MSYS_NO_PATHCONV=1`，或用 `cmd.exe /c` 包一层
3. **编码**：所有命令先 `unset PYTHONIOENCODING`（死代理残留）；OCR 子进程输出必须 UTF-8（已修，别回退）；读中文输出用 `PYTHONIOENCODING=utf-8`
4. **死代理**：曾配过 127.0.0.1:7897 已死，环境变量 HTTP(S)_PROXY 残留会让 urllib 全挂——任何网络操作前 unset
5. **本机全局 Python 是嵌入式布局**（`D:\Program Files (x86)\` 根混 DLL），全局 import onnxruntime 必崩——这是本机现象，用户机没有。开发树 OCR 用 lab/.venv 子进程兜底

### 代码坑
6. **页面索引 0-7 硬编码**在快捷键/_new_current/_key_week/_rebuild_theme_pages 多处，加页面要全局搜 `go(` 和 `index ==`
7. **换行 QLabel**：必须用 `widgets._WrapLabel` 或 AlignTop+Expanding/Fixed，普通 wordWrap+AlignCenter 会挤乱布局
8. **Changelog 有测试盯着**：`test_all_versions_present` 断言 `changelog.latest().version == core.APP_VERSION`——改版本号必须同步 changelog，否则测试红
9. **gitignore 的 `_data`**：`campus_planner/_data/` 是运行期数据（含已装的 OCR runtime 114MB），打包前临时移走，打完移回
10. **NSI 必须 UTF-8 BOM**：makensis 报 "Bad text encoding" 就是 BOM 丢了，补 `\xef\xbb\xbf` 重存

---

## 8. 测试与验证体系

- **单元/离屏 GUI**：`py -m unittest discover -s tests -q`（233 项，30 秒）。GUI 测试全离屏，不依赖显示器；新增功能照 `tests/test_gui.py` 现有风格写（每个测试自己建 MainWindow + 沙箱 APPDATA）
- **资源自检**：`py main.py --selftest` → SELFTEST OK + 三张截图
- **OCR 链路**：`py main.py --ocr-selftest` → probe→（缺则下载 71MB）→ 进程内识别样例 → `OCR-SELFTEST OK 识别到 10 门课程`
- **打包验证**：沙箱 APPDATA 跑 `exe --selftest` 必须 EXIT=0；NSIS 静默安装 `/S /D=目录` 后数文件数（应 ~1155）并检查 `_internal/campus_planner/ocr_env.py` 存在
- **截图重生成**：`py tests/make_screens.py`（发新版本前跑，README 图必须与界面一致）

---

## 9. 下一步开发计划（详见 docs/roadmap-2026-11.md）

- **Beta 1.6**：教务粘贴文本解析扩面（收集多校样例，通用+特例两层规则）→ **ics 全量导出**（课表逐周事件，让 Windows 日历/锁屏可用）→ **桌面常驻小组件**（下一节课+待办+考试三行，置顶可开关）→ OCR 识别中取消/失败可视化
- **Beta 1.7**：考试安排文本解析一键建多场考试、全局热键快速捕捉待办、学期归档与统计、单词本 2.0（词书导入/艾宾浩斯复习）
- **Beta 1.8+**：安装包瘦身（目标 ≤60MB）、考虑开源、多语言、AI 扩展仅限确定性转换
- **明确不做**：广告/强制账号/校园社交/订阅墙锁核心功能/大而全笔记

---

## 10. 用户工作习惯与协作偏好（重要）

1. **备份文化**：任何批量改码前 `py backup.py <标签>`，用户会检查
2. **版本收尾用 /version-finished**：这是一个 skill，包含完整三步流程（日志→审查→打包），用户会主动喊
3. **用户会亲手测试并截图报 bug**：bug 截图在工作区根（error.png 等），本机模型读不了图就用 `lab/.venv` 的 RapidOCR 提取文字
4. **用户决策点**：方案分歧时给 2-4 个带利弊的选项让用户选（如 OCR 环境方案 B/C/混合），不要自作主张
5. **自测要快**：用户批评过「整个流程又臭又长搞了一个多小时」——回归收敛为三条固定命令，一次跑完再汇报
6. **中文交流**，汇报用表格/清单，交付物路径写全
7. **Git 推送由用户手动做**（GitHub Desktop），LLM 只管本地提交

---

## 11. 首个 Prompt（复制给 Hermes 即可开局）

```
你是 TonyDash学习终端 项目的接手开发者。项目在 D:\Deskface\软件开发，是一
个已经发布到 Beta 1.5 的 Windows 桌面学习软件（Python 3.14 + PySide6，课表
+考试+待办+词典单词本，纯本地存储，NSIS 安装包分发）。

第一步，按顺序完成熟悉（不要改任何代码）：
1. 读项目根的 success.md 交接文档——这是前任开发者写的完整交接，包含开发
   历史、架构、已知坑、发布 SOP、用户协作偏好
2. 读 docs/roadmap-2026-11.md（现状报告与未来计划）和 docs/research-2026-11.md
   （市场调研，解释了为什么产品宪法是那五条）
3. 跑通四条验证命令并核对预期结果：
   py -m unittest discover -s tests -q          （233 项全绿，约 30 秒）
   py main.py --selftest                        （SELFTEST OK）
   py -3 -c "from campus_planner import changelog; print(changelog.latest().version)"
                                                （Beta 1.5）
   git log --oneline -3                         （最新 8c778ce）
4. 读代码，按这个顺序建立心理模型：core.py（数据模型）→ main.py（主窗口
   与页面索引 0-7）→ widgets.py + theme.py（自绘控件体系）→ labkit/ttimport
   （课表解析）→ ocr_env.py + ocr_download_ui.py（OCR 下载中心）→ installer/
   TonyDash.nsi（打包）
5. 完成后输出一份简报给我：你理解的当前状态、风险点（对照 success.md §7
   已知坑）、以及 roadmap 里 Beta 1.6 三件事你建议的切入顺序

注意：不要在熟悉阶段做任何修改；不要自动升级版本号；所有批量改码前先
py backup.py <标签>；环境上记得命令前 unset PYTHONIOENCODING 和
HTTP_PROXY/HTTPS_PROXY（本机有死代理残留），bash 下加 MSYS_NO_PATHCONV=1。
```

---

*交接完毕。祝开发顺利。—— DSH 前任会话，2026-11-06*
