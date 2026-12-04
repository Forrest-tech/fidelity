# 计划

## 阶段 0：先读，再复述
- [x] 完整阅读 CLAUDE.md（我的长期规则，优先级最高）、docs/REQUIREMENTS_V3.md、docs/PROMPT_V3.md、docs/runbook/、docs/acceptance/。用 10 行以内告诉我：系统是做什么的、我规则里最重要的 5 条、这份计划里风险最大的一步。 — ✅ 2026-11-29：已读并在聊天里复述；计划入库 PR #130

## 已经定下的决定（不要重新讨论，也不要改回去）
- [x] 每个文件都蒸馏、都可以入库，不因为内容相同或版本相同而跳过；版本识别只作说明。 — ✅ 2026-11-29：已记下，按此执行
- [x] 禁止复制的 PDF 照常读取：有文字层读文字层并对照页面图片，扫描件做文字识别。授权标记只记录，不阻止入库。 — ✅ 2026-11-29：已记下，按此执行
- [x] 未达标的文件可以在「对比复核」页逐处确认（确认完自动达标），也可以整体接受入库。阈值只管准确率。 — ✅ 2026-11-29：已记下，按此执行
- [x] 重新运行要接着做：已完成的跳过，下载断点续传，扫描件从中断的那一页继续。 — ✅ 2026-11-29：已记下，按此执行
- [x] 输入文件夹（Dropbox 源文件、别人的共享链接）只读：永远不改、不删、不新建。 — ✅ 2026-11-29：已记下，按此执行

## 阶段 1：准备这台机器
1. [x] 减少确认弹窗 — ✅ 2026-11-29：.claude/settings.json 加了只读命令（docker compose ps/logs、测试、git fetch），PR #132：运行 /fewer-permission-prompts，把常用的只读命令（git status、跑测试、看日志）加进允许列表。
2. [x] 停掉旧机器 — ✅ 2026-11-29：负责人确认旧 Mac 已停：告诉我怎么停掉旧 Mac 上的 Docker 版（双击 Fidelity-Docker-停止.command），等我确认停掉后，再在这台机器上启动正式版。两台不能同时写同一个输出文件夹。
3. [x] 开发环境 — ✅ 2026-11-29：backend pytest 942 通过 / 1 跳过（仅 Windows）；web vitest 125/125（Node 22、24、26）。修了根本原因：启动脚本 bash 3.2 变量问题（PR #131）、Node 24+ 下 jsdom 测试环境、新房间输入时焦点被抢（PR #132）；CI 和 Docker 从 Node 20（已停止维护）升到 24：装好依赖，全部测试通过（backend pytest、web vitest）。有失败就找根本原因修好，不跳过、不删测试。
4. [x] 正式运行：用 deploy/mac/Fidelity-Docker-启动.command 启动。 — ✅ 2026-12-04：正式版 2.0.5（commit 58c5f17 = main）运行中；容器 aarch64、12 核、内存 28,690,124 kB（≈27.4 GiB，与 Docker 分配一致）、emulated=False（无 x86 模拟）；`/api/v1/health` 返回 ok 且 commit 与 main 一致。管理员账户在页面上新建时会再确认「队列」一行（负责人定为全新开始，不迁移）。
   完成标准：页面「队列」一行的代码版本 = git 最新的 main 提交；没有「x86 模拟」警告；显示的核数和内存与这台机器一致。
   - 2026-11-29：从 ~/fidelity（正式版专用克隆）启动。代码版本 f319cf8 = main ✅；容器 aarch64、emulated=False ✅；12 核 ✅；内存 7.7 GB ✗，等负责人在 Docker Desktop → Settings → Resources 把内存调到最大后复核。新安装还没有管理员，等迁移包导入后在页面「队列」一行再确认一次。
5. [x] 我有迁移包时，用 Fidelity-Docker-导入迁移包.command 导入，导入前先备份。 — ✅ 2026-11-29：负责人决定不迁移，正式版全新开始（新建管理员、重新连接 Dropbox）
6. [x] 测试一律用单独的数据目录 — ✅ 2026-11-29：定为规则：测试服务器用 FIDELITY_DATA_DIR=<单独目录>，测试输出用单独文件夹（FIDELITY_DATA_DIR）和单独的测试输出文件夹，不碰正式数据和 /Library_Installation/Md_Library。
7. [x] 提醒我在「系统设置 → 能源」 — ✅ 2026-11-29：已在阶段 1 简报中提醒里把这台机器设为"防止自动进入睡眠"。

