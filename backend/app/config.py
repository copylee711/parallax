"""运行配置。只从环境变量读取；本地开发时会先加载仓库根目录或 backend/ 下的 .env（不覆盖已有环境变量）。"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent


def load_dotenv(*paths: Path) -> None:
    for path in paths:
        if not path.is_file():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


def key_id(secret: str) -> str:
    """日志与额度表里用来区分密钥的短标识，不可逆。"""
    return hashlib.sha256(secret.encode()).hexdigest()[:8]


@dataclass(frozen=True)
class Provider:
    """一个 OpenAI 兼容的对话接口。"""

    name: str
    base_url: str
    api_key: str
    model: str
    proxy: str | None = None
    session_header: str | None = None  # OpenCode 要求的会话头名


@dataclass(frozen=True)
class JudgeConfig:
    name: str
    url: str
    api_key: str
    model: str


@dataclass(frozen=True)
class Settings:
    zhihu_secrets: tuple[str, ...]
    providers: tuple[Provider, ...]
    judges: tuple[JudgeConfig, ...]
    db_path: Path
    user_agent: str = "parallax/0.1"
    zhihu_interval: float = 0.6
    zhihu_base: str = "https://developer.zhihu.com"
    judge_concurrency: int = 6
    llm_concurrency: int = 16  # 02 §L：8 时抽主张与大模型判官排队明显
    stance_model: Path | None = None   # 02 §D0：自训小模型目录；不设则不预筛
    stance_none_min: float = 0.97
    extra: dict = field(default_factory=dict)


def _env(env, name: str) -> str:
    """项目原名 chengling，2026-11-15 统一改名 parallax：环境变量先读 PARALLAX_*，读不到再读旧名 CHENGLING_*。"""
    return (env.get(f"PARALLAX_{name}") or env.get(f"CHENGLING_{name}") or "").strip()


def _default_db() -> Path:
    """本地默认库 backend/data/parallax.db；只有改名前的 chengling.db 时沿用它。"""
    new, old = BACKEND_DIR / "data" / "parallax.db", BACKEND_DIR / "data" / "chengling.db"
    return old if old.exists() and not new.exists() else new


def load_settings() -> Settings:
    load_dotenv(REPO_DIR / ".env", BACKEND_DIR / ".env")
    env = os.environ

    secrets = [s.strip() for s in env.get("ZHIHU_ACCESS_SECRETS", "").split(",") if s.strip()]
    if not secrets and env.get("ZHIHU_ACCESS_SECRET"):
        secrets = [env["ZHIHU_ACCESS_SECRET"].strip()]

    providers: list[Provider] = []
    if env.get("OPENCODE_GO_API_KEY"):
        providers.append(Provider(
            name="opencode-go",
            base_url=env.get("OPENCODE_GO_BASE_URL", "https://opencode.ai/inference/go/openai/v1"),
            api_key=env["OPENCODE_GO_API_KEY"],
            model=env.get("OPENCODE_GO_MODEL", "deepseek-v4.1-flash"),
            proxy=env.get("OPENCODE_PROXY") or None,
            session_header="x-opencode-session",
        ))
    if env.get("DEEPSEEK_API_KEY"):
        providers.append(Provider(
            name="deepseek",
            base_url=env.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            api_key=env["DEEPSEEK_API_KEY"],
            model=env.get("DEEPSEEK_MODEL", "deepseek-flash"),
            proxy=env.get("DEEPSEEK_PROXY") or None,
        ))

    judges: list[JudgeConfig] = []
    if env.get("OPENCODE_GO_API_KEY"):
        judges.append(JudgeConfig(
            name="jev",
            url=env.get("JEV_URL", "https://opencode.ai/inference/systemone/v1/systemone"),
            api_key=env["OPENCODE_GO_API_KEY"],
            model=env.get("JEV_MODEL", "jev-1.13-free"),
        ))
    if env.get("OPENROUTER_API_KEY"):
        judges.append(JudgeConfig(
            name="pplx",
            url=env.get("PPLX_DECIDER_URL", "https://openrouter.ai/api/alpha/decisions"),
            api_key=env["OPENROUTER_API_KEY"],
            model=env.get("PPLX_DECIDER_MODEL", "perplexity/pplx-decider-v1.3:free"),
        ))

    db_path = Path(_env(env, "DB") or str(_default_db()))
    return Settings(
        zhihu_secrets=tuple(secrets),
        providers=tuple(providers),
        judges=tuple(judges),
        db_path=db_path,
        user_agent=_env(env, "USER_AGENT") or "parallax/0.1",
        stance_model=Path(_env(env, "STANCE_MODEL")) if _env(env, "STANCE_MODEL") else None,
        stance_none_min=float(_env(env, "STANCE_NONE_MIN") or 0.97),
    )
