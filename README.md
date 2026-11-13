# 横看成岭

> 横看成岭侧成峰，远近高低各不同。——苏轼《题西林壁》

把知乎上的一场争论，画成一张看得见共识与分歧的地图：

- **都看得见的**：不同立场的回答者都认可的说法
- **横看成岭，侧成峰**：真正的分歧在哪里，是事实之争、价值之争、定义之争还是预测之争
- **走远了再看**：几年前的高赞判断，今天应验了没有

知乎黑客松 S3 · 湾区共创季，「AI × 知识与探索」赛道作品。线上地址：<https://chengling.copylee.cn>

## 状态

开发中。当前完成第一个里程碑（M0）：知乎、大模型、立场判官三个客户端，数据库，检索阶段，以及部署链路。

## 本地运行

需要 Python 3.12、[uv](https://docs.astral.sh/uv/)、Node.js 22+。

```bash
cp .env.example .env          # 填入密钥
cd backend && uv sync && uv run pytest -q
uv run python -m app.cli status
uv run uvicorn app.main:app --port 8000
cd ../frontend && npm install && npm run dev
```

## 文档

- [数据契约与接口](docs/design/01-数据契约与接口.md)
- [流水线与提示词](docs/design/02-流水线与提示词.md)
- [界面规格](docs/design/03-界面规格.md)
- [开发排期与执行手册](docs/design/04-开发排期与执行手册.md)
- [开发日志](docs/devlog.md)

## 数据与模型

- 数据来自[知乎数据开放平台](https://developer.zhihu.com/)：知乎搜索、全网搜索、热榜。只使用接口返回的摘要与链接，所有结论都回链原回答。
- 大模型：DeepSeek V4.1 Flash（经 OpenCode Go，DeepSeek 官方接口为备用）。
- 立场判定：TypeSafe Jev 与 Perplexity Decider 两个决策模型合议。

## 许可证

[MIT](LICENSE)
