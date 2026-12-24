"""Key 池：多账户 / 多 Key 的轮换调度、冷却与统计。

设计要点
--------
1. 每把 Key 独立维护状态：健康 / 在途中 / 冷却中 / 已失效，外加最近 60s 的请求
   时间窗，用于本地 RPM 预限流（主动避开而不是被动挨打）。"在途中" 表示这把 Key
   正被占用（有一或多个请求未返回），仍是健康可用的，只是暂时轮不到。
2. ``acquire()`` 返回一把被"占用"的 Key，必须在 ``finally`` 里 ``release()``；
   所有等待都挂在 ``Condition`` 上，Key 一恢复可用立刻唤醒，不做无谓轮询。
3. 429 分型处理：rps exhausted 只做账号级瞬时停（不连坐其它模型）；TPM /
   资源池耗尽只冷却“账号 + 当前模型”，同账号其它模型仍可路由；401/403
   才标记失效。5xx / 网络超时仍只做短冷却。
4. 全程持锁时间极短，多线程下安全。异步场景可用 ``asyncio.to_thread`` 包裹。
"""

from __future__ import annotations

import contextlib
import hashlib
import random
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Iterable, Iterator, Sequence

from .config import AccountConfig, CooldownConfig
from .errors import AllKeysInvalid, ConfigError, NoAvailableKey


class KeyStatus(str, Enum):
    """Key 的可用性状态。"""

    HEALTHY = "healthy"      # 可用（空闲）
    INFLIGHT = "inflight"    # 在途中（已占用，请求未返回）
    COOLDOWN = "cooldown"    # 临时冷却（429 / 5xx）
    INVALID = "invalid"      # 凭据失效（401/403）


def mask_key(key: str) -> str:
    """脱敏展示，日志里永远不要出现完整 Key，但要能区分是哪一把。"""
    if not key:
        return "***"
    length = len(key)
    if length <= 6:
        return key[0] + "*" * (length - 1)
    if length <= 14:
        # 短 Key：保留首尾各 2 位，中间打码
        return f"{key[:2]}{'*' * (length - 4)}{key[-2:]}"
    return f"{key[:6]}...{key[-4:]}"


def key_id(key: str) -> str:
    """给一把 Key 生成稳定短标识（sha256 前 12 位）。

    为什么需要它：控制台只拿到**脱敏后**的 Key，而脱敏值可能撞车（两把 Key 恰好首尾
    相同）。要精确地"测试/删除某一把"，就需要一个既能唯一定位、又不泄漏原文的标识。
    """
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


# ---------------------------------------------------------------- 请求归属（用户）
#
# "谁在占用这把 Key" 是每个**请求**的信息，不属于 Key 自身状态，所以不塞进
# ApiKey 的持久字段，而是用线程局部变量传递：网关在进入 /v1/* 处理前用
# ``user_context(名称)`` 标注本次请求的调用方，KeyPool 在 acquire / release /
# 上报结果时读取它，用于在控制台显示"谁在尝试"。
#
# 为什么用线程局部而不是显式传参：acquire/release 埋在 client 的轮换重试里，
# 一路透传会让调度层耦合到网关层的鉴权概念；而网关是每请求一线程，
# 线程局部正好一一对应，且流式响应也在同一线程内迭代完成。

_user_local = threading.local()

# 进程级「正在尝试」注册表：name -> 并发请求数（引用计数）。
# 为什么需要它：上面那套线程局部只在"持有 Key"期间被 KeyPool 读到，而轮换的真实
# 时间线是「拿 Key → 撞 429 → 释放 Key → 退避几秒 → 再拿 Key」，**退避与等待可用
# Key 的阶段池里没有任何 inflight**，所以按 inflight_users 汇总出来的"正在尝试用户"
# 在控制台上几乎永远抓不到。控制台要的是"这个用户的请求还在跑"，那是**整个请求**
# 的生命周期，与是否恰好握着 Key 无关，于是用这个进程级计数器单独记一份。
# dict 保留插入序，即首次注册顺序，保证右上角用户名顺序稳定不跳。
_trying_lock = threading.Lock()
_trying: dict[str, int] = {}


def _note_trying(name: str) -> None:
    if not name:
        return
    with _trying_lock:
        _trying[name] = _trying.get(name, 0) + 1


def _done_trying(name: str) -> None:
    if not name:
        return
    with _trying_lock:
        left = _trying.get(name, 0) - 1
        if left > 0:
            _trying[name] = left
        else:
            _trying.pop(name, None)


def trying_users() -> list[str]:
    """当前正在尝试（请求尚未结束）的调用方名称，按首次出现顺序去重。"""
    with _trying_lock:
        return list(_trying)


def current_user() -> str:
    """当前线程正在处理的请求的调用方名称；未标注时返回空串。"""
    return getattr(_user_local, "name", "") or ""


@contextlib.contextmanager
def user_context(name: str) -> Iterator[str]:
    """标注当前线程的调用方名称，退出时恢复原值（支持嵌套）。

    顺带在整个请求生命周期内登记到 ``trying_users()``：进入即"开始尝试"，
    退出（含异常/断流）即"结束"，覆盖轮换退避与等 Key 的空窗期。
    """
    previous = current_user()
    _user_local.name = name or ""
    _note_trying(name or "")
    try:
        yield name or ""
    finally:
        _done_trying(name or "")
        _user_local.name = previous


