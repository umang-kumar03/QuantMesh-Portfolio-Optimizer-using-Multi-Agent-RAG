"""Configuration loading: YAML files under config/ with environment-variable overrides."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"


def _load_yaml(name: str) -> dict[str, Any]:
    path = CONFIG_DIR / name
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def _load_dotenv() -> None:
    """Minimal .env loader (no extra dependency). Existing env vars win."""
    env_path = PROJECT_ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


@dataclass
class Settings:
    raw: dict[str, Any]
    stocks: dict[str, Any]
    models: dict[str, Any]
    risk: dict[str, Any]
    optimization: dict[str, Any]
    backtesting: dict[str, Any]
    env: dict[str, str] = field(default_factory=dict)

    # ---- convenience accessors -------------------------------------------------
    def path(self, key: str) -> Path:
        p = Path(self.raw["paths"][key])
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def data_mode(self) -> str:
        return self.raw["data"]["mode"]

    @property
    def is_demo(self) -> bool:
        return self.data_mode == "synthetic_demo"

    @property
    def database_path(self) -> Path:
        return self.path("demo_database") if self.is_demo else self.path("database")

    @property
    def models_dir(self) -> Path:
        return self.path("demo_models_dir") if self.is_demo else self.path("models_dir")

    @property
    def model_artifact_path(self) -> Path:
        name = "quantmesh_final_model_DEMO_SYNTHETIC.pkl" if self.is_demo else "quantmesh_final_model.pkl"
        override = self.env.get("MODEL_ARTIFACT_PATH")
        if override and not self.is_demo:
            p = Path(override)
            return p if p.is_absolute() else PROJECT_ROOT / p
        return self.models_dir / name

    @property
    def metrics_dir(self) -> Path:
        d = self.path("metrics_dir")
        return d / "demo" if self.is_demo else d

    @property
    def horizon(self) -> int:
        return int(self.raw["prediction"]["horizon"])

    @property
    def benchmark(self) -> str:
        return self.raw["data"]["benchmark"]

    @property
    def unseen_stocks(self) -> list[str]:
        return list(self.raw["splits"]["unseen_stocks"])

    def universe(self) -> dict[str, dict[str, str]]:
        """{ticker: {"name": ..., "sector": ...}} for the 30-company universe."""
        out: dict[str, dict[str, str]] = {}
        for sector, members in self.stocks["sectors"].items():
            for ticker, name in members.items():
                out[ticker] = {"name": name, "sector": sector}
        return out

    @property
    def development_stocks(self) -> list[str]:
        unseen = set(self.unseen_stocks)
        return [t for t in self.universe() if t not in unseen]

    @property
    def llm_configured(self) -> bool:
        return bool(self.env.get("LLM_PROVIDER")) and bool(self.env.get("LLM_API_KEY"))


_ENV_MAP = {
    "TRAIN_START_DATE": ("data", "start_date"),
    "TEST_END_DATE": ("splits", "test_end"),
    "TRAIN_END_DATE": ("splits", "train_end"),
    "VALIDATION_END_DATE": ("splits", "validation_end"),
    "PREDICTION_HORIZON": ("prediction", "horizon"),
    "DEFAULT_RISK_TOLERANCE": ("app", "default_risk_tolerance"),
    "DEFAULT_MAX_ALLOCATION": ("app", "default_max_allocation"),
    "QUANTMESH_DATA_MODE": ("data", "mode"),
    "MARKET_DATA_PROVIDER": ("data", "provider"),
}


def _sqlite_path_from_url(url: str) -> str | None:
    if url.startswith("sqlite:///"):
        return url[len("sqlite:///"):]
    return None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    _load_dotenv()
    raw = _load_yaml("settings.yaml")
    for env_key, (section, key) in _ENV_MAP.items():
        val = os.environ.get(env_key)
        if val not in (None, ""):
            cur = raw[section].get(key)
            raw[section][key] = type(cur)(val) if isinstance(cur, (int, float)) and not isinstance(cur, bool) else val
    if os.environ.get("TEST_END_DATE"):
        raw["data"]["end_date"] = os.environ["TEST_END_DATE"]
    db_url = os.environ.get("DATABASE_URL")
    if db_url and _sqlite_path_from_url(db_url):
        raw["paths"]["database"] = _sqlite_path_from_url(db_url)
    if os.environ.get("VECTOR_STORE_PATH"):
        raw["paths"]["vector_store_dir"] = os.environ["VECTOR_STORE_PATH"]
    risk = _load_yaml("risk.yaml")
    if os.environ.get("ENABLE_GARCH"):
        risk["garch"]["enabled"] = os.environ["ENABLE_GARCH"].lower() in ("1", "true", "yes")
    env_keys = ["LLM_PROVIDER", "LLM_API_KEY", "LLM_MODEL", "EMBEDDING_MODEL", "ENABLE_RAG",
                "MODEL_ARTIFACT_PATH", "LOG_LEVEL", "QUANTMESH_ENABLE_TRAINING_API"]
    env = {k: os.environ.get(k, "") for k in env_keys}
    return Settings(
        raw=raw,
        stocks=_load_yaml("stocks.yaml"),
        models=_load_yaml("models.yaml"),
        risk=risk,
        optimization=_load_yaml("optimization.yaml"),
        backtesting=_load_yaml("backtesting.yaml"),
        env=env,
    )


def reset_settings_cache() -> None:
    get_settings.cache_clear()
