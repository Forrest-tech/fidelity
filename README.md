# Fidelity · 文档蒸馏与知识库系统 / Document Distillation and Knowledge Base

[中文](#中文) · [English](#english)

---

## 中文

### 简介

Fidelity 把公司的源文档（澳大利亚/新西兰标准、NCC、图纸、扫描件、Office 文件、邮件等）转换为 Markdown，供 Grok 等 AI 聊天工具检索。AI 回答技术问题时引用**精确的条款和页码**，每个发布的文件都经过准确率校验（目标 ≥ 99%）。

- **源文件只读**：系统从不修改输入文件夹。写入只发生在输出文件夹，且输出文件夹必须位于输入之外。
- **可追溯**：回答引用的是原始 PDF 的路径和页码，而不是 `.md` 副本。

### 主要功能

| 功能 | 说明 |
|---|---|
| 多种输入来源 | Dropbox 文件夹或共享链接（包括他人分享的链接）、Google Drive 文件夹、本机文件夹（只读挂载进 Docker） |
| 多种格式 | PDF（文本层；扫描件用 OCR）、图片、Word、Excel（含旧版 .xls）、PowerPoint、邮件（.msg/.eml，含附件）、HTML/Markdown、纯文本、CSV、旧版 .doc、DXF 图纸 |
| 压缩包 | zip、7z、tar 解压后，其中每个文档单独蒸馏；有密码或损坏的压缩包会注明原因 |
| 扫描件 OCR | RapidOCR 与 Tesseract 双引擎识别，以两者的一致率作为可信度指标 |
| 逐页复核 | Compare & review 页面逐页比对源文件与 Markdown；准确率达到阈值的文件可以一键接受 |
| 数字与规则检查 | 数字差异、规则检查作为复核提示，只供人工查看，不单独阻止发布 |
| 发布与回滚 | 新文件直接入库；替换文件先暂存再切换；旧版本保留，可由管理员回滚 |
| 修正规则 | 人工确认的修正可以成为同系列文件的规则，可按文件撤销或关闭 |
| 版本处理 | 旧版本在库中标明已被替代，同一版本只发布最佳副本 |
| 运行控制 | 断点续跑（未变化的文件跳过、下载可续传）、断网后等待、暂停/继续、按需分配 CPU 核数、房间队列调整 |
| 用户与权限 | 查看者、审核人、管理员三种角色；新账户需管理员批准；关键操作有审计日志 |
| 知识库输出 | 统一的 front matter 和页码标记；大文档按章节拆分；标准条款的交叉引用；输出目录与源目录结构一致；生成 Grok 技能包 |
| 界面 | 中英文双语，适配手机、平板和桌面宽度，并通过无障碍检查 |

### 工作流程

1. **建房间（Room）**：选择输入来源和输出文件夹，设置准确率阈值（默认 99%）。
2. **蒸馏**：按文件类型分诊，用文本层提取、OCR 或图纸处理方式读取，生成结构化 Markdown 并做校验。
3. **复核**：在 Compare & review 页面核对不达标或需要查看的文件。
4. **发布**：接受后写入知识库（Md_Library），并生成编号的发布说明。

### 快速开始（Mac + Docker）

1. 安装并启动 Docker Desktop。
2. 克隆仓库：

   ```bash
   git clone https://github.com/Forrest-tech/fidelity.git
   ```

3. 双击 `deploy/mac/Fidelity-Docker-启动.command`。它会拉取 `main`、在本机原生构建镜像、启动容器，并打开 http://127.0.0.1:8000。
4. 停止服务：双击 `deploy/mac/Fidelity-Docker-停止.command`。

数据保存在 Docker 数据卷 `fidelity-data` 和 `fidelity-appdata` 中。每日备份也保存在 Docker 中。

### 开发环境

- **后端**：FastAPI（Python），代码在 `backend/`。依赖见 `backend/requirements.txt`，用 uvicorn 启动。
- **前端**：React + Ant Design，代码在 `web/`。Node 版本固定在 `web/.nvmrc`（Node 24）。
- **本机开发**：`deploy/mac/install.sh` 安装依赖，`deploy/mac/run.sh` 启动应用。
- **独立的测试服务器**：设置 `FIDELITY_DATA_DIR=<目录>`，服务器和它启动的运行都会使用一个全新安装的独立数据目录。

### 测试

| 层级 | 工具 | 位置 |
|---|---|---|
| 后端单元与集成测试 | pytest（SQLite 与 PostgreSQL） | `backend/tests` |
| 前端单元测试 | vitest | `web/src/test` |
| 端到端与无障碍测试 | Playwright | `web/e2e` |
| Docker 端到端 | 在镜像内以新安装方式蒸馏文本 PDF、受版权保护的 PDF 和扫描件 | `backend/scripts/docker_distill_e2e.py` |

CI 在每个 PR 上运行以上测试，并检查密钥泄露（gitleaks）。

### 代码结构

| 路径 | 内容 |
|---|---|
| `backend/app/distill/` | 蒸馏流水线：分诊、提取、OCR、结构化、校验、发布 |
| `backend/app/jobs/` | 任务队列、容量控制、房间 |
| `backend/app/api/` | HTTP 接口 |
| `backend/app/auth/` | 登录、会话与权限 |
| `backend/app/ai/` | AI 辅助功能 |
| `web/src/pages/` | 页面，如 `DistillPage.tsx`（房间）、`ReviewPage.tsx`（逐页复核） |
| `web/src/components/` | 界面组件 |
| `web/src/locales/` | 中英文文案（`zh.json`、`en.json`） |
| `adapters/` | 面向聊天工具的适配包（Grok 技能首先） |
| `deploy/` | 部署脚本（Mac + Docker）；`deploy/windows/` 仅作历史参考 |
| `docs/` | 文档 |

### 文档

- [`docs/BASELINE.md`](docs/BASELINE.md)：系统当前行为的基线，每条需求一行，并附对应的测试
- [`docs/HANDOFF_PLAN.md`](docs/HANDOFF_PLAN.md)：未完成事项
- [`docs/PRODUCT_SPEC.md`](docs/PRODUCT_SPEC.md)、[`docs/REQUIREMENTS_V3.md`](docs/REQUIREMENTS_V3.md)、[`docs/KB_PLAN.md`](docs/KB_PLAN.md)：背景资料
- [`CLAUDE.md`](CLAUDE.md)：项目规则与工作方式

### 参与开发

- 在分支上开发，通过 Pull Request 合并到 `main`。不直接推送到 `main`，不强制推送。
- 每个 PR 都要提高 `backend/VERSION`：修复提高 PATCH，新功能提高 MINOR，需要使用者操作的变更提高 MAJOR。
- 改变程序行为的 PR 必须更新 `docs/BASELINE.md`，或在描述中勾选 "Baseline: unchanged"。
- 所有可见文字必须同时提供中文和英文。
- 代码、测试和文档中不得包含密钥、令牌或真实的链接密钥。测试使用虚拟值。

### 许可证

本项目以 MIT 许可证发布，详见 [LICENSE](LICENSE)。

---

## English

### Overview

Fidelity turns the company's source documents (Australian/New Zealand standards, the NCC, drawings, scans, Office files, e-mails and more) into Markdown, which AI chat tools such as Grok search. When the AI answers a technical question it cites the **exact clause and page**. Every published file is checked for accuracy (target ≥ 99 %).

- **Source files are read-only.** The system never changes the input folder. It writes only to the output folder, which must lie outside the input.
- **Traceable answers.** Citations point to the original PDF's path and page, not to the `.md` copy.

### Features

| Feature | Description |
|---|---|
| Input sources | Dropbox folders and shared links (including someone else's link), Google Drive folders, and folders on this Mac (mounted read-only into Docker) |
| Formats | PDF (text layer; scans through OCR), images, Word, Excel (including old .xls), PowerPoint, e-mail (.msg/.eml, attachments included), HTML/Markdown, plain text, CSV, old .doc, DXF drawings |
| Archives | zip, 7z and tar files are unpacked and every document inside is distilled on its own. Password-protected or damaged archives are reported with the reason |
| Scan OCR | Two engines, RapidOCR and Tesseract. The share of words the two engines agree on is the confidence measure |
| Page-by-page review | Compare & review shows the source and the Markdown side by side, page by page. A file that reaches the threshold can be accepted in one step |
| Number and rule checks | Number differences and rule checks are shown as places to look at. They never hold back a file on their own |
| Publishing and rollback | New files go straight into the library. Replacements are staged and then swapped. Earlier versions are kept, and administrators can roll them back |
| Correction rules | A confirmed fix can become a rule for the same series. Rules can be undone per document or switched off |
| Editions | Older editions in the library are marked as superseded. Only the best copy of an edition is published |
| Run control | Resumable runs (unchanged files are skipped, downloads resume), waiting for the network, pause and resume, a chosen number of CPU cores, and reordering of queued rooms |
| Users and roles | Viewer, reviewer and administrator roles. New accounts need administrator approval. Important actions are audited |
| Library output | Common front matter and page markers, large documents split into chapter files, cross-references between standard clauses, output folders that mirror the source, and a generated Grok skill pack |
| Interface | Chinese and English. Works at phone, tablet and desktop widths and passes accessibility checks |

### How it works

1. **Create a room**: choose the input source and the output folder, and set the accuracy threshold (default 99 %).
2. **Distil**: each file is triaged by type, read through its text layer, OCR or the drawing path, then turned into structured Markdown and verified.
3. **Review**: check the files that fall short or need a look in Compare & review.
4. **Publish**: accepted files are written to the knowledge base (Md_Library), with a numbered release note.

### Quick start (Mac + Docker)

1. Install and start Docker Desktop.
2. Clone the repository:

   ```bash
   git clone https://github.com/Forrest-tech/fidelity.git
   ```

3. Double-click `deploy/mac/Fidelity-Docker-启动.command`. It pulls `main`, builds the image natively on this Mac, starts the container and opens http://127.0.0.1:8000.
4. To stop, double-click `deploy/mac/Fidelity-Docker-停止.command`.

Data is kept in the Docker volumes `fidelity-data` and `fidelity-appdata`. Daily backups are also kept in Docker.

### Development

- **Backend**: FastAPI (Python) in `backend/`. Install `backend/requirements.txt` and run with uvicorn.
- **Frontend**: React and Ant Design in `web/`. The Node version is pinned in `web/.nvmrc` (Node 24).
- **Local development on macOS**: `deploy/mac/install.sh` installs the dependencies and `deploy/mac/run.sh` starts the app.
- **Separate test servers**: set `FIDELITY_DATA_DIR=<folder>`. The server and the runs it starts then use a brand-new installation with its own data.

### Testing

| Layer | Tool | Location |
|---|---|---|
| Backend unit and integration tests | pytest (SQLite and PostgreSQL) | `backend/tests` |
| Frontend unit tests | vitest | `web/src/test` |
| End-to-end and accessibility | Playwright | `web/e2e` |
| Docker end-to-end | Distils text PDFs, copy-restricted PDFs and scans inside the image as a new installation | `backend/scripts/docker_distill_e2e.py` |

CI runs these tests on every PR and scans for leaked secrets (gitleaks).

### Project layout

| Path | Contents |
|---|---|
| `backend/app/distill/` | Distilling pipeline: triage, extraction, OCR, structure, verification, publishing |
| `backend/app/jobs/` | Job queue, capacity control, rooms |
| `backend/app/api/` | HTTP API |
| `backend/app/auth/` | Sign-in, sessions and permissions |
| `backend/app/ai/` | AI assistance |
| `web/src/pages/` | Pages such as `DistillPage.tsx` (rooms) and `ReviewPage.tsx` (review) |
| `web/src/components/` | UI components |
| `web/src/locales/` | Chinese and English text (`zh.json`, `en.json`) |
| `adapters/` | Adapter packs for chat tools (the Grok skill first) |
| `deploy/` | Deployment scripts (Mac + Docker); `deploy/windows/` is kept for reference only |
| `docs/` | Documentation |

### Documentation

- [`docs/BASELINE.md`](docs/BASELINE.md): the agreed behaviour of the system, one line per requirement, each with its tests
- [`docs/HANDOFF_PLAN.md`](docs/HANDOFF_PLAN.md): open work
- [`docs/PRODUCT_SPEC.md`](docs/PRODUCT_SPEC.md), [`docs/REQUIREMENTS_V3.md`](docs/REQUIREMENTS_V3.md), [`docs/KB_PLAN.md`](docs/KB_PLAN.md): background
- [`CLAUDE.md`](CLAUDE.md): project rules and ways of working

### Contributing

- Work on a branch and merge into `main` through a Pull Request. Do not push to `main` directly, and do not force-push.
- Every PR raises `backend/VERSION`: PATCH for fixes, MINOR for new features, MAJOR for changes that need the owner to act.
- A PR that changes program behaviour must update `docs/BASELINE.md`, or tick "Baseline: unchanged" in its description.
- Every visible text must exist in both Chinese and English.
- No keys, tokens or real link keys in code, tests or documentation. Tests use dummy values.

### License

Released under the MIT License. See [LICENSE](LICENSE).