@dataclass
class KeyStats:
    """单把 Key 的累计统计。"""

    requests: int = 0
    successes: int = 0
    failures: int = 0
    rate_limited: int = 0
    server_errors: int = 0
    client_errors: int = 0
    total_latency: float = 0.0

    @property
    def avg_latency(self) -> float:
        return self.total_latency / self.successes if self.successes else 0.0

    @property
    def success_rate(self) -> float:
        return self.successes / self.requests if self.requests else 1.0

    def to_dict(self) -> dict[str, float | int]:
        return {
            "requests": self.requests,
            "successes": self.successes,
            "failures": self.failures,
            "rate_limited": self.rate_limited,
            "server_errors": self.server_errors,
            "client_errors": self.client_errors,
            "success_rate": round(self.success_rate, 4),
            "avg_latency_ms": round(self.avg_latency * 1000, 1),
        }


class AccountState:
    """账号的运行时状态，聚合该账号下所有 Key 的配额与冷却联动。"""

    __slots__ = (
        "name", "rpm_limit", "rps_limit", "max_concurrency", "weight",
        "inflight", "cooldown_until", "consecutive_failures",
        "last_error", "_window", "_rps_window", "rps_until",
        "_model_cooldowns", "_model_failures", "_model_last_failure",
        "last_failure_at",
    )

    def __init__(
        self,
        name: str,
        *,
        rpm_limit: int | None = None,
        rps_limit: int | None = None,
        max_concurrency: int = 16,
        weight: float = 1.0,
    ) -> None:
        self.name = name
        self.rpm_limit = rpm_limit
        self.rps_limit = rps_limit
        self.max_concurrency = max_concurrency
        self.weight = weight
        self.inflight = 0
        self.cooldown_until = 0.0
        self.consecutive_failures = 0
        self.last_error = ""
        self._window: deque[float] = deque()
        self._rps_window: deque[float] = deque()
        self.rps_until = 0.0
        # 429 的冷却按模型隔离：一个模型 TPM 耗尽不应把同账号其它模型一起封死。
        self._model_cooldowns: dict[str, float] = {}
        self._model_failures: dict[str, int] = {}
        self._model_last_failure: dict[str, float] = {}
        self.last_failure_at = 0.0

    def _prune(self, now: float) -> None:
        cutoff = now - 60.0
        window = self._window
        while window and window[0] < cutoff:
            window.popleft()

    def rpm_blocked_until(self, now: float) -> float:
        if not self.rpm_limit:
            return 0.0
        self._prune(now)
        if len(self._window) < self.rpm_limit:
            return 0.0
        return self._window[len(self._window) - self.rpm_limit] + 60.0

    def _prune_rps(self, now: float) -> None:
        cutoff = now - 1.0
        window = self._rps_window
        while window and window[0] <= cutoff:
            window.popleft()

    def rps_blocked_until(self, now: float) -> float:
        """账号级 RPS 窗口何时腾出额度（0 表示现在就能发）。"""
        if not self.rps_limit:
            return 0.0
        self._prune_rps(now)
        if len(self._rps_window) < self.rps_limit:
            return 0.0
        return self._rps_window[len(self._rps_window) - self.rps_limit] + 1.0

    def model_cooldown_until(self, model: str, now: float) -> float:
        return self._model_cooldowns.get(model, 0.0)

    def model_failures(self, model: str) -> int:
        return self._model_failures.get(model, 0)

    def prune_model_state(self, now: float, forget_after: float) -> None:
        for model, until in list(self._model_cooldowns.items()):
            if until <= now:
                self._model_cooldowns.pop(model, None)
        for model, seen in list(self._model_last_failure.items()):
            if now - seen > forget_after:
                self._model_last_failure.pop(model, None)
                self._model_failures.pop(model, None)

    def available_at(self, now: float) -> float:
        return max(self.cooldown_until, self.rps_until, self.rpm_blocked_until(now), self.rps_blocked_until(now))

    def is_usable(self, now: float) -> bool:
        if self.inflight >= self.max_concurrency:
            return False
        return self.available_at(now) <= now


