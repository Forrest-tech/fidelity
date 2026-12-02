# 移交：au-compliance-kb（知识库问答 skill）— 2026-12-02

## 1. 现在是什么

- **skill 本体**：`/Library_Installation/au-compliance-kb.md`（Dropbox），16,167 字节，版本 2.0.2，和仓库 `adapters/dist/grok/au-compliance-kb.md` 大小一致。
- **生成方式**：`backend/app/adapters` 按库的当前内容生成；规则在 `adapters/template.md.j2` 和 `adapters/house_rules.yaml`。**不要直接改生成出来的 md，改模板，再重新生成。**
- **回答记录**：`/Library_Installation_Chat_Logs/`，今天已保存 3 条（溢流 gully、无障碍车位、烟道间距）。
- **Grok 里的 skill**：没有更新。日常用的 `au-compliance-kb` 仍是旧版，trial 版是 2.0.1 之前的内容。要用最新版，需要把仓库里的 md 内容粘贴到 Grok 的 Instructions 里（Name、Description 不用改）。

## 2. 代码和分支

- 分支：`feat/skill-large-files`，最新提交 `d63dbf4`（2.0.2）。
- PR：[#193](https://github.com/Forrest-tech/fidelity/pull/193)，**还没合并**，显示 BLOCKED，CI 列表为空。**需要先确认 CI 是否在跑，或是否要人工触发，再合并。**
- 已合并的相关 PR：#191（压缩包显示）、#192（去水印、去邮箱、skill 重建）。
- 测试：`backend/tests/test_adapters.py`、`test_baseline.py` 共 16 项通过。

## 3. 已经做到的

- 出处：引文下面紧跟出处行，出处是原始文件路径和 PDF 页码，不写 md 路径。
- 大文件：标准和 NCC 不用连接器直接读取，要下载后搜索。找不到要先下载再搜。
- 每个答案有 `Read:` 行，写明读了哪个文件。
- 表格：整张引用，原文，不改写。
- NSW 项目：写明适用的 NCC 版本（目前 NCC 2022，2027-05-01 起是 NCC 2025）。
- Dropbox 上的编码问题已解决（占位符改方括号，去掉会被隐藏的 HTML 注释）。

## 4. 已知问题（没有解决）

- **准确率没有达到 99%**：最后一次完整测试是 96%，而且是中间版本。最终版没有完整测过。
- **表格可能丢列**：个别副本的表格提取时丢失或错位。skill 会要求换副本，但坏副本仍在库里。
- **扫描件页码**：OCR 文本没有条款标题，页码容易引错。
- **Grok 有时仍直接读大文件**：规则只能约束，不能保证。
- **索引只覆盖 23 个主要标准**：其他标准靠文件名搜索，文件名不规范时会漏。
- **只核对了 md 副本**：除早期的少数核对外，答案的页码都是按 md 里的 `unit` 标记给的，没有对照原始 PDF。
- **2022 版 AS 5601.1、AS 2890.6:2022、AS 3740:2010 都是扫描件**，数值要人工核对。

## 5. 以后怎么改

1. 问题出在哪里：先在仓库里找对应的模板或规则，不要在 Dropbox 或 Grok 里直接改。
2. 改 `template.md.j2` 或 `house_rules.yaml`，运行 `python -m app.adapters.build --library <md 库副本>` 重新生成。
3. 跑 `pytest tests/test_adapters.py tests/test_baseline.py`。
4. 提交，开 PR，CI 全绿后合并。
5. 替换 Dropbox 上的 `au-compliance-kb.md`：先复制一份备份，再删除旧文件，写入新版，核对大小。
6. 替换 Grok 里的 skill：把新 md 内容粘贴到 Instructions。

## 6. 需要你（用户）决定或做的

- **决定是否在 99% 之前发布**：现在的版本可以作为 v1 测试版给用户用，但要标明已知问题，要求用户对照原始 PDF 核对重要数值。
- **合并 PR #193**：确认 CI 状态后合并。
- **在 Grok 里更新 skill**：粘贴最新版内容。
- **反馈渠道**：用户的问题请记录到 `[logs]/_error_reports/`，按 skill 第 9 节的格式写。
- **扫描件和表格问题**：需要人工核对，或者决定是否重新提取。

## 7. 关于 Dropbox 上的清理

- `md_library_staging` 已经由你删除。
- `au-compliance-kb.2026-11-07-backup.md`、`au-compliance-kb.before-final.md`、`au-compliance-kb.before-2.0.2.md` 都已删除。删掉的文件可以在 Dropbox 的「已删除文件」里恢复。
- 测试用的 `zz-encoding-test.md` 已删除。
