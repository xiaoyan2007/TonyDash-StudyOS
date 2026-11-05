# 大学生学习辅助软件调研报告

> 调研时间：2026-11-06。知乎/小红书/贴吧/Reddit 本次抓取受限（登录墙/反爬），证据以 App Store 结构化评分数据（iTunes API 真实抓取）、官方产品页与开源仓库为主；所有数字均为可复核的实时抓取值。

## 一、大学生的核心需求

1. **课表是第一入口，"一键导入"决定生死**。WakeUp 官网主打适配 1800+ 高校教务系统（https://www.wakeup.fun/）；超级课程表 App Store 更新日志称"累计支持 3618 所大学自动导入课程表、2443 所高校一键导入考试时间"（https://apps.apple.com/cn/app/id573868981）；开源新秀嘎嘎课程表覆盖 1542 所高校并强调"账号与密码始终只留在你的设备上"（https://shuakami.github.io/timetable/）。
2. **考试倒计时/官方考试时间同步是第二刚需**：超级课程表把"官方考试计划提醒"作为核心卖点，课程表 ClassTable 的核心功能列表第 3 条即"考试倒数日"（https://apps.apple.com/cn/app/id508576429）。
3. **待办+番茄钟+习惯三合一**：番茄ToDo（iOS 94.2 万评分，4.91/5）以"待办列表+番茄工作法+学霸模式强制锁机"为核心（https://www.fqtodo.cn/）；小日常（55.2 万评分）做习惯打卡+待办+番茄钟（https://apps.apple.com/cn/app/id1263789061）。
4. **专注/防手机沉迷是高频痛点**：Forest 以"种树"游戏化专注（25.9 万评分，4.84/5，https://apps.apple.com/cn/app/id866450515）；番茄ToDo 直接以"拒绝低头族"自我定位。
5. **笔记/个人系统需求由 Notion 承接**：Notion 学生场景=planner+笔记+项目模板一站式，教育版凭校园邮箱免费（https://www.notion.com/product/notion-for-education）。
6. **低门槛极受欢迎**：ClassTable"无需注册，即开即用"获 4.80/5（1.18 万评分）；需要登录、内容分级 17+ 的超级课程表仅 2.92/5（https://apps.apple.com/cn/app/id508576429）。

## 二、现有软件的集中痛点

1. **老牌课表 App 口碑塌方（App Store 实测评分）**：超级课程表 iOS 2.92/5（15,031 评）、WakeUp课程表 iOS 仅 1.69/5（2,830 评）；对比极简新秀小律课程表 4.96/5、ClassTable 4.80/5（来源同上，iTunes API 抓取）。
2. **广告与收费成为新竞品的获客武器**：小律课程表在 App Store 描述里直接写"受够了其他课程表App的广告和收费"（https://apps.apple.com/cn/app/id6758077325）；星课程表标榜"无广好用"，但也坦承免费版"活动海报每天最多展示"——免费+品牌海报是行业折中（https://starschedule.xingqingchuang.com/）。
3. **订阅墙限制核心功能**：滴答清单免费版限 9 清单/99 任务/习惯 5 个/提醒 2 个，Premium ¥139/年，AI 助手锁在会员内（https://www.dida365.com/about/upgrade）；Forest Plus 订阅会员（见上）。
4. **臃肿**：超级课程表 iOS 包体 203MB 且含社区内容（分级 17+），番茄ToDo 201MB；WakeUp 以"占用空间不足同类 App 的三分之一、秒级启动"作卖点，反证同类臃肿（https://apps.apple.com/cn/app/id1553402284）。
5. **账号与隐私焦虑**：超级课程表需注册登录；嘎嘎课程表以"教务账号只留在本机、本地解析、预览后导入"为 privacy 卖点（https://shuakami.github.io/timetable/）。
6. **AI 鸡肋之忧**：超级课程表官方自嘲 AI 生成倒计时"有没有用你们说了算"；行业共识正在转向"AI 干脏活"：嘎嘎课程表的 AI 转换走"Prompt→JSON→本地解析→人工预览"路线，而非对话式 AI。

## 三、桌面端 vs 手机端：一体化是否空白