class ApiKey:
    """一把 Key 的运行时状态。"""

    __slots__ = (
        "key", "account", "rpm_limit", "rps_limit", "max_concurrency", "weight", "tags",
        "status", "cooldown_until", "pending_cooldown", "consecutive_failures",
        "inflight", "last_used", "last_error", "stats", "_window", "account_state",
        "inflight_users", "last_user", "rps_until", "_model_cooldowns",
        "_model_failures", "_model_last_failure", "last_failure_at",
    )

    def __init__(
        self,
        key: str,
        account: str,
        *,
        rpm_limit: int | None = None,
        rps_limit: int | None = None,
        max_concurrency: int = 16,
        weight: float = 1.0,
        tags: Sequence[str] = (),
        account_state: AccountState | None = None,
    ) -> None:
        self.key = key
        self.account = account
        self.rpm_limit = rpm_limit
        self.rps_limit = rps_limit
        self.max_concurrency = max_concurrency
        self.weight = weight
        self.tags = list(tags)
        self.status = KeyStatus.HEALTHY
        self.cooldown_until = 0.0
        self.pending_cooldown = 0.0  # 在途期间挂起的冷却：全部归还后才起算
        self.consecutive_failures = 0
        self.inflight = 0
        self.last_used = 0.0
        self.last_error = ""
        self.stats = KeyStats()
        self._window: deque[float] = deque()  # 最近 60s 内的发起时间
        self.rps_until = 0.0
        self._model_cooldowns: dict[str, float] = {}
        self._model_failures: dict[str, int] = {}
        self._model_last_failure: dict[str, float] = {}
        self.last_failure_at = 0.0
        self.account_state = account_state
        # 在途请求各自的调用方名称（与 inflight 一一对应，空串代表未标注/管理端）
        self.inflight_users: list[str] = []
        # 最近一次占用这把 Key 的调用方；冷却中也能看到"是谁把它打冷却的"
        self.last_user = ""

    # ------------------------------------------------------------ 内部工具

    @property
    def masked(self) -> str:
        return mask_key(self.key)

    @property
    def key_id(self) -> str:
        return key_id(self.key)

    def _prune(self, now: float) -> None:
        cutoff = now - 60.0
        window = self._window
        while window and window[0] < cutoff:
            window.popleft()

    def rpm_blocked_until(self, now: float) -> float:
        """本地 RPM 窗口何时才会腾出额度（0 表示当前就有额度）。"""
        if self.account_state is not None:
            return self.account_state.rpm_blocked_until(now)
        if not self.rpm_limit:
            return 0.0
        self._prune(now)
        if len(self._window) < self.rpm_limit:
            return 0.0
        # 需要最早的那批请求滑出窗口，才能回到 limit-1
        return self._window[len(self._window) - self.rpm_limit] + 60.0

    def rps_blocked_until(self, now: float) -> float:
        if self.account_state is not None:
            return self.account_state.rps_blocked_until(now)
        return 0.0

    def model_cooldown_until(self, model: str, now: float) -> float:
        if self.account_state is not None:
            return self.account_state.model_cooldown_until(model, now)
        return self._model_cooldowns.get(model, 0.0)

    def model_failures(self, model: str) -> int:
        if self.account_state is not None:
            return self.account_state.model_failures(model)
        return self._model_failures.get(model, 0)

    def any_model_cooldown_until(self, now: float) -> float:
        """最早到期的模型级冷却；用于不指定模型时估算 Retry-After。"""
        active = [until for until in self._model_cooldowns.values() if until > now]
        if self.account_state is not None:
            active.extend(
                until for until in self.account_state._model_cooldowns.values() if until > now
            )
        return min(active) if active else 0.0

    def available_at(self, now: float, model: str | None = None) -> float:
        """最早可能恢复可用的时刻。"""
        at = max(self.cooldown_until, self.rps_until, self.rpm_blocked_until(now), self.rps_blocked_until(now))
        if self.account_state is not None:
            at = max(at, self.account_state.available_at(now))
        if model is not None:
            at = max(at, self.model_cooldown_until(model, now))
        return at

    def is_usable(
        self,
        now: float,
        exclude: frozenset[str] = frozenset(),
        model: str | None = None,
    ) -> bool:
        if self.key in exclude:
            return False
        if self.status is KeyStatus.INVALID:
            return False
        if self.status is KeyStatus.COOLDOWN:
            # 冷却中的 Key 一律不接新请求（含"冷却被在途挂起、尚未起算"的窗口）
            return False
        if self.inflight >= self.max_concurrency:
            return False
        if self.account_state is not None and not self.account_state.is_usable(now):
            return False
        return self.available_at(now, model) <= now

    def active_model_cooldowns(self, now: float) -> dict[str, float]:
        remaining: dict[str, float] = {}
        if self.account_state is not None:
            for model, until in self.account_state._model_cooldowns.items():
                if until > now:
                    remaining[model] = round(until - now, 1)
        else:
            for model, until in self._model_cooldowns.items():
                if until > now:
                    remaining[model] = round(until - now, 1)
        return remaining

    def display_status(self, now: float) -> str:
        """控制台展示状态：模型级/RPS 限流只影响部分请求，但也要明确显示冷却中。"""
        if self.status in (KeyStatus.INVALID, KeyStatus.COOLDOWN):
            return self.status.value
        rps_until = self.rps_until
        if self.account_state is not None:
            rps_until = max(rps_until, self.account_state.rps_until)
        if rps_until > now or self.active_model_cooldowns(now):
            return KeyStatus.COOLDOWN.value
        return self.status.value

    def to_dict(self, now: float) -> dict[str, object]:
        self._prune(now)
        cooldown = max(0.0, self.cooldown_until - now)
        if self.pending_cooldown > 0:
            # 在途挂起的冷却还没起算：先把待起算的时长展示出来，避免看起来"已冷却完"
            cooldown = max(cooldown, self.pending_cooldown)
        if self.account_state is not None:
            cooldown = max(cooldown, self.account_state.cooldown_until - now)
            window_len = len(self.account_state._window)
            rpm_limit = self.account_state.rpm_limit or self.rpm_limit
            self.account_state._prune_rps(now)
            rps_len = len(self.account_state._rps_window)
            rps_limit = self.account_state.rps_limit or self.rps_limit
            rps_until = max(self.rps_until, self.account_state.rps_until)
        else:
            window_len = len(self._window)
            rpm_limit = self.rpm_limit
            rps_len = 0
            rps_limit = self.rps_limit
            rps_until = self.rps_until
        model_cooldowns = self.active_model_cooldowns(now)
        cooldown = max(cooldown, rps_until - now, max(model_cooldowns.values(), default=0.0))
        return {
            "id": self.key_id,
            "account": self.account,
            "key": self.masked,
            "status": self.display_status(now),
            "cooldown_remaining": round(max(0.0, cooldown), 1),
            "inflight": self.inflight,
            "consecutive_failures": max(self.consecutive_failures, max(self._model_failures.values(), default=0)),
            "rpm_window": f"{window_len}/{rpm_limit or '-'}",
            "rps_window": f"{rps_len}/{rps_limit or '-'}",
            "model_cooldowns": model_cooldowns,
            "last_error": self.last_error,
            "stats": self.stats.to_dict(),
            # 在途/冷却归属：前端据此在状态后追加 "(用户名)"
            "inflight_users": list(self.inflight_users),
            "last_user": self.last_user,
        }


