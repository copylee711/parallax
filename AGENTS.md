# AGENTS.md

Parallax（原名「横看成岭」，2026-11-14 改名并切换为星图主题，见规格 05）：知乎黑客松 S3「AI × 知识与探索」赛道作品。输入一个有争议的问题，把知乎上的讨论画成一张星图：双方都认的共识、真正的分歧点及其类型，以及几年前的判断今天是否应验。

用中文与用户交流，代码注释与文档也用中文。

## 先读这些

| 文件 | 何时读 |
|---|---|
| `docs/design/01-数据契约与接口.md` | 改结果结构、数据库、HTTP 接口、SSE 事件之前 |
| `docs/design/02-流水线与提示词.md` | 改分析流水线、提示词、阈值之前 |
| `docs/design/03-界面规格.md` | 做前端之前（交互与数据呈现；视觉以 05 为准） |
| `docs/design/04-开发排期与执行手册.md` | 决定做什么、砍什么之前；里程碑与出口标准在这里 |
| `docs/design/05-主题PlanB-星图.md` | 现行视觉主题：星图、Parallax 品牌、幻灯片式结果页、3D 刘看山 |
| `docs/design/06-问题类型与广度扩展.md` | 问题类型透镜（口碑、攻略、推荐、解惑、成因、经历）；改路由、条目抽取、各透镜呈现之前 |
| `docs/design/07-快答与可视化组件.md` | 快答（基础能力，流式文字 + 可视化组件）与深研（星图）两档；追问与组件库；**当前排期以它的 §8 为准** |
| `docs/devlog.md` | 每天结束时追加几行 |

规格是唯一契约。改动行为先改对应规格，再改代码。规格之间冲突时：数据结构以编号小的为准，排期与取舍以编号大的为准。

上一级目录 `../` 有立项时的调研与规划（`方向规划.md`、`落地计划.md`、`research/`、`probe/`），不属于本仓库，必要时可读。

## 目录

```
backend/app/config.py        环境变量 → Settings（供应商链、判官、知乎密钥）
backend/app/db.py            SQLite 表结构与缓存、调用日志、额度计数
backend/app/timebands.py     检索时间片与知乎 SortBy 构造
backend/app/clients/         zhihu.py（知乎）、llm.py（大模型供应商链）、judges.py（双判官合议）
backend/app/pipeline/        流水线各阶段；目前有 retrieve.py（阶段 A）
backend/app/services.py      装配各客户端，API 与命令行共用
backend/app/main.py          FastAPI 入口；存在 frontend/dist 时一并托管前端
backend/app/cli.py           命令行：status / retrieve / judge-smoke
backend/tests/               单元测试，全部用假传输层，不打真实接口
frontend/                    Vue 3 + TypeScript + Vite；pages/ 页面，components/ 组件，lib/ 主图几何与分析进度状态；lib/starScene.ts 星图场景、lib/voyage.ts + lib/cruise.ts 分析中的巡星与巡航、lib/kanshan.ts 3D 刘看山、components/SpaceBackdrop.vue 全站星空（lib/sky.ts 触发动效）；品牌名在 src/brand.ts
deploy/                      Dockerfile、compose.yaml、deploy.sh
training/                    自训立场小模型（M3）
docs/                        设计规格与开发日志
```

## 常用命令

```bash
cd backend && uv sync                                  # 安装依赖（Python 3.12）
cd backend && uv run pytest -q                         # 单元测试
cd backend && uv run python -m app.cli status          # 查额度与供应商状态（真实接口，不耗额度）
cd backend && uv run python -m app.cli retrieve "议题"  # 真实检索并落库（消耗知乎搜索额度）
cd backend && uv run uvicorn app.main:app --port 8000  # 本地后端
cd frontend && npm run dev                             # 本地前端，/api 代理到 8000；只改前端时可在 frontend/.env.development.local 写 PARALLAX_API=https://parallax.copylee.cn 直接读线上数据
bash deploy/deploy.sh                                  # 把已提交的 HEAD 部署到 xa
```

密钥从环境变量读取；本地开发时 `backend/app/config.py` 会加载仓库根目录的 `.env`（不覆盖已有环境变量）。变量名见 `.env.example`。

## 必须遵守的实测约束

这些都是踩过的坑，改相关代码时不要绕开：