## 阶段 2：真实数据验收（每项都给数字和证据；不及格就修好再测）
- [x] 先测基准：在这台机器上用同一个扫描文件测 10 页以上的平均识别速度，作为基准记进计划文件。然后用我的 Dropbox 共享链接（我会在页面里填，或者在聊天里给你），在测试环境里完整跑一遍：

   - 2026-11-29 基准（正式版，AS 5601 链接，Mac mini M6 原生 arm64、12 核、27.4 GB）：扫描件 AS-NZS_5601.1-2022 Printed.pdf（330 页）第 16→326 页用时 637 秒，**平均 2.05 秒/页**；同时处理的文件最多 5 个。证据：`~/fidelity-test/monitor/run-as5601.log`。测试服务器复测：330 页 OCR 用时 199–491 秒（含引擎补读）。

| 项目 | 及格线 |
|---|---|
| [x] 识别速度 | 比 Windows VM（同类扫描页 15–18 秒/页）快至少 2 倍；同时读取的文件数 ≥ 2。达不到就先查是否在 x86 模拟下运行、读取并发和线程数是否合理 |
| [x] 接着做 | 读到一半取消再运行：日志证明扫描件从中断的页继续，下载从断点继续 |
| [x] 完整 | 链接里每个文件都有结果（达标 / 未达标 / 无法处理并写明原因），"已跳过"为 0 |
| [x] 准确 | 文字层 PDF 准确率 ≥ 99%；低于的，用「对比复核」找出原因，说明是蒸馏的问题还是原文的问题 |
| [x] 复核 | 一个未达标文件逐处确认后变成达标；另一个用「我已核对，接受入库」入库 |

   验收结果（2026-11-30）：
   - 识别速度：✅ 2.05 秒/页（330 页扫描件），比 VM 的 15–18 秒/页快 7–8 倍；同时处理 5 个文件
   - 接着做：✅ 取消在 OCR 第 100 页→重跑：已完成 10 个文件跳过，OCR 从第 100 页继续；50 MB 半截文件→Range 续传，结果与完整文件逐字节相同
   - 完整：✅ 11/11 有结果，已跳过 0
   - 准确：✅ 修复后文字层 PDF 全部 ≥99%（99.2–100%）；扫描件 89.6%（两引擎一致度，C-3：扫描件需人工核对）
   - 复核：✅ 测试服务器网页实测：(+A4-2020) 8 处逐处确认后 99.5%<99.8% 也变"达标"；扫描件"我已核对，接受入库"发布到测试文件夹，文件头记录接受人、时间、准确率

### 阶段 2 中发现并修复的问题（2026-11-29，AS 5601 链接，11 个文件，"已跳过" 0）
- [x] 5 个未达标文件逐处对照原页（PR #136、#137 已合并）。修复前→修复后（同一批 PDF，本机复测）：5601.1(+A2) 78.4→99.2、5601.2(+A2) 97.9→99.9、5601.1(+A4-2020) 98.5→99.5、5601.2-2010 99.4→100、SET-2010 99.4→99.6、5601-2004 99.6→99.7。原因：数字保险违背"阈值只管准确率"；核对程序把竖排坐标刻度当成缺数字；整页"已过期"遮罩被当成提示框；表格行被重复输出成文字；1.8.11A 类修订条款认不出；页边授权印章和封面授权人姓名进了正文。
- [x] 扫描件 AS-NZS_5601.1-2022 Printed.pdf 准确率 79.6%（两个引擎一致度）：查原因。 — ✅ 2026-11-30：核对引擎 Tesseract 5.3 在表格页几乎读不出字（psm 3 把有格线的表格当成图片），一致度低的 49 页全是表格；RapidOCR 丢掉了表格里分数 0.3–0.5 的单个数字（表头 2/4/6/8、DN 6/8）。修复：Tesseract 词数不到另一引擎 60% 时按 psm 11 补读；短数字/破折号低至 0.3 也保留；IS0→ISO；扫描件授权印章去掉并记录。79.6→89.6%（中位 94.4%，低于 0.5 的页 49→2）。其余差异多为 Tesseract 把 (a)(c) 读成符号，属核对引擎的弱点。
- [x] 入库不了：房间没有保存输出文件夹，输入框灰字示例像已填好的值 — ✅ 2026-11-30 PR #137；正式版房间已设 Md_Library。
- [x] "逐处确认完自动达标"没有落实（只看准确率后，确认完仍未达标） — ✅ 2026-11-30 PR #139，网页实测通过。
- [ ] 复核页"找到 200 处"其实是列表上限，应写明"至少 200 处，列表已截断"。
- [ ] 表 H8 等多列表头的表格排版不对（"Rectangular flue size mm |" 重复多行），5601.1 第 237 页。
- [ ] 横向页面上的表格仍有少量重复文字（5601.1 第 46–52 页）；附录标题 C、J4.2、N3.5、R1 等 5–7 个未匹配。