class KeyPool:
    """多账户 / 多 Key 的调度池。线程安全。"""

    def __init__(
        self,
        accounts: Sequence[AccountConfig],
        cooldown: CooldownConfig | None = None,
        *,
        strategy: str = "adaptive",
        clock: Callable[[], float] = time.monotonic,
        rng: random.Random | None = None,
    ) -> None:
        self.cooldown = cooldown or CooldownConfig()
        self.strategy = strategy
        self._clock = clock
        self._rng = rng or random.Random()
        self._accounts: dict[str, AccountState] = {}
        self._keys: list[ApiKey] = []
        for account in accounts:
            acct_state = self._accounts.get(account.name)
            if acct_state is None:
                acct_state = AccountState(
                    account.name,
                    rpm_limit=account.rpm_limit,
                    rps_limit=account.rps_limit,
                    max_concurrency=account.max_concurrency,
                    weight=account.weight,
                )
                self._accounts[account.name] = acct_state
            for raw in account.api_keys:
                self._keys.append(
                    ApiKey(
                        raw,
                        account.name,
                        rpm_limit=account.rpm_limit,
                        rps_limit=account.rps_limit,
                        max_concurrency=account.max_concurrency,
                        weight=account.weight,
                        tags=account.tags,
                        account_state=acct_state,
                    )
                )
        if not self._keys:
            # 允许空池启动（零 Key 首启 UX）：请求会在 acquire 里拿到友好的
            # NoAvailableKey("Key 池为空，请先添加至少一把 Key")，启动不拦。
            pass
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._cursor = 0

    # ------------------------------------------------------------ 只读访问

    @property
    def keys(self) -> tuple[ApiKey, ...]:
        return tuple(self._keys)

    def __len__(self) -> int:
        return len(self._keys)

    def find_key(self, key: str) -> ApiKey | None:
        """按明文查找（大小写敏感，Key 就是这样的）。"""
        for item in self._keys:
            if item.key == key:
                return item
        return None

    def find_by_id(self, identifier: str) -> ApiKey | None:
        """按明文或 ``key_id`` 查找，方便控制台用脱敏标识操作。"""
        found = self.find_key(identifier)
        if found is not None:
            return found
        for item in self._keys:
            if item.key_id == identifier:
                return item
        return None

    # ------------------------------------------------------------ 运行时增删

    def add_key(
        self,
        key: str,
        account: str = "default",
        *,
        rpm_limit: int | None = None,
        rps_limit: int | None = None,
        max_concurrency: int = 16,
        weight: float = 1.0,
        tags: Sequence[str] = (),
    ) -> ApiKey:
        """运行中加一把 Key，立刻参与轮换。

        Raises:
            ConfigError: Key 为空或已在池中。
        """
        key = (key or "").strip()
        if not key:
            raise ConfigError("api_key 不能为空")
        with self._cond:
            if any(item.key == key for item in self._keys):
                raise ConfigError("该 Key 已在池中，无需重复添加")
            acct_name = account or "default"
            acct_state = self._accounts.get(acct_name)
            if acct_state is None:
                acct_state = AccountState(
                    acct_name,
                    rpm_limit=rpm_limit,
                    rps_limit=rps_limit,
                    max_concurrency=max_concurrency,
                    weight=weight,
                )
                self._accounts[acct_name] = acct_state
            item = ApiKey(
                key,
                acct_name,
                rpm_limit=rpm_limit,
                rps_limit=rps_limit,
                max_concurrency=max_concurrency,
                weight=weight,
                tags=tags,
                account_state=acct_state,
            )
            self._keys.append(item)
            self._cond.notify_all()
            return item

    def remove_key(self, key: str) -> ApiKey | None:
        """运行中移除一把 Key，返回被移除的对象（不存在则返回 None）。

        参数可以是 Key 明文，也可以是 ``key_id``（控制台只有脱敏值）。

        允许移除"正在处理请求"的 Key：在途请求持有的是它自己的 ``ApiKey`` 对象，
        释放时照常 ``release``，只是不再参与后续调度。所以这里不需要等它跑完。
        """
        with self._cond:
            for index, item in enumerate(self._keys):
                if item.key == key or item.key_id == key:
                    del self._keys[index]
                    if self._cursor >= len(self._keys):
                        self._cursor = 0
                    if item.account_state and not any(k.account_state is item.account_state for k in self._keys):
                        self._accounts.pop(item.account_state.name, None)
                    self._cond.notify_all()
                    return item
        return None

    # ------------------------------------------------------------ 获取 / 归还

    def acquire(
        self,
        *,
        exclude: Iterable[str] = (),
        timeout: float | None = None,
        fail_fast: float = 0.0,
        model: str = "",
    ) -> ApiKey:
        """取一把对当前模型可用、未超出 RPS 预算的 Key（已计入 inflight 与窗口）。

        Args:
            exclude: 本轮不要使用的 Key 明文集合（例如刚被判失效的）。
            timeout: 最长等待秒数；None 表示一直等到有 Key 可用。
            fail_fast: 若"最快可用时刻"仍在此秒数之外，立即失败而不是干等。
                额度耗尽场景下所有 Key 冷却 5~10 分钟，干等 120s 只会把用户的
                首字延迟拖到分钟级；快速返回 429 + Retry-After 让上层立刻改道。
            model: 目标模型。429 的 TPM/资源池冷却按模型隔离；空串代表未指定模型。

        Raises:
            AllKeysInvalid: 池内所有 Key 均已失效，等待没有意义。
            NoAvailableKey: 池为空，或等待超时仍无可用 Key。
        """
        excluded = frozenset(exclude)
        deadline = None if timeout is None else self._clock() + timeout

        with self._cond:
            while True:
                now = self._clock()
                self._refresh(now)

                if not self._keys:
                    # 空池要单独报错：走下面的 all(...) 分支会得到"全部 0 把 Key 失效"这种误导信息
                    raise NoAvailableKey("Key 池为空，请先添加至少一把 Key")

                if all(k.status is KeyStatus.INVALID for k in self._keys):
                    raise AllKeysInvalid(
                        f"全部 {len(self._keys)} 把 Key 均已被判定失效（401/403），请更换凭据"
                    )

                candidates = [k for k in self._keys if k.is_usable(now, excluded, model)]
                if candidates:
                    return self._reserve(self._pick(candidates, now, model), now)

                wait = self._next_wait(now, excluded, model)
                if fail_fast > 0 and wait > fail_fast:
                    raise NoAvailableKey(
                        f"最快 {wait:.0f}s 后才有 Key 可用（超过快速失败阈值 {fail_fast:g}s）："
                        f"{self._describe(now, excluded, model)}",
                        retry_after=wait,
                    )
                sleep_for = wait if wait > 0 else 0.05
                if deadline is not None:
                    remain = deadline - now
                    if remain <= 0:
                        raise NoAvailableKey(
                            f"等待可用 Key 超时（{timeout:g}s）：{self._describe(now, excluded, model)}",
                            retry_after=wait,
                        )
                    sleep_for = min(sleep_for, remain)
                self._cond.wait(timeout=sleep_for)

    @contextlib.contextmanager
    def lease(
        self,
        *,
        exclude: Iterable[str] = (),
        timeout: float | None = None,
        model: str = "",
    ) -> Iterator[ApiKey]:
        """``acquire`` + 自动 ``release`` 的上下文管理器。"""
        key = self.acquire(exclude=exclude, timeout=timeout, model=model)
        try:
            yield key
        finally:
            self.release(key)

    def release(self, key: ApiKey) -> None:
        """归还 Key：只减 inflight；若期间没有 report_* 改写状态，把"在途中"还原为可用。

        冷却若是在途期间判下的（见 :meth:`_mark_cooldown`），这里在全部归还后
        才开始起算完整冷却——在途中不计入冷却时间。
        """
        user = current_user()
        with self._cond:
            if key.inflight > 0:
                key.inflight -= 1
            if user and user in key.inflight_users:
                key.inflight_users.remove(user)
            elif key.inflight_users:
                # 未标注调用方（后台任务等）或已被改写：归还最老的一条，保持与 inflight 同步
                key.inflight_users.pop(0)
            if key.status is KeyStatus.INFLIGHT:
                key.status = KeyStatus.HEALTHY
            if key.inflight == 0:
                if key.status is KeyStatus.COOLDOWN and key.pending_cooldown > 0:
                    key.cooldown_until = max(key.cooldown_until, self._clock() + key.pending_cooldown)
                    key.pending_cooldown = 0.0
                else:
                    key.pending_cooldown = 0.0  # 状态已被改写（成功/失效等），挂起的冷却作废
            if key.account_state is not None and key.account_state.inflight > 0:
                key.account_state.inflight -= 1
            self._cond.notify_all()

    def _reserve(self, key: ApiKey, now: float) -> ApiKey:
        key.inflight += 1
        user = current_user()
        key.inflight_users.append(user)
        if user:
            key.last_user = user
        if key.status is KeyStatus.HEALTHY:
            key.status = KeyStatus.INFLIGHT  # 占用中 → "在途中"
        key.last_used = now
        key._window.append(now)
        key.stats.requests += 1
        if key.account_state is not None:
            key.account_state.inflight += 1
            key.account_state._window.append(now)
            key.account_state._rps_window.append(now)
        return key

    # ------------------------------------------------------------ 选择策略

    def _round_robin_pick(self, candidates: list[ApiKey]) -> ApiKey:
        size = len(self._keys)
        for offset in range(size):
            key = self._keys[(self._cursor + offset) % size]
            if any(key is c for c in candidates):
                self._cursor = (self._cursor + offset + 1) % size
                return key
        return candidates[0]

    def _pick(self, candidates: list[ApiKey], now: float, model: str) -> ApiKey:
        strategy = self.strategy
        if strategy == "adaptive":
            # 第一优先：当前模型没有连续 429 的账号；第二优先：在途最少的账号。
            # 两者相同才轮转，既避开刚撞墙的路径，又把并发摊到不同账号。
            def score(key: ApiKey) -> tuple[int, int]:
                return (key.model_failures(model), key.inflight)

            best = min(score(key) for key in candidates)
            tier = [key for key in candidates if score(key) == best]
            return self._round_robin_pick(tier)
        if strategy == "least_inflight":
            return min(candidates, key=lambda k: (k.inflight, k.last_used))
        if strategy == "least_recent":
            return min(candidates, key=lambda k: k.last_used)
        if strategy == "weighted":
            total = sum(k.weight for k in candidates)
            point = self._rng.uniform(0.0, total)
            acc = 0.0
            for key in candidates:
                acc += key.weight
                if point <= acc:
                    return key
            return candidates[-1]
        # round_robin：按池内顺序轮转，配额均摊最均匀
        return self._round_robin_pick(candidates)

    def _next_wait(
        self,
        now: float,
        excluded: frozenset[str],
        model: str | None = "",
    ) -> float:
        """还需要等多久才可能有 Key 可用（0 表示只是并发打满，等 release 通知）。"""
        soonest: float | None = None
        for key in self._keys:
            if key.key in excluded or key.status is KeyStatus.INVALID:
                continue
            if model is None:
                global_at = key.available_at(now, None)
                model_at = key.any_model_cooldown_until(now)
                moment = max(global_at, model_at) if model_at > now else global_at
            else:
                moment = key.available_at(now, model)
            if moment <= now:
                return 0.0
            soonest = moment if soonest is None else min(soonest, moment)
        return 0.0 if soonest is None else max(soonest - now, 0.0)

    def any_usable(self, model: str = "") -> bool:
        """当前是否有任何 Key 立即可用（不等待）。额度耗尽的快速失败靠它判断。"""
        with self._cond:
            now = self._clock()
            self._refresh(now)
            return any(k.is_usable(now, model=model) for k in self._keys)

    def soonest_wait(self, model: str | None = None) -> float:
        """最快还要等多久才有 Key 可用（秒）。"""
        with self._cond:
            now = self._clock()
            self._refresh(now)
            return self._next_wait(now, frozenset(), model)

    def _describe(
        self,
        now: float,
        excluded: frozenset[str] = frozenset(),
        model: str = "",
    ) -> str:
        parts = []
        for key in self._keys:
            remain = key.available_at(now, model) - now
            if key.key in excluded:
                parts.append(f"{key.masked}({key.account})=本轮跳过")
            elif key.status is KeyStatus.INVALID:
                parts.append(f"{key.masked}({key.account})=失效")
            elif remain > 0:
                parts.append(f"{key.masked}({key.account})={remain:.1f}s后可用")
            else:
                parts.append(f"{key.masked}({key.account})=并发已满")
        return "; ".join(parts)

    # ------------------------------------------------------------ 状态刷新

    def _refresh(self, now: float) -> None:
        """把冷却到期的 Key 和账号复活（调用方需持锁）。"""
        forget_after = max(60.0, self.cooldown.max, self.cooldown.tpm_max)
        for acct in self._accounts.values():
            if acct.rps_until and acct.rps_until <= now:
                acct.rps_until = 0.0
            if acct.cooldown_until and acct.cooldown_until <= now:
                acct.cooldown_until = 0.0
                acct.last_error = ""
                if now - acct.last_failure_at > forget_after:
                    acct.consecutive_failures = 0
            acct.prune_model_state(now, forget_after)
        for key in self._keys:
            if key.rps_until and key.rps_until <= now:
                key.rps_until = 0.0
            if key.cooldown_until and key.cooldown_until <= now:
                key.cooldown_until = 0.0
                key.pending_cooldown = 0.0
                key.status = KeyStatus.HEALTHY
                key.last_error = ""
                if now - key.last_failure_at > forget_after:
                    key.consecutive_failures = 0
            for model, until in list(key._model_cooldowns.items()):
                if until <= now:
                    key._model_cooldowns.pop(model, None)
            for model, seen in list(key._model_last_failure.items()):
                if now - seen > forget_after:
                    key._model_last_failure.pop(model, None)
                    key._model_failures.pop(model, None)

    # ------------------------------------------------------------ 结果上报

    def _mark_cooldown(self, key: ApiKey, delay: float, user: str | None = None) -> None:
        """把一把 Key 标记为冷却（调用方需持锁）。

        在途（inflight > 0）时只挂起冷却、不起算：等 release 全部归还后再起算
        完整 delay，避免在途占用时间被算进冷却——否则并发请求一多，
        冷却时长会被在途时间悄悄抵扣，形同虚设。

        ``user`` 是"谁把这块 Key 打到冷却的"；缺省取当前线程的调用方。
        """
        if key.inflight > 0:
            key.pending_cooldown = max(key.pending_cooldown, delay)
        else:
            key.cooldown_until = max(key.cooldown_until, self._clock() + delay)
            key.pending_cooldown = 0.0
        key.status = KeyStatus.COOLDOWN
        who = current_user() if user is None else user
        if who:
            key.last_user = who

    def report_success(
        self,
        key: ApiKey,
        latency: float | None = None,
        *,
        model: str | None = None,
    ) -> None:
        with self._cond:
            key.stats.successes += 1
            if latency is not None:
                key.stats.total_latency += latency
            key.consecutive_failures = 0
            key.cooldown_until = 0.0
            key.status = KeyStatus.HEALTHY
            key.last_error = ""
            if model is None:
                key._model_cooldowns.clear()
                key._model_failures.clear()
                key._model_last_failure.clear()
            else:
                key._model_cooldowns.pop(model, None)
                key._model_failures.pop(model, None)
                key._model_last_failure.pop(model, None)
            if key.account_state is not None:
                key.account_state.consecutive_failures = 0
                key.account_state.cooldown_until = 0.0
                key.account_state.last_error = ""
                if model is None:
                    key.account_state._model_cooldowns.clear()
                    key.account_state._model_failures.clear()
                    key.account_state._model_last_failure.clear()
                else:
                    key.account_state._model_cooldowns.pop(model, None)
                    key.account_state._model_failures.pop(model, None)
                    key.account_state._model_last_failure.pop(model, None)
                # 账号级配额已恢复：同账号兄弟 Key 的该模型状态一并清掉
                for sibling in self._keys:
                    if sibling.account_state is key.account_state and sibling is not key:
                        if model is None:
                            sibling._model_cooldowns.clear()
                            sibling._model_failures.clear()
                            sibling._model_last_failure.clear()
                        else:
                            sibling._model_cooldowns.pop(model, None)
                            sibling._model_failures.pop(model, None)
                            sibling._model_last_failure.pop(model, None)
            self._cond.notify_all()

    def report_rate_limit(
        self,
        key: ApiKey,
        retry_after: float | None = None,
        *,
        model: str = "",
        kind: str = "unknown",
    ) -> float:
        """记录一次 429，返回实际暂停秒数。

        2026-12-24 实测的三类 429：

        * ``rps``：账号级每秒请求数耗尽。只是瞬时拥塞，暂停约 1s，不连坐模型。
        * ``tpm`` / ``pool_tpm``：端点或资源池 TPM 软耗尽，可在数秒内恢复，
          且同一账号的其它模型仍可用；只冷却当前模型，连续命中再退避。
        * ``unknown``：无法识别时沿用 base/factor/max，但也只按模型隔离。
        """
        with self._cond:
            now = self._clock()
            model = model or ""
            key.stats.rate_limited += 1
            key.stats.failures += 1
            acct = key.account_state
            key.last_failure_at = now
            if kind == "rps":
                delay = max(0.0, float(self.cooldown.rps_pause))
                if retry_after and retry_after > delay:
                    delay = min(float(retry_after), max(delay * 5.0, 5.0))
                key.rps_until = max(key.rps_until, now + delay)
                key.last_error = "429 rps exhausted"
                if acct is not None:
                    acct.rps_until = max(acct.rps_until, now + delay)
                    acct.last_error = key.last_error
                    acct.last_failure_at = now
                self._cond.notify_all()
                return delay

            if kind in ("tpm", "pool_tpm"):
                base, factor, maximum = (
                    self.cooldown.tpm_base,
                    self.cooldown.tpm_factor,
                    self.cooldown.tpm_max,
                )
            else:
                base, factor, maximum = self.cooldown.base, self.cooldown.factor, self.cooldown.max

            previous = acct.model_failures(model) if acct is not None else key._model_failures.get(model, 0)
            last_seen = (
                acct._model_last_failure.get(model, 0.0)
                if acct is not None
                else key._model_last_failure.get(model, 0.0)
            )
            forget_after = max(60.0, self.cooldown.max, self.cooldown.tpm_max)
            attempts = 1 if now - last_seen > forget_after else previous + 1
            delay = min(base * (factor ** (attempts - 1)), maximum)
            if self.cooldown.jitter:
                delay += self._rng.uniform(0.0, delay * self.cooldown.jitter)
            if retry_after and retry_after > delay:
                delay = min(float(retry_after), maximum * 2.0)

            until = now + delay
            key._model_cooldowns[model] = max(key._model_cooldowns.get(model, 0.0), until)
            key._model_failures[model] = attempts
            key._model_last_failure[model] = now
            key.consecutive_failures = max(key.consecutive_failures, attempts)
            key.last_error = f"429 {kind} [{model or 'default'}] (#{attempts})"
            if acct is not None:
                acct._model_cooldowns[model] = max(acct._model_cooldowns.get(model, 0.0), until)
                acct._model_failures[model] = attempts
                acct._model_last_failure[model] = now
                acct.consecutive_failures = max(acct.consecutive_failures, attempts)
                acct.last_error = key.last_error
            self._cond.notify_all()
            return delay

    def report_server_error(self, key: ApiKey, detail: str = "") -> float:
        """记录一次 5xx / 网络超时：短冷却，不累计退避次数。"""
        with self._cond:
            key.stats.server_errors += 1
            key.stats.failures += 1
            delay = self.cooldown.server_error
            key.last_error = detail or "server/network error"
            self._mark_cooldown(key, delay)
            self._cond.notify_all()
            return delay

    def report_invalid(self, key: ApiKey, detail: str = "") -> None:
        """记录一次凭据失效（401/403）。"""
        with self._cond:
            key.stats.failures += 1
            key.status = KeyStatus.INVALID
            ttl = self.cooldown.invalid_ttl
            key.cooldown_until = self._clock() + ttl if ttl > 0 else float("inf")
            key.last_error = detail or "invalid credential"
            self._cond.notify_all()

    def report_client_error(self, key: ApiKey, detail: str = "") -> None:
        """记录一次业务错误（400/404 等）——不是 Key 的问题，只计数。"""
        with self._cond:
            key.stats.client_errors += 1
            key.stats.failures += 1
            key.last_error = detail or "client error"

    def report_model_unavailable(self, key: ApiKey, detail: str = "", *, model: str = "") -> float:
        """记录一次"模型不在套餐 / 套餐额度耗尽"，返回冷却秒数。

        不是凭据失效，不能标 INVALID；但立刻重试同一模型必然再失败。冷却只
        作用于“账号 + 当前模型”，同账号其它模型仍可正常调度。
        """
        with self._cond:
            now = self._clock()
            model = model or ""
            key.stats.client_errors += 1
            key.stats.failures += 1
            key.last_error = detail or "model unavailable in plan"
            delay = max(0.0, self.cooldown.model_unavailable)
            if delay <= 0:
                return 0.0
            until = now + delay
            key._model_cooldowns[model] = max(key._model_cooldowns.get(model, 0.0), until)
            if key.account_state is not None:
                key.account_state._model_cooldowns[model] = max(
                    key.account_state._model_cooldowns.get(model, 0.0), until
                )
                key.account_state.last_error = key.last_error
            self._cond.notify_all()
            return delay

    def revive_invalid(self, detail_hints: Iterable[str] = ()) -> int:
        """复活被判失效的 Key（清冷却、清连续失败）。

        为什么需要它：旧版把"模型不在套餐"误判成凭据失效，导致 6 把好 Key 全部
        INVALID、池子瘫痪；即使切回可用模型，Key 依然是 INVALID，只能等 invalid_ttl
        或重启。切换模型时调用本方法，让被误判的 Key 立刻恢复参与轮换。

        Args:
            detail_hints: 只复活 ``last_error`` 里包含这些关键词的失效 Key；
                为空则复活全部。用于"只洗掉被模型错误误判的 Key，真失效的照旧"。

        Returns:
            复活的数量。
        """
        hints = tuple(detail_hints)
        with self._cond:
            revived = 0
            for key in self._keys:
                if key.status is not KeyStatus.INVALID:
                    continue
                if hints and not any(h in (key.last_error or "").lower() for h in hints):
                    continue
                key.status = KeyStatus.HEALTHY
                key.cooldown_until = 0.0
                key.consecutive_failures = 0
                key._model_cooldowns.clear()
                key._model_failures.clear()
                key._model_last_failure.clear()
                key.last_error = ""
                revived += 1
            if revived:
                self._cond.notify_all()
            return revived

    # ------------------------------------------------------------ 快照

    def snapshot(self) -> list[dict[str, object]]:
        now = self._clock()
        with self._cond:
            self._refresh(now)
            return [k.to_dict(now) for k in self._keys]

    def summary(self) -> dict[str, Any]:
        now = self._clock()
        with self._cond:
            self._refresh(now)
            total = len(self._keys)
            invalid = sum(1 for k in self._keys if k.status is KeyStatus.INVALID)
            cooling = sum(
                1 for k in self._keys
                if k.status is not KeyStatus.INVALID and k.display_status(now) == KeyStatus.COOLDOWN.value
            )
            # 在途 Key 仍是健康的：只是正被占用。模型级/RPS 冷却会计入 cooling。
            healthy = total - invalid - cooling
            inflight = sum(1 for k in self._keys if k.status is KeyStatus.INFLIGHT)
            # 正在尝试的用户数：所有在途请求的调用方并集（同一用户占多把只算一次）。
            # 只给数量、不给名字：summary 会原样出现在无需鉴权的 /healthz 上，
            # 具体用户名走 snapshot 里的 inflight_users（控制台接口需管理 Token）。
            active = {u for k in self._keys for u in k.inflight_users if u}
            return {
                "total": total,
                "healthy": healthy,
                "cooldown": cooling,
                "invalid": invalid,
                "inflight": sum(k.inflight for k in self._keys),
                "status_inflight": inflight,
                "active_users": len(active),
                # 正在尝试的用户数（请求还在跑，含退避/等 Key 阶段）。
                # 同样只给数量：summary 会出现在无需鉴权的 /healthz 与 /stats 上。
                "trying_users": len(trying_users()),
            }