1. **课表 App 全部不下桌面**：WakeUp（iOS/Android/鸿蒙 NEXT）、超级课程表、小律均无 Windows 版；番茄ToDo PC 端只有"计时助手"，无课表/待办管理（https://www.fqtodo.cn/）。
2. **Windows 课表软件存在但定位"教室大屏"**：ClassIsland（开源，班级多媒体屏，组件/插件生态，HelloGitHub 推荐，https://www.classisland.tech/）、奶酪课程表 CheeseSchedule（Tauri，"为 Windows 大屏打造的侧边课表"，https://github.com/xwzkj/CheeseSchedule）——面向学生个人的桌面课表+考试+待办一体化没有成熟商业产品。
3. **UWP 时代遗产凋零**：微软商店内无活跃的大学课表应用。
4. **"写进系统日历"是跨端通行解法**：嘎嘎课程表把课表写入系统日历（"不驻后台"），zju-ical-py 把课表/考试转成 iCal 覆盖 9 个平台（https://github.com/Xecades/zju-ical-py）——桌面端可复用此思路接入 Windows 通知与锁屏。
5. **桌面场景真实存在**：大学生写作业、上网课、备考都在笔记本前；"下一节课+今日待办+考试倒计时"常驻桌面是手机锁屏小组件做不到的（通知易被淹没）。
6. **一体化已有验证苗头**：GitHub 上 Sked 自述"集日程、课程表、待办、Agent 为一体"（https://github.com/Mashiro0619/Sked），说明一体化方向有开发者下注，但尚无 Windows 端赢家。

## 四、独立开发者案例与 AI 接受度

1. **免费无广告+开源社区**：嘎嘎课程表（GPL-3.0）、ShiGuangSchedule（"开源、无广告、极简"，https://github.com/XingHeYuZhuan/shiguangschedule）、ClassIsland 靠 GitHub 口碑与插件生态成长。
2. **免费+订阅会员**：Forest Plus、小日常 VIP、滴答清单 ¥139/年——可行但需大用户基数，学生付费意愿有限。
3. **学生期免费、锁定长期用户**：Notion 教育版免费（校园邮箱年检），赌的是毕业转团队付费（https://www.notion.com/product/notion-for-education）。
4. **冷启动之难是独立开发者共性**：小律课程表（4.96 分、2923 评）开发者更新日志自嘲"想要宣传出去真的好难好难 -_-"（https://apps.apple.com/cn/app/id6758077325）。
5. **OCR 类 AI 接受度高、已成标配**：嘎嘎"随手拍板书→自动生成带截止时间的作业待办"；超级课程表 OCR 导入课表；多格式导入（教务/Excel/CSV/ICS）已是行业标准。
6. **对话式 AI 谨慎**：滴答把 AI 助手当付费点而非体验核心；超级课程表 AI 功能被官方自己打问号——学生接受"AI 帮我转换/整理"，对"AI 陪聊"无感。

## 综合判断

1. **空白点确认**：Windows 桌面"课表+考试倒计时+待办"一体化无成熟竞品——课表 App 不上桌面、桌面工具（滴答/ClassIsland）不懂课表或定位教室大屏。
2. **第一优先级**：把已有的多格式导入（OCR/Excel/CSV/PDF/粘贴文本）打磨到"10 秒出课表"，这是 WakeUp"10 秒拥有专属课表"验证过的第一卖点；导入成功率=口碑。
3. **产品宪法**：无账号、纯本地、无广告、秒启动、小体积——直接回应超级课程表（2.9 分）与 WakeUp（1.7 分）的塌方原因，也是嘎嘎课程表隐私卖点的桌面版。
4. **做桌面专属体验**：常驻桌面的"下一节课+今日待办+考试倒计时"毛玻璃卡片与全屏时间页，而非把手机课表 UI 照搬到电脑。
5. **接入系统生态**：支持导出 iCal/同步 Windows 日历与通知（学 zju-ical-py、嘎嘎），让课表出现在锁屏与系统提醒里。
6. **商业模式**：核心功能永久免费，可选"一次性买断 Pro/爱发电捐赠"，拒绝订阅制与广告；学生期免费换口碑（Notion 路径）也成立。
7. **AI 只干脏活**：OCR、粘贴文本智能解析、PDF 考试安排一键转倒计时+待办；不做 AI 陪聊/生成类鸡肋功能。
8. **避免清单**：广告、强制账号、校园社交/资讯模块、订阅墙锁核心功能、功能臃肿拖慢启动；同时接受"宣传很难"的现实，优先经营 GitHub/少数派/校园社群等低成本渠道。

## 参考来源

- App Store（iTunes Search API 实时抓取）：超级课程表 id573868981；WakeUp课程表 id1553402284；小律课程表 id6758077325；课程表 ClassTable id508576429；番茄ToDo id1242689729；Forest id866450515；滴答清单 id626144601；小日常 id1263789061
- https://www.wakeup.fun/ ；https://www.fqtodo.cn/ ；https://www.dida365.com/about/upgrade ；https://www.notion.com/product/notion-for-education
- https://www.classisland.tech/ ；https://shuakami.github.io/timetable/ ；https://starschedule.xingqingchuang.com/
- https://github.com/XingHeYuZhuan/shiguangschedule ；https://github.com/xwzkj/CheeseSchedule ；https://github.com/Xecades/zju-ical-py ；https://github.com/Mashiro0619/Sked