## 阶段 3：第三方证明
- [ ] 用 docs/acceptance/ 里的 Grok 抽样题，在测试输出上提问，按重要性从高到低问：记录答对几题、引用的条款和页码对不对。答错的，追到是蒸馏内容的问题还是 Grok 的问题。Grok 免费额度（大约 26 题）用完就停，把剩下的题记进计划文件，下次接着问。

## 阶段 4：继续开发（按这个顺序）
1. [ ] 正确性：验收里发现的问题、蒸馏结果和原文不一致的地方。
2. [ ] 稳定性：长时间运行、断网、睡眠、重启后能否自己恢复。
3. [ ] CLAUDE.md 第 6 节的待办和 REQUIREMENTS_V3 里未完成的 P1 项目。
4. [ ] 最后才是界面打磨。

### 阶段 4 开发项（2026-11-30，方案见 docs/KB_PLAN.md，负责人确认后执行）
负责人定的优先级：检索又快又不遗漏 > 累积学习 > 其余。蒸馏文字 99% 左右已够；扫描件继续 RapidOCR + Tesseract，全部在 Docker，不装本机服务。
### 稳定性优先（负责人 2026-11-30：先稳定，蒸馏几个 GB，交给用户，再按真实反馈优化；真实数据由负责人在本机系统上测）
- [x] S1 断网时等网络恢复（最长 4 小时），不让文件失败 — ✅ 2026-11-30 PR #142
- [ ] S2 重启后自动接着做（有次数上限）
- [ ] S3 单个文件长时间没有进展就跳过，不拖住整次运行
- [x] S4 长扫描件拆成约 34 KB 的文件（之前 330 页扫描件是一个 698 KB 的文件） — ✅ 2026-11-30 PR 见下
- [x] S5 所有版本的单个文件不超过约 60 KB（旧版原来可达 133 KB；三份 AS 5601 实测准确率不变，最大文件 133→64 KB；60 KB 比 45 KB 少 16 个文件边界）— ✅ 2026-11-30
- [x] S7 AS/NZS 标准的文件末尾列出「本文件引用、但在别的文件里的条款」及其文件和页码（原来只认 NCC 条款号，AS 标准一条都没有）。301 页的 +A2 版：0 → 44 条，全部指向存在的文件，准确率不变 — ✅ 2026-11-30
- [ ] S6 Docker 开机自启 — ✅ 负责人已勾选（2026-11-30）；防睡眠命令负责人已执行

- [ ] K1 基线：每题记录 Grok 的步骤、用时、来源数、出处是否精确、格式是否遵守（先量，再定及格线）。已有 8 题的初步数字在 KB_PLAN.md §2。
- [ ] K2 文件头补检索信息（clauses 带标题、tables、figures、defines、see_also）；A/B 对比后才发布。
- [ ] K3 技能瘦身（46 KB → 核心 ≤12 KB）+ 防「数值对、出处错」规则 + 保存后验证；A/B 证明正确率不降才采用。
- [ ] K4 已核实问答库：收割 → 确定性核对 → 发布到 Md_Library/Verified Answers/ → 技能第一步先查它；失效和纠错流程。
- [ ] K5 扫描件说法：「识别一致度」「需核对」，不再显示「未达标 低于阈值」；横向页和倒置页转正（验证无误转后合并）。
- [ ] K6 整理旧的未核实副本（需负责人同意）。
- [ ] K7 覆盖缺口：AS/NZS 3500.1–.4:2025 电子版（需负责人提供）。

- [ ] 每项开始前，按 PROMPT_V3 的方法列出备选方案并打分，低于 9.5 分的先改进方案再动手。每个开发项目都在计划文件里加一行，做完勾掉。

## 工作方式
- [ ] 一个阶段一个阶段做。阶段内自己决定，不要中途问我；每个阶段结束时给我简报，然后停下来，等我回"继续"再做下一阶段。阶段 4 里每完成一个开发项目也这样停一次。
- [ ] 简报用中文，固定格式：
  【完成】做了什么
  【数字】测得的结果和及格线对比
  【证据】日志、PR 或截图在哪里
  【未完成】还剩什么，下一阶段做什么