- **知乎搜索同一密钥不能并发**：并发会被静默限流，返回 `Code=0` 但结果为空。`ZhihuClient` 给每个密钥一条顺序队列，间隔 0.6 秒。不要用 `asyncio.gather` 并发调用同一个客户端去"提速"——请求会自动排队，并发只会让排队更乱。
- **只有 `CreateTime` 范围过滤能换一批结果**。按赞同数、评论数排序或过滤，都只是对同一批 10 条重排或筛选。检索策略是"检索式 × 时间片"。
- **知乎搜索单次最多 10 条，不能翻页，只返回摘要**。不抓取知乎原文页面（403，且赛事规则禁止批量爬取）。
- **决策模型的 choice 题必须用 `criteria` 字典**写选项，写成数组会得到误导性的 422 "Endpoint is unavailable"。
- **调 OpenCode 必须带自定义 User-Agent**（否则 Cloudflare 403），对话接口还要带 `x-opencode-session`。
- **DeepSeek 默认开思考，会吃光输出额度**。除时间检验判定外，一律 `"thinking": {"type": "disabled"}`。官方接口的模型名是 `deepseek-flash`。
- **xa 直连 DeepSeek 官方会超时**，要经本机 Mihomo（`DEEPSEEK_PROXY=http://127.0.0.1:7890`）。其他三个服务直连可用。
- 两个决策模型都是免费档。【实测】Jev 免费档成功约 250 次后先 429、再一直 451，xa 上始终 451。遇 451 停用 1 小时；面板取前两个可用判官，Jev 不可用时由大模型判官 `llm` 顶上（规格 02 D1b）。

## 工程约定

- 所有外部调用经过 `clients/` 下的客户端，并写 `call_log`。不要在别处直接发 HTTP 请求。
- 测试不打真实接口，用 `httpx.MockTransport`；需要真实数据时用录制的响应做夹具。
- 新增外部依赖前，先用 Context7 查该库当前版本的文档。
- 界面上每个结论、数字、图形元素都要能点回原回答链接；低置信度的判断要显式标出。没有来源的数字不上图。
- 快答与追问里的可视化组件只能由模型输出受限的 JSON 规格（见规格 01 §5、07 §3），模型不输出 HTML；全网来源的数字必须原样出现在该来源摘要里。
- 不调用任何知乎发布类接口。

## 密钥与提交

- 密钥只放 `.env` 和服务器的 `/opt/parallax/.env`。不进仓库、前端、日志、截图、视频。
- 提交前钩子 `scripts/hooks/pre-commit` 会扫描暂存内容里的真实密钥值。新克隆后执行 `git config core.hooksPath scripts/hooks`。
- **git 提交只署用户本人的名字，不加任何 AI 署名行（包括 Co-Authored-By）。**
- 提交历史如实，不改写、不倒填。评审可能核实开发过程。
- 用户已授权（2026-12-06）：改动验证通过后自行决定何时提交、推送，不用等用户确认。
- 线上容器里跑命令行要用虚拟环境的 Python：`docker exec -w /app/backend parallax-app-1 /app/backend/.venv/bin/python -m app.cli …`（例如 `invite --note 评委 --uses 30 --days 30 --valid 14` 生成特权激活码）。
- 仓库 `copylee711/parallax`（原 chengling，GitHub 自动跳转）目前私有，12 月 5 日提交作品时公开。服务器目录 `/opt/parallax`、镜像 `parallax`、容器 `parallax-app-1`、数据库 `parallax.db`（2026-11-15 从 chengling 统一改名；环境变量用 `PARALLAX_*`，代码仍兼容旧名 `CHENGLING_*`）。

## 下线与恢复（2026-12-20 赛后下线）

比赛已结束（获优秀奖），线上服务已有序下线，当前状态：

