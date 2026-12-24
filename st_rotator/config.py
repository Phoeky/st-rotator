"""配置加载与校验。

配置既可以写成 JSON 文件，也可以在代码里用 ``Config.from_dict`` 直接构造。
Key 支持 ``${ENV_VAR}`` / ``${ENV_VAR:-默认值}`` 占位符，避免把密钥写进仓库。
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from .errors import ConfigError

# 支持的调度策略。adaptive 为当前默认：先避开最近限流的账号/模型，
# 再按在途数分散流量；其余策略保留给需要固定行为的场景。
STRATEGIES = ("adaptive", "round_robin", "least_inflight", "least_recent", "weighted")

# 重试退避模式：指数（1s→2s→4s→8s）或固定（每次都等同样久）
BACKOFF_MODES = ("exponential", "fixed")

# 图像接口（/v1/images/*）默认单次上游读超时（秒）：生图/图生图是非流式长耗时请求，
# 默认至少 180 秒，避免高分辨率出图被对话默认的 60 秒超时误杀并触发重复重试。
DEFAULT_IMAGE_TIMEOUT = 180.0

_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


def expand_env(value: str) -> str:
    """展开 ``${VAR}`` 与 ``${VAR:-默认值}``；未定义且无默认值时抛 ConfigError。"""

    def _sub(match: re.Match[str]) -> str:
        name, default = match.group(1), match.group(2)
        current = os.environ.get(name)
        if current:
            return current
        if default is not None:
            return default
        raise ConfigError(f"环境变量 {name} 未设置，且未提供默认值")

    return _ENV_PATTERN.sub(_sub, value)


def next_account_name(existing: Iterable[str]) -> str:
    """给一个不与现有账号重名的默认账号名（``账号1``、``账号2``……）。

    命名约定：从「现有账号数 + 1」起算，若该名字已被占用则继续往后找。
    所以现有 ``[账号1, 账号3]`` 会得到 ``账号4``（而不是补空位的 ``账号2``）——
    保持"追加在末尾"的直觉，同时避免和已存在的名字撞车。

    ⚠️ 批量加 Key 时必须**先算一次名字、整批复用**。如果每把 Key 都现算一次，
    它们会各自拿到一个新名字、被拆成 N 个账号，于是账号级配额聚合与 429 联动冷却
    全部失效（每把 Key 独占一份配额，同账号雪崩照样发生）。
    """
    names = {str(name) for name in existing}
    index = len(names) + 1
    while f"账号{index}" in names:
        index += 1
    return f"账号{index}"


@dataclass
class RateControlConfig:
    """主动限速策略。

    Attributes:
        mode: ``off`` 不限速 / ``fixed`` 固定速率 / ``adaptive`` AIMD 自适应。
        qps: fixed 的目标速率；adaptive 的初始速率。
        min_qps / max_qps: adaptive 的速率上下界。
        decrease: adaptive 撞 429 时的乘性衰减系数。
        increase_step: adaptive 恢复期的加性增量。
        recovery_seconds: 距离上次 429 多久才允许提速。
    """

    mode: str = "off"
    qps: float = 0.0
    min_qps: float = 0.15
    max_qps: float = 5.0
    decrease: float = 0.85
    increase_step: float = 0.05
    recovery_seconds: float = 8.0

    MODES = ("off", "fixed", "adaptive")

    def __post_init__(self) -> None:
        if self.mode not in self.MODES:
            raise ConfigError(f"rate_control.mode 必须是 {self.MODES} 之一，当前为 {self.mode!r}")
        if self.qps < 0:
            raise ConfigError("rate_control.qps 不能为负")
        if self.mode != "off" and self.qps <= 0:
            raise ConfigError(f"rate_control.mode={self.mode} 时 qps 必须 > 0")
        if self.mode == "adaptive":
            if self.min_qps <= 0:
                raise ConfigError("rate_control.min_qps 必须 > 0")
            if self.max_qps < self.min_qps:
                raise ConfigError("rate_control.max_qps 不能小于 min_qps")
            if not 0 < self.decrease < 1:
                raise ConfigError("rate_control.decrease 必须落在 (0, 1) 区间")
            if self.increase_step < 0 or self.recovery_seconds < 0:
                raise ConfigError("rate_control.increase_step / recovery_seconds 不能为负")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> "RateControlConfig":
        data = dict(data or {})
        unknown = set(data) - set(cls.__dataclass_fields__)
        if unknown:
            raise ConfigError(f"rate_control 存在未知字段: {sorted(unknown)}")
        return cls(**data)


@dataclass
class CooldownConfig:
    """冷却策略参数。

    Attributes:
        base/factor/max: 无法识别具体类型的 429 的兜底冷却序列。
        rps_pause: 账号级 RPS 耗尽后的短暂停（实测 2026-12-24：约 5 req/s，
            0.25s 后即可恢复）。RPS 是瞬时拥塞，不累计退避，也不冷却其它模型。
        tpm_base/tpm_factor/tpm_max: 可识别的 TPM / 资源池耗尽 429 的模型级
            软冷却序列。实测这类错误可在数秒内恢复，且同账号其它模型仍可用；
            因此只对当前模型短冷却，连续命中再逐级拉长。
        jitter: 抖动比例，取 [0, jitter] 的随机比例叠加，避免多进程同时苏醒。
        invalid_ttl: Key 被判失效后的复活探测间隔；<=0 表示永久失效。
        server_error: 5xx / 网络超时的短冷却秒数（不归咎于 Key，不累计退避）。
        model_unavailable: "模型不在套餐 / 套餐额度耗尽"的冷却秒数。
            这类错误不是凭据失效，但立刻重试同一把 Key 必然再失败（白打），
            给一个中短冷却让调度跳过它、到期自动复探。0 表示不冷却（旧行为）。
    """

    base: float = 30.0
    factor: float = 2.0
    max: float = 90.0
    rps_pause: float = 1.0
    tpm_base: float = 5.0
    tpm_factor: float = 2.0
    tpm_max: float = 30.0
    jitter: float = 0.5
    invalid_ttl: float = 600.0
    server_error: float = 2.0
    model_unavailable: float = 300.0

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> "CooldownConfig":
        data = dict(data or {})
        unknown = set(data) - set(cls.__dataclass_fields__)
        if unknown:
            raise ConfigError(f"cooldown 存在未知字段: {sorted(unknown)}")
        cfg = cls(**data)
        if cfg.base <= 0:
            raise ConfigError("cooldown.base 必须 > 0")
        if cfg.factor < 1:
            raise ConfigError("cooldown.factor 必须 >= 1")
        if cfg.max < cfg.base:
            raise ConfigError("cooldown.max 不能小于 cooldown.base")
        if cfg.rps_pause < 0:
            raise ConfigError("cooldown.rps_pause 不能为负")
        if cfg.tpm_base <= 0:
            raise ConfigError("cooldown.tpm_base 必须 > 0")
        if cfg.tpm_factor < 1:
            raise ConfigError("cooldown.tpm_factor 必须 >= 1")
        if cfg.tpm_max < cfg.tpm_base:
            raise ConfigError("cooldown.tpm_max 不能小于 cooldown.tpm_base")
        return cfg

@dataclass
class ModelFilterConfig:
    """模型可用过滤（白名单）：只允许列出的模型被使用。

    有些上游会在 ``/v1/models`` 里列出实际跑不通的模型。``available`` 是
    **白名单**：

    - 搭配进 ``available`` 后，**控制台选择器、网关透传的 ``/v1/models`` 只列出它们**；
    - 路由层对点名未列出模型（或未点名但默认模型不在白名单）的请求
      **直接返回 400 拒绝**，不再转发给上游——是真拦截，不是只藏不拦。

    留空（默认）表示不限制，所有模型可用。

    Attributes:
        available: 可用模型名列表，空列表 = 全部可用；支持 ``*`` 通配
            （如 ``sensenova-*``）。
    """

    available: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> "ModelFilterConfig":
        if data is None:
            return cls()
        if not isinstance(data, Mapping):
            raise ConfigError("model_filter 必须是对象")
        unknown = set(data) - set(cls.__dataclass_fields__)
        if unknown:
            raise ConfigError(f"model_filter 存在未知字段: {sorted(unknown)}")
        raw: Any = data.get("available") or []
        key = "available"
        if isinstance(raw, str):
            raise ConfigError(f"model_filter.{key} 必须是数组，例如 [\"deepseek-flash\"]")
        if not isinstance(raw, (list, tuple)):
            raise ConfigError(f"model_filter.{key} 必须是数组")
        available: list[str] = []
        for item in raw:
            if not isinstance(item, str):
                raise ConfigError(f"model_filter.{key} 只接受字符串，收到 {item!r}")
            name = item.strip()
            if name and name not in available:  # 去重但保持书写顺序
                available.append(name)
        return cls(available=available)

    def is_available(self, model_id: str) -> bool:
        """模型是否可用：白名单为空 → 全部放行；否则必须精确匹配或命中 ``*`` 通配。"""
        name = (model_id or "").strip()
        if not self.available:
            return True
        if not name:
            return False
        return any(fnmatch.fnmatchcase(name, pattern) for pattern in self.available)


@dataclass
class AccountConfig:
    """一个账号（可含多把 Key）。

    ``rpm_limit`` 是**账号级**配额：同一账号下的多把 Key 共享同一个 60s 滑动窗口
    （见 ``keypool.AccountState``），撞到上限时整个账号一起停，避免同账号的多把 Key
    连环送死。所以这里填的是**账号总配额**，不要再除以 Key 数量——除以 Key 数量是
    旧的"每把 Key 各自一个窗口"语义，会让闸门被收窄 N 倍。留空表示不做本地 RPM 限制，
    完全依赖上游 429 反馈。

    ``max_concurrency`` 是**每把 Key** 的并发上限（默认 16）：同一把 Key 同时最多
    放行多少个在途请求，超出部分在池里排队等释放。
    """

    name: str
    api_keys: list[str] = field(default_factory=list)
    rpm_limit: int | None = None
    # 账号级每秒请求上限（本地令牌桶）。2026-12-24 实测商汤约 5 req/s/账号，
    # 超过会立刻返回 429 rps exhausted；留空表示不做本地 RPS 限制。
    rps_limit: int | None = None
    max_concurrency: int = 16
    weight: float = 1.0
    tags: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.name:
            raise ConfigError("account.name 不能为空")
        # 允许空 api_keys：首次运行的零 Key 配置要能直接启动，
        # 空池请求会在 KeyPool.acquire 抛出友好错误（"Key 池为空"）。
        if self.rpm_limit is not None and self.rpm_limit <= 0:
            raise ConfigError(f"账号 {self.name} 的 rpm_limit 必须 > 0 或留空")
        if self.rps_limit is not None and self.rps_limit <= 0:
            raise ConfigError(f"账号 {self.name} 的 rps_limit 必须 > 0 或留空")
        if self.max_concurrency <= 0:
            raise ConfigError(f"账号 {self.name} 的 max_concurrency 必须 > 0")
        if self.weight <= 0:
            raise ConfigError(f"账号 {self.name} 的 weight 必须 > 0")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AccountConfig":
        data = dict(data)
        keys = data.pop("api_keys", None)
        if keys is None:
            keys = data.pop("keys", None)  # 兼容简写
        if isinstance(keys, str):
            keys = [keys]
        name = data.pop("name", None) or "default"
        known = {"rpm_limit", "rps_limit", "max_concurrency", "weight", "tags"}
        unknown = set(data) - known
        if unknown:
            raise ConfigError(f"账号 {name} 存在未知字段: {sorted(unknown)}")
        keys = [expand_env(str(k)).strip() for k in (keys or []) if str(k).strip()]
        return cls(name=name, api_keys=keys, **data)


@dataclass
class Config:
    """整体配置。"""

    base_url: str = "https://token.sensenova.cn/v1"
    # 必须是上游 /v1/models 里真实存在的模型名。写错会在运行时报 404 model is not found，
    # 而且因为是流式（已经发过 200），错误只能以 SSE error 事件的形式出现，不好排查。
    # 以 GET /v1/models 的返回为准，或用控制台切换。
    default_model: str = "deepseek-flash"
    accounts: list[AccountConfig] = field(default_factory=list)

    # 重试与超时
    max_attempts: int = 5
    timeout: float = 60.0
    # 图像接口（/v1/images/*）单次上游读超时（秒）；None 表示自动取 max(timeout, 180s)
    image_timeout: float | None = None
    connect_timeout: float = 10.0
    acquire_timeout: float = 120.0
    # 取 Key 的快速失败阈值：最快可用时刻若超过此秒数，立即返回 429 而不是干等。
    # 额度耗尽时所有 Key 会冷却数分钟，干等会把首字延迟拖到分钟级。
    acquire_fail_fast: float = 15.0
    max_total_wait: float = 90.0
    # 重试退避模式：
    #   exponential —— retry_backoff 起按 2 的幂增长，max_retry_backoff 封顶，再叠 30% 抖动；
    #   fixed       —— 每次都等同样的 fixed_backoff 秒，节奏可预测。
    backoff_mode: str = "exponential"
    retry_backoff: float = 0.5
    max_retry_backoff: float = 8.0
    # fixed 模式下的固定等待秒数（默认 1s）。
    fixed_backoff: float = 1.0

    # 主动限流
    rate_control: RateControlConfig = field(default_factory=RateControlConfig)

    # 调度
    strategy: str = "adaptive"
    cooldown: CooldownConfig = field(default_factory=CooldownConfig)

    # 可用模型白名单（空 = 全部可用；非空时只有清单里的模型能被调用，路由层真实拦截）
    model_filter: ModelFilterConfig = field(default_factory=ModelFilterConfig)

    # 连接池
    max_connections: int = 512
    max_keepalive: int = 64

    extra_headers: dict[str, str] = field(default_factory=dict)

    # ---------------------------------------------------------------- 校验

    def __post_init__(self) -> None:
        # 允许 accounts 为空：首次运行的零 Key 配置要能直接启动，
        # 空池请求会在 KeyPool.acquire 抛出友好错误（"Key 池为空"）。
        if self.strategy not in STRATEGIES:
            raise ConfigError(f"strategy 必须是 {STRATEGIES} 之一，当前为 {self.strategy!r}")
        if self.max_attempts < 1:
            raise ConfigError("max_attempts 必须 >= 1")
        if self.timeout <= 0 or self.connect_timeout <= 0:
            raise ConfigError("timeout / connect_timeout 必须 > 0")
        if self.image_timeout is not None and self.image_timeout <= 0:
            raise ConfigError("image_timeout 必须 > 0 或留空")
        if self.max_total_wait < 0:
            raise ConfigError("max_total_wait 不能为负")
        if self.acquire_fail_fast < 0:
            raise ConfigError("acquire_fail_fast 不能为负")
        if self.backoff_mode not in BACKOFF_MODES:
            raise ConfigError(f"backoff_mode 必须是 {BACKOFF_MODES} 之一，当前为 {self.backoff_mode!r}")
        if self.fixed_backoff < 0:
            raise ConfigError("fixed_backoff 不能为负")
        if not self.base_url.startswith(("http://", "https://")):
            raise ConfigError(f"base_url 必须以 http(s):// 开头，当前为 {self.base_url!r}")
        self.base_url = self.base_url.rstrip("/")

    @property
    def total_keys(self) -> int:
        return sum(len(a.api_keys) for a in self.accounts)

    # ---------------------------------------------------------------- 构造

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Config":
        data = dict(data)
        if "accounts" not in data:
            raise ConfigError("配置缺少 accounts 字段")
        raw_accounts = data.pop("accounts") or []  # 空列表合法：首次运行的零 Key 配置
        cooldown = CooldownConfig.from_dict(data.pop("cooldown", None))
        rate_control = RateControlConfig.from_dict(data.pop("rate_control", None))
        model_filter = ModelFilterConfig.from_dict(data.pop("model_filter", None))
        headers = {str(k): expand_env(str(v)) for k, v in (data.pop("extra_headers", None) or {}).items()}
        known = set(cls.__dataclass_fields__) - {
            "accounts", "cooldown", "rate_control", "extra_headers",
            "model_filter",
        }
        unknown = set(data) - known
        if unknown:
            raise ConfigError(f"配置存在未知字段: {sorted(unknown)}")
        accounts = [AccountConfig.from_dict(a) for a in raw_accounts]
        return cls(
            accounts=accounts,
            cooldown=cooldown,
            rate_control=rate_control,
            model_filter=model_filter,
            extra_headers=headers,
            **{k: expand_env(v) if isinstance(v, str) else v for k, v in data.items()},
        )

    @classmethod
    def from_file(cls, path: str | os.PathLike[str]) -> "Config":
        p = Path(path)
        if not p.is_file():
            raise ConfigError(f"配置文件不存在: {p}")
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ConfigError(f"配置文件不是合法 JSON: {exc}") from exc
        if not isinstance(raw, dict):
            raise ConfigError("配置文件根节点必须是对象")
        return cls.from_dict(raw)

    def to_dict(self, *, mask_keys: bool = True) -> dict[str, Any]:
        """导出为可序列化字典（默认脱敏，便于打日志）。"""
        from .keypool import mask_key

        return {
            "base_url": self.base_url,
            "default_model": self.default_model,
            "strategy": self.strategy,
            "max_attempts": self.max_attempts,
            "timeout": self.timeout,
            "image_timeout": self.image_timeout,
            "max_total_wait": self.max_total_wait,
            "backoff_mode": self.backoff_mode,
            "retry_backoff": self.retry_backoff,
            "max_retry_backoff": self.max_retry_backoff,
            "fixed_backoff": self.fixed_backoff,
            "rate_control": {
                "mode": self.rate_control.mode,
                "qps": self.rate_control.qps,
            },
            "accounts": [
                {
                    "name": a.name,
                    "api_keys": [mask_key(k) for k in a.api_keys] if mask_keys else list(a.api_keys),
                    "rpm_limit": a.rpm_limit,
                    "rps_limit": a.rps_limit,
                    "max_concurrency": a.max_concurrency,
                    "weight": a.weight,
                }
                for a in self.accounts
            ],
        }


# 可被 UI 直接改写的标量配置项（带类型转换）
_SCALAR_FIELDS: dict[str, type] = {
    "max_attempts": int,
    "max_total_wait": float,
    "timeout": float,
    "connect_timeout": float,
    "acquire_timeout": float,
    "acquire_fail_fast": float,
    "retry_backoff": float,
    "max_retry_backoff": float,
    "fixed_backoff": float,
    "max_connections": int,
    "max_keepalive": int,
}


class ConfigStore:
    """配置文件读写器：保留原始结构，只改动用户真正改过的地方。

    为什么需要它
    ------------
    最直觉的做法是「内存 Config → 序列化 → 覆盖写文件」。但这会踩一个坑：
    配置文件里的 Key 常常写成 ``${SENSENOVA_KEY_1}`` 占位符。内存里的 Config 是
    **展开后**的值，全量重写就会把占位符替换成明文密钥落盘——本来是为了不把密钥
    写进文件才用的占位符，结果被工具自己写进去了。

    所以这里保留从磁盘读到的**原始 dict**，只做定点修改（加一把 Key、换一个模型…），
    其他字段（包括占位符、自定义字段顺序、无关配置）原样保留。

    写入采用「临时文件 + 原子替换」，避免写一半被中断导致配置文件损坏。
    """

    def __init__(self, path: str | os.PathLike[str], raw: dict[str, Any], config: Config) -> None:
        self.path = Path(path)
        self._raw = raw
        self.config = config

    # ------------------------------------------------------------ 读写

    @classmethod
    def load(cls, path: str | os.PathLike[str]) -> "ConfigStore":
        p = Path(path)
        if not p.is_file():
            raise ConfigError(f"配置文件不存在: {p}")
        try:
            loaded = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ConfigError(f"配置文件不是合法 JSON: {exc}") from exc
        if not isinstance(loaded, dict):
            raise ConfigError("配置文件根节点必须是对象")
        return cls(p, loaded, Config.from_dict(loaded))

    def save(self) -> None:
        """原子落盘（先写临时文件再替换，避免写坏原文件）。"""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        text = json.dumps(self._raw, ensure_ascii=False, indent=2) + "\n"
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, self.path)

    def _accounts_raw(self) -> list[dict[str, Any]]:
        accounts = self._raw.get("accounts")
        if not isinstance(accounts, list):
            accounts = []
            self._raw["accounts"] = accounts
        return accounts

    @staticmethod
    def _matches(stored: Any, target: str) -> bool:
        """比较配置里存的 Key 与目标 Key，兼容 ``${ENV}`` 占位符写法。"""
        if not isinstance(stored, str):
            return False
        if stored == target:
            return True
        try:
            return expand_env(stored) == target
        except ConfigError:
            return False

    # ------------------------------------------------------------ 定点修改

    def add_key(
        self,
        key: str,
        account: str | None = None,
        *,
        rpm_limit: int | None = None,
        rps_limit: int | None = None,
        max_concurrency: int = 16,
        weight: float = 1.0,
    ) -> dict[str, Any]:
        """把一把 Key 写进配置文件；同名账号则追加，否则新建账号。"""
        key = (key or "").strip()
        if not key:
            raise ConfigError("api_key 不能为空")
        accounts = self._accounts_raw()
        name = account or next_account_name(
            item.get("name") for item in accounts if isinstance(item, dict)
        )
        for item in accounts:
            if isinstance(item, dict) and item.get("name") == name:
                keys = item.get("api_keys")
                if not isinstance(keys, list):
                    keys = []
                    item["api_keys"] = keys
                if any(self._matches(k, key) for k in keys):
                    raise ConfigError(f"账号 {name} 下已存在该 Key")
                keys.append(key)
                return item
        entry = {
            "name": name,
            "api_keys": [key],
            "rpm_limit": rpm_limit,
            "rps_limit": rps_limit,
            "max_concurrency": max_concurrency,
            "weight": weight,
        }
        accounts.append(entry)
        return entry

    def account_names(self) -> list[str]:
        """当前配置里的账号名（按出现顺序）。"""
        return [
            str(item["name"])
            for item in self._accounts_raw()
            if isinstance(item, dict) and item.get("name")
        ]

    def remove_key(self, key: str) -> bool:
        """从配置文件里删掉一把 Key；账号空了就一并删掉该账号。"""
        accounts = self._accounts_raw()
        removed = False
        for item in list(accounts):
            if not isinstance(item, dict):
                continue
            keys = item.get("api_keys")
            if not isinstance(keys, list):
                continue
            kept = [k for k in keys if not self._matches(k, key)]
            if len(kept) != len(keys):
                removed = True
                item["api_keys"] = kept
                if not kept:
                    accounts.remove(item)
        return removed

    def set_default_model(self, model: str) -> str:
        model = (model or "").strip()
        if not model:
            raise ConfigError("模型名不能为空")
        self._raw["default_model"] = model
        return model

    def set_strategy(self, strategy: str) -> str:
        if strategy not in STRATEGIES:
            raise ConfigError(f"strategy 必须是 {STRATEGIES} 之一，当前为 {strategy!r}")
        self._raw["strategy"] = strategy
        return strategy

    def set_backoff(self, *, mode: str | None = None, fixed_seconds: float | None = None) -> dict[str, Any]:
        """改写退避配置：模式（exponential / fixed）与固定模式下的秒数。"""
        if mode is not None:
            if mode not in BACKOFF_MODES:
                raise ConfigError(f"backoff_mode 必须是 {BACKOFF_MODES} 之一，当前为 {mode!r}")
            self._raw["backoff_mode"] = mode
        if fixed_seconds is not None:
            if fixed_seconds < 0:
                raise ConfigError("fixed_backoff 不能为负")
            self._raw["fixed_backoff"] = fixed_seconds
        return {"mode": self._raw.get("backoff_mode"), "fixed_seconds": self._raw.get("fixed_backoff")}

    def set_rate_control(self, **changes: Any) -> dict[str, Any]:
        """只把用户真正改动的字段写回文件，其余保持原样。"""
        cleaned = {k: v for k, v in changes.items() if v is not None}
        unknown = set(cleaned) - set(RateControlConfig.__dataclass_fields__)
        if unknown:
            raise ConfigError(f"未知的限速参数: {sorted(unknown)}")
        if not cleaned:
            return dict(self._raw.get("rate_control") or {})
        section = self._raw.get("rate_control")
        if not isinstance(section, dict):
            section = {}
            self._raw["rate_control"] = section
        section.update(cleaned)
        return dict(section)

    def set_scalar(self, field: str, value: Any) -> Any:
        """改写一个标量配置项（max_attempts / max_total_wait / timeout …）。"""
        if field not in _SCALAR_FIELDS:
            raise ConfigError(f"不支持的配置项: {field}")
        try:
            converted = _SCALAR_FIELDS[field](value)
        except (TypeError, ValueError) as exc:
            raise ConfigError(f"{field} 的值不合法: {value!r}") from exc
        self._raw[field] = converted
        return converted

    def set_section(self, name: str, values: Mapping[str, Any]) -> dict[str, Any]:
        """定点更新一个嵌套配置节（如 model_filter），其余字段原样保留。"""
        if not isinstance(values, Mapping) or not values:
            raise ConfigError("set_section 需要非空的字段映射")
        section = self._raw.get(name)
        if not isinstance(section, dict):
            section = {}
            self._raw[name] = section
        section.update(dict(values))
        return dict(section)

    # ------------------------------------------------------------ 重载

    def reload(self) -> Config:
        """从当前 raw 重新构造 Config（用于校验改动是否合法）。"""
        self.config = Config.from_dict(self._raw)
        return self.config
