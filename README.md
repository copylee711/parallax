# Parallax

> 视差：站的位置不同，看到的星就不同。

把知乎上的一场争论画成星图：每个回答是一颗星，同一种看法聚成一颗行星。

- **光桥**：不同立场的回答者都认可的说法（共识）
- **断层**：真正的分歧在哪里，是事实之争、价值之争、定义之争还是预测之争
- **星光到站**：几年前的高赞判断，今天应验了没有

知乎黑客松 S3 · 湾区共创季，「AI × 知识与探索」赛道作品。线上地址：<https://parallax.copylee.cn>

## 状态

已上线运行（<https://parallax.copylee.cn>）：支持**快答**（流式回答 + 13 种带来源校验的可视化组件 + 对照知乎直答 + 多轮追问）与**深研星图**（争鸣 / 口碑 / 攻略 / 推荐四种透镜、双判官立场合议、幻灯片导览与 3D 自由探索、「你站哪边」立场测试与分享卡、时间检验「星光到站」以及知乎 OAuth 登录）。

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