- `gz`：`parallax.copylee.cn` 现在是**静态线上存档**（`/var/www/parallax-archive`，Caddy 直接托管，不经 xa 和隧道）：比赛期间画好的全部 472 张星图和 101 次快答都能看，旧链接 `/t/{id}`、`/q/{id}` 照常打开，讲解页在 `/pitch/`；不能分析新问题、追问、登录，`/api/*`、`/auth/*` 返回 410。原反向代理配置备份在 `/etc/caddy/parallax.caddy.bak-before-offline-20261220`，中间用过的 410 停服说明页备份在 `parallax.caddy.bak-410-20261220`。
- 存档怎么生成：前端 `archive` 构建模式（`npm run build:archive` → `frontend/dist-archive/`）复用离线版的接口拦截 `src/offline.ts`，但只内嵌目录，议题、事件流、快答详情运行时从同站 `/archive-data/` 按需取；数据由 `frontend/offline/export-archive.py` 从备份库导出到 `frontend/archive-data/`（约 50 MB，不进仓库）。导出时先用备份库在本机起一个只读后端（`PARALLAX_DB` 指向解压后的库，`PARALLAX_SKIP_RECOVER=1`，`PARALLAX_HOT_HOURS` 置空，知乎和模型密钥全部换成占位值），再运行 `backend/.venv/Scripts/python.exe frontend/offline/export-archive.py --db 库路径 --api http://127.0.0.1:8765`。部署：把 `dist-archive/` 和 `archive-data/`（放在站点根的 `archive-data/` 下）打包传到 gz，解压到 `/var/www/parallax-archive.new` 后替换旧目录。
- `xa`：容器已 `docker compose -p parallax down`，不会随重启拉起；只保留最终镜像 `parallax:f7026f6`（即 `latest`）。数据目录 `/opt/parallax/data` 与 `/opt/parallax/.env` 原样保留，最终一致性快照是 `/opt/parallax/data/parallax-final-20261220.db`。本机另有压缩备份 `../parallax-backup/parallax-final-20261220.db.gz`（sha256 f5b5e198…c047）。
- `agent-tunnel` 已去掉 `-R 127.0.0.1:18081:127.0.0.1:18080`（xa `/etc/systemd/system/agent-tunnel.service`，备份 `/root/agent-tunnel.service.bak-before-parallax-offline`），`gz` 的 `/etc/ssh/sshd_config.d/60-agent-tunnel.conf` 也只放行 17891（备份在 `/root/`）。隧道本身保留：它承载 gz:17891 → xa:7890，`gz` 的 Caddy 用它做证书续期代理。
- 运维仓库的 `parallax` 监控项改为探测存档站的 `https://parallax.copylee.cn/archive-data/index.json`（归属 gz，ops 提交 961b6e5）；`xa-ssh-tunnel` 监控原来探测的是 18081 上 Parallax 的 `/healthz`，下线后误报过一次，已改为 TCP 探测 17891（ops 提交 a4fa89e、9424fae、ec9a8bf）。
- 旧域名 chengling.copylee.cn 的 DNS 早已不解析，`gz` Caddy 里的跳转站点也已删除。

恢复步骤：先在 `gz` 的 `60-agent-tunnel.conf` 里把 `127.0.0.1:18081` 加回 `PermitListen` 并 `sshd -t && systemctl reload ssh`，再在 xa 的 `agent-tunnel.service` 加回 `-R 127.0.0.1:18081:127.0.0.1:18080` 后 `systemctl daemon-reload && systemctl restart agent-tunnel`（顺序不能反，否则 `ExitOnForwardFailure` 会让隧道起不来）；然后 `ssh xa 'cd /opt/parallax/src/deploy && docker compose -p parallax up -d'`；`gz` 上用备份覆盖 `parallax.caddy`（备份里还带着已废弃的 chengling 站点，恢复时删掉）后 `caddy validate` 再 `systemctl reload caddy`；最后把运维仓库 `parallax` 监控项改回探测 `https://parallax.copylee.cn/healthz`、`host_id: xa`、`depends_on: [xa-ssh-tunnel]` 并部署。存档目录 `/var/www/parallax-archive` 恢复后可删。**下线期间不要运行 `deploy/deploy.sh`，它会把服务重新拉起。**

## 部署

- 服务器 `xa`（Ubuntu 22.04，Docker）运行容器，主机网络，监听 `127.0.0.1:18080`。
- `agent-tunnel` 把它反向映射到 `gz` 的 `127.0.0.1:18081`，`gz` 的 Caddy（`/etc/caddy/parallax.caddy`）以 `https://parallax.copylee.cn` 对外提供（旧域名 chengling.copylee.cn 301 跳转到新域名）。后端不可达时 Caddy 返回维护页。
- 镜像构建在 xa 上进行：基础镜像固定为 xa 已缓存的版本；Python 依赖从阿里云 PyPI 镜像、npm 依赖从 npmmirror 直连安装（xa 经代理访问 PyPI 会超时）。加依赖后照常更新锁文件即可，Dockerfile 会从锁文件导出带哈希的清单。
- `xa` 上原有的 Iris 服务已停用，恢复方法在 `xa:/root/IRIS-RESTORE.md`。
- 改 `gz` 的 Caddy 前先 `caddy validate`；新站点的日志文件要先建好并归 `caddy` 用户所有，否则重载失败。
- 上线新服务、调整域名/健康检查接口（如 `/healthz`）/SSH 隧道端口，或下线/关闭 Parallax 服务时，须同步更新运维仓库（`d:\Projects\ops`，GitHub `copylee711/ops`）中的 `backend/config/monitors.yaml` 并部署生效，避免 `ops.copylee.cn`、`status.copylee.cn` 展示过期状态或触发误告警。

## 赛事规则要点

- 官方确认：12.05 之前可以开发、可以训练模型；截止后线上作品可以更新，但**计划书 12.07 10:00 后不能修改**。计划书只写那时已上线的功能和真实测得的数字。
- 评分：AI 场景价值 40%、创新度 25%、完成度 25%、体验与设计 10%。
- 评审期（12.07–12.11）评委在滚动体验线上作品，只发修复。