- [ ] 每个改动：建分支 → 开 PR → CI 全绿就自己合并 → 用启动脚本更新正式版 → 确认版本号 → 在计划文件里勾掉。
- [ ] 更新后正式版出问题：立刻回退到上一个能用的版本（git checkout 上一个提交再运行启动脚本），先恢复服务，再修问题。
- [ ] 长时间的任务放到后台跑，期间做别的事情。
- [ ] 写代码用 Sonnet 就够；遇到难题、做方案取舍时再换更强的模型。
- [ ] 卡住时，先换两种不同的方法；还不行，就在简报里写清楚卡在哪、试过什么，然后先做下一项。
- [ ] 只有这些交给我：付款、管理员密码、外部网站上的设置（Dropbox App Console、GitGuardian、Google）、填写密钥和密码。需要我做的事，用一句话写清楚在哪里、点什么。密钥不要发在聊天里，也不要写进代码。
- [ ] 有新的长期规则时，写进 CLAUDE.md，和代码改动放在同一个 PR 里。

## 基线（2026-12-01）
- [x] 已实现的需求整理成系统基线 `docs/BASELINE.md`，以后的修改、修 bug 都以它为准；CI `pr-rules` 检查版本号和基线。 — ✅ 2026-12-01（1.0.40，PR #183）
- [x] 基线第二版：每条写到具体测试并由 `test_baseline.py` 检查；补入早期已实现的需求（访问、备份、纠错规则等）；写明文档优先级。冷启动验收：新 agent 只读 CLAUDE.md 和 BASELINE.md，10 题全对（2 次读取，约 7.8 万 token）。 — ✅ 2026-12-01（1.0.42）
- [ ] 负责人看一遍 `docs/BASELINE.md`，标出不对的编号。

## Open items（唯一的待办清单，2026-12-01 从 CLAUDE.md §6 移来）
- [x] 压缩包本身那一行显示成「不入库」，应写成「压缩包，里面的文件单独蒸馏」。 — ✅ 2026-12-02（1.0.49）：行标签改为「压缩包，里面的文件单独蒸馏 · 里面 N 个文件，其中 M 个是文档…」，计数译成中文；基线 IN-3，测试 `distill.test.tsx`。
- [ ] 提取：页面侧栏被当成表格（UTNCC 第 3 页）。
- [ ] 复核页「找到 200 处」其实是列表上限，应写明已截断。
- [ ] 连接页面要写出需要登记的 Dropbox redirect URI（像 Google 那样）。
- [ ] 少数服务器错误信息只有英文。
- [ ] 启动脚本在开发文件夹里运行会把开发中的改动 stash 掉并切到 main（2026-12-01 发生过）；正式版应从 ~/fidelity 启动，或脚本在开发文件夹里拒绝运行。
- [ ] 界面打磨（参考 shadcn 风格，不改功能）：等负责人说数据蒸馏完再做，先给前后对比截图。
- [ ] GitGuardian：旧提交里有以前的 e2e 测试密码（一次性测试库），负责人按测试凭据关闭。
- [x] CLAUDE.md 第 8、12 条与基线 Q-3、Q-2 对齐（图纸和图片入库、低一致度扫描件带说明入库）；`test_baseline.py` 检查 CLAUDE.md 不再留着被取代的说法。 — ✅ 2026-12-02（1.0.47）
- [x] Library count check, Grok test of the skill with 10 cross-document questions, stamp/e-mail leak fixed, skill regenerated from the current library. — ✅ 2026-12-02 (2.0.0): 1,940 published files = 1,940 Markdown files (path by path); report `docs/acceptance/GROK_KB_TEST_2026-12-02.md`.
- [ ] Owner, after updating: in each of the 5 rooms click 「更新已发布文件的版本标注」 once, so every published file is sent again without stamps and without the reviewer's e-mail (no distilling).
- [ ] Owner: after reading the report, replace the content of Grok skill `au-compliance-kb` with `adapters/dist/grok/au-compliance-kb.md` (the trial skill `au-compliance-kb-trial` already holds it), then disable the trial.
- [ ] Extraction: a table can lose a column (AS 5601.1-2013(+A2) Figure 6.2: the fan-assisted values sit loose below the table; AS/NZS 3500.2:2021 Table 4.6.7.7: header shifted). Find the root cause in table extraction and measure how many tables are affected.
- [ ] Editions: copies of one edition disagree (AS/NZS 5601.1:2013 marked superseded in one room, current in another; std_id "AS 001" etc. given to manufacturer files in n2_Technical). Edition detection should look across rooms of one library and only at standards.
- [ ] Dropbox `/Library_Installation/md_library_staging/20261201-151414/` still holds 428 staged files from the 2026-12-01 publish (the drawings); clean up after the publish of drawings is confirmed complete, and find why staging was left.
- [ ] Scanned copies have no clause headings, so citations from them are harder (Grok cited table-of-contents pages from AS 2890.6:2022).
- [x] Owner decision 2026-12-02: keep one file per document; the skill makes Grok download and search standards instead of fetching them (2.0.1). Retest: 2 of 3 runs correct, one still fetched and answered "not found" (report §6). — ✅ 2026-12-02
