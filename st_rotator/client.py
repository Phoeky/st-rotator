"""轮换客户端：在 Key 池之上封装 OpenAI 兼容 HTTP 调用。

关键设计
--------
* **429 先分型再路由**。2026-12-24 复测：鉴权失败已统一返回 401；429 则分为
  账号级 RPS 瞬时耗尽、端点 TPM、资源池 TPM。RPS 只短暂停，TPM 按模型隔离，
  不再用同一条长冷却把所有 429 和所有模型一起封死。
* **重试换 Key，退避不叠加**。每次重试都从池里取当前最优 Key（被限流的自然被跳过），
  同时在客户端侧叠加一层短退避，防止把池里的 Key 一起打爆。
* **流式不重复输出**。流式响应一旦开始吐字就视为成功，中断时直接抛错而不是重试。
"""

from __future__ import annotations

import json
import random
import re
import threading
import time
from dataclasses import dataclass, replace
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Iterator, Mapping, Sequence

from .config import (
    BACKOFF_MODES,
    DEFAULT_IMAGE_TIMEOUT,
    AccountConfig,
    Config,
    ModelFilterConfig,
    RateControlConfig,
    STRATEGIES,
    next_account_name,
)
from .errors import (
    AllKeysInvalid,
    ApiError,
    ConfigError,
    NoAvailableKey,
    RotationExhausted,
    RotatorError,
    StreamInterrupted,
)
from .keypool import ApiKey, KeyPool, mask_key
from .limiter import AdaptiveRateLimiter, RateLimiter
from .model_policy import apply_chat_model_policy
import http.client
from .transport import HttpClient, NetworkError, Response, StreamResponse

# 值得换个 Key 重试的状态码
RETRYABLE_STATUS = frozenset({408, 409, 425, 429, 500, 502, 503, 504, 522, 524})
# 凭据类错误
AUTH_STATUS = frozenset({401, 403})
# 403 响应体里出现这些词才判为凭据失效；429 已不再做鉴权猜测（实测无效 Key 返回 401）
AUTH_HINTS = (
    "invalid api key", "invalid_api_key", "invalid apikey", "api key is invalid",
    "unauthorized", "authentication failed", "authentication_error",
    "invalid token", "token expired", "no permission", "permission denied",
    "account disabled", "account suspended", "arrears", "欠费", "鉴权失败", "密钥无效", "无权限",
)
# 响应体里出现这些词，说明是"请求的模型不在当前 Key 的套餐/token plan 里"，
# 而不是凭据失效。这类错误**不能把 Key 标记失效**：
# - 换 Key 也没用（同池子的套餐通常一致，白打 N 次 401/403）
# - 更致命的是误判会毒化整个池子——日志里 6 把好 Key 全部 [失效]、网关瘫痪，
#   而且切回可用模型后 Key 仍是 INVALID，只能等 invalid_ttl 或重启（这就是
#   "切换回可用 model 不能恢复"的根因）。
MODEL_UNAVAILABLE_HINTS = (
    "model is not available in the current token plan",
    "model is not available",
    "model not available",
    "model not found",
    "model does not exist",
    "no such model",
    "unknown model",
    "model not supported",
    "model is not in",
    "model not in",
    "token plan",
    "模型不存在",
    "模型不可用",
    "模型未开通",
    "模型无权限",
)

_RETRY_AFTER_BODY = re.compile(r'"retry_?after"?\s*[:=]\s*"?(\d+(?:\.\d+)?)', re.I)
_RETRY_AFTER_CN = re.compile(r"(\d+(?:\.\d+)?)\s*(?:秒|s)\s*(?:后|之后)", re.I)


@dataclass(frozen=True)
class RateLimitInfo:
    """429 响应的细分类型。"""

    kind: str  # rps | tpm | pool_tpm | unknown
    message: str = ""
    code: str = ""


def is_image_path(path: str) -> bool:
    """判断上游相对路径是否属于图像接口（images / images/*）。"""
    clean = (path or "").split("?", 1)[0].strip("/")
    return clean == "images" or clean.startswith("images/")


class PassthroughStream:
    """透传流式响应包装：在流读取完成或关闭时释放 Key 池并发占位与底层连接。"""

    def __init__(
        self,
        response: Response | StreamResponse,
        *,
        on_close: Callable[[], None],
    ) -> None:
        self.status = response.status
        self.headers = response.headers
        self._response = response
        self._on_close = on_close
        self._closed = False

    def iter_chunks(self, chunk_size: int = 8192) -> Iterator[bytes]:
        try:
            yield from self._response.iter_chunks(chunk_size)
        finally:
            self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._response.close()
        finally:
            self._on_close()

    def __enter__(self) -> "PassthroughStream":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

def safe_text(response: Response | StreamResponse) -> str:
    """安全读取响应体文本（流式响应会顺带读完并归还连接）。"""
    try:
        return response.text
    except Exception:  # pragma: no cover - 极端编码/连接问题
        return ""


def parse_retry_after(response: Response | StreamResponse, body: str = "") -> float | None:
    """从响应头 / 响应体里解析服务端建议的等待秒数。"""
    raw = (
        response.headers.get("retry-after")
        or response.headers.get("x-ratelimit-reset-requests")
        or response.headers.get("x-ratelimit-reset")
    )
    if raw:
        try:
            return max(0.0, float(raw))
        except ValueError:
            try:
                delta = parsedate_to_datetime(raw).timestamp() - time.time()
                return max(0.0, delta)
            except Exception:
                pass
    for pattern in (_RETRY_AFTER_BODY, _RETRY_AFTER_CN):
        match = pattern.search(body or "")
        if match:
            try:
                return max(0.0, float(match.group(1)))
            except ValueError:
                pass
    return None


def classify_rate_limit(response: Response | StreamResponse, body: str) -> RateLimitInfo:
    """把 429 细分为 rps / tpm / pool_tpm / unknown。

    2026-12-24 对商汤实测到的原文：

    * ``{"error":{"message":"rps exhausted","type":"quota_exceeded_error","code":"8"}}``
    * ``{"error":{"message":"resource pool instance tpm exhausted","type":"quota_exceeded_error","code":"8"}}``
    * ``{"error":{"message":"inference exceeds tpm/rpm limit","type":"rate_limit_error",
      "code":"RateLimitExceeded.EndpointTPMExceeded"}}``
    """
    message = ""
    code = ""
    try:
        data = json.loads(body or "{}")
    except (json.JSONDecodeError, TypeError):
        data = None
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            message = str(err.get("message") or "")
            code = str(err.get("code") or "")
        elif isinstance(err, str):
            message = err
        if not message:
            message = str(data.get("message") or "")
    if not message:
        message = extract_error(body)
    lowered = f"{message} {code}".lower()
    if "rps" in lowered and ("exhaust" in lowered or "limit" in lowered or "rate" in lowered):
        kind = "rps"
    elif "resource pool" in lowered or "pool instance" in lowered:
        kind = "pool_tpm"
    elif "endpointtpmexceeded" in lowered or "tpm/rpm" in lowered or "tpm" in lowered:
        kind = "tpm"
    elif "endpointrpmexceeded" in lowered or "rpm" in lowered:
        kind = "tpm"
    else:
        kind = "unknown"
    return RateLimitInfo(kind=kind, message=message[:300], code=code[:120])


def classify(response: Response | StreamResponse, body: str) -> tuple[str, float | None]:
    """把响应归类为 ok / retry / invalid / fatal / model。

    Returns:
        (动作, 服务端建议等待秒数)
    """
    status = response.status
    if status < 400:
        return "ok", None
    lowered = (body or "").lower()
    if any(hint in lowered for hint in MODEL_UNAVAILABLE_HINTS):
        # 请求的模型不在当前 Key 的套餐里：Key 本身是好的。
        # 不能标记失效——否则一把好 Key 被误判 INVALID，切回可用模型也恢复不了。
        # 归为 "model"：换下一把 Key 试试（不同账号套餐可能不同），
        # 全部不行再透传上游错误（见 _post_with_rotation 的 model 分支）。
        return "model", None
    if status in AUTH_STATUS:
        # 403 有歧义：商汤既用它表示「凭据失效」，也用它表示「这个模型/端点不在
        # 当前套餐里」。一律判失效会把一池好 Key 全打成 INVALID（实测：对
        # /messages 端点用 x-api-key 时，全部 7 把 Key 被误判失效，只能等
        # invalid_ttl 或重启才能恢复）。所以只有错误体明确指向凭据/鉴权时才算失效，
        # 否则按「模型不可用」换下一把 Key 试。
        if status == 403 and not any(hint in lowered for hint in AUTH_HINTS):
            return "model", None
        return "invalid", None
    if status == 429:
        return "retry", parse_retry_after(response, body)
    if status in RETRYABLE_STATUS:
        return "retry", parse_retry_after(response, body)
    return "fatal", None


def extract_error(body: str) -> str:
    """从响应体里抽出可读的错误信息。"""
    try:
        data = json.loads(body)
    except (json.JSONDecodeError, TypeError):
        return (body or "")[:300]
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            return str(err.get("message") or err.get("msg") or err)[:300]
        if isinstance(err, str):
            return err[:300]
        for field in ("message", "msg", "error_msg", "detail"):
            if data.get(field):
                return str(data[field])[:300]
    return (body or "")[:300]


_extract_error = extract_error  # 兼容旧名字


def _parse_model_list(payload: Any) -> list[dict[str, Any]]:
    """把 ``/models`` 的返回规整成 UI 好用的结构。

    兼容两种形态：``{"data": [{"id": ...}]}``（OpenAI 风格，商汤走这个）和
    ``{"data": ["model-name", ...]}``（部分网关只给字符串数组）。
    """
    if not isinstance(payload, dict):
        return []
    raw = payload.get("data")
    if not isinstance(raw, list):
        return []
    models: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, str):
            models.append({"id": item})
            continue
        if not isinstance(item, dict):
            continue
        model_id = item.get("id") or item.get("name")
        if not model_id:
            continue
        models.append({
            "id": str(model_id),
            "name": str(item.get("name") or model_id),
            "context_length": item.get("context_length"),
            "max_output_length": item.get("max_output_length"),
            "input_modalities": item.get("input_modalities") or [],
            "output_modalities": item.get("output_modalities") or [],
            "features": item.get("supported_features") or [],
            "description": str(item.get("description") or "")[:400],
        })
    models.sort(key=lambda m: m["id"])
    return models


class StRotator:
    """带多 Key 轮换与限流自愈的 OpenAI 兼容客户端。

    用法::

        rotator = StRotator(Config.from_file("config.json"))
        resp = rotator.chat([{"role": "user", "content": "你好"}])
        print(resp["choices"][0]["message"]["content"])
    """

    def __init__(
        self,
        config: Config,
        *,
        pool: KeyPool | None = None,
        client: HttpClient | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
        logger: Callable[[str], None] | None = None,
    ) -> None:
        self.config = config
        self.pool = pool or KeyPool(
            config.accounts, config.cooldown, strategy=config.strategy, clock=clock
        )
        self.limiter = self._build_limiter(config, clock, sleeper)
        self._clock = clock
        self._sleep = sleeper
        self._rng = random.Random()
        self._log = logger or (lambda _msg: None)
        self._owns_client = client is None
        self._client = client or HttpClient(
            config.base_url,
            timeout=config.timeout,
            connect_timeout=config.connect_timeout,
            headers={
                "Content-Type": "application/json",
                "User-Agent": "st-rotator/1.0",
                **config.extra_headers,
            },
            max_connections=config.max_connections,
            max_keepalive=config.max_keepalive,
        )
        # 模型清单缓存：UI 的模型选择器用，避免每刷一次页面就打一次上游
        self._models_lock = threading.Lock()
        self._models_cache: list[dict[str, Any]] = []
        self._models_fetched_at = 0.0
        self._models_error = ""
        # 真正打到上游的请求次数（含重试）。和"客户端请求数"不是一回事：
        # 一个客户端请求可能因为 429 变成好几次上游尝试，这个比值就是轮换的成本。
        self._attempts_lock = threading.Lock()
        self._upstream_attempts = 0

    # ------------------------------------------------------------ 生命周期（内存）

    # ------------------------------------------------------------ 生命周期

    @staticmethod
    def _build_limiter(
        config: Config,
        clock: Callable[[], float],
        sleeper: Callable[[float], None],
    ) -> RateLimiter | AdaptiveRateLimiter:
        """按 rate_control.mode 选择限速器。"""
        rc = config.rate_control
        burst = max(1.0, float(len(config.accounts) if config.accounts else 1))
        if rc.mode == "adaptive":
            return AdaptiveRateLimiter(
                rc.qps,
                burst=burst,
                min_rate=rc.min_qps,
                max_rate=rc.max_qps,
                decrease=rc.decrease,
                increase_step=rc.increase_step,
                recovery_seconds=rc.recovery_seconds,
                clock=clock,
                sleeper=sleeper,
            )
        if rc.mode == "fixed":
            return RateLimiter(rc.qps, burst=burst, clock=clock, sleeper=sleeper)
        return RateLimiter(0.0, burst=burst, clock=clock, sleeper=sleeper)  # off

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "StRotator":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # ------------------------------------------------------------ 对外接口

    def chat(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        model: str | None = None,
        attempts: int | None = None,
        headers: Mapping[str, str] | None = None,
        **params: Any,
    ) -> dict[str, Any]:
        """非流式对话补全，自动轮换 Key 直到成功。"""
        payload = self._build_payload(messages, model, params)
        return self._post_with_rotation("chat/completions", payload, attempts=attempts, headers=headers)

    def chat_stream(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        model: str | None = None,
        attempts: int | None = None,
        headers: Mapping[str, str] | None = None,
        **params: Any,
    ) -> Iterator[str]:
        """流式对话补全，逐段 yield 文本增量（适合直接打印给人看）。"""
        payload = self._build_payload(messages, model, params)
        payload["stream"] = True
        yield from self._stream_with_rotation("chat/completions", payload, attempts=attempts, headers=headers)

    def chat_stream_raw(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        model: str | None = None,
        attempts: int | None = None,
        headers: Mapping[str, str] | None = None,
        **params: Any,
    ) -> Iterator[dict[str, Any]]:
        """流式对话补全，逐块透传**原始 chunk**。

        与 ``chat_stream`` 的区别：这里不做文本抽取，``tool_calls`` / ``finish_reason`` /
        ``usage`` 等字段原样保留。**做 OpenAI 兼容网关必须用这个**，否则 Agent 的工具
        调用会被吃掉。
        """
        payload = self._build_payload(messages, model, params)
        payload["stream"] = True
        yield from self._stream_with_rotation("chat/completions", payload, attempts=attempts, raw=True, headers=headers)

    # ------------------------------------------------------------ Anthropic 端点

    def anthropic_message(
        self,
        payload: Mapping[str, Any],
        *,
        attempts: int | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        """非流式 Anthropic Messages（``POST /v1/messages``），自动轮换 Key。

        与 :meth:`chat` 的区别：请求体**原样透传**（不做 OpenAI 字段拼装），
        因为 Anthropic 的 ``messages`` / ``system`` / ``tools`` 语义与 OpenAI 不同，
        任何"翻译"都可能改变语义。清洗只做「上游必 400」的那几处等价改写，
        见 :mod:`st_rotator.anthropic`。
        """
        return self._post_with_rotation(
            "messages",
            dict(payload),
            attempts=attempts,
            headers=headers,
            auth_scheme="api-key",
        )

    def anthropic_message_stream(
        self,
        payload: Mapping[str, Any],
        *,
        attempts: int | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> Iterator[dict[str, Any]]:
        """流式 Anthropic Messages，逐条透传**原始 SSE 事件**。

        Anthropic 的 SSE 是「带 event 名 + data JSON」的具名事件
        （``message_start`` / ``content_block_delta`` / …），与 OpenAI 的
        ``data: {...}`` 单行格式不同，所以这里按 dict 逐块透传：
        ``{"type": <event名>, ...解析后的 data...}``，由上层原样写回客户端。
        """
        body = dict(payload)
        body["stream"] = True
        yield from self._stream_with_rotation(
            "messages",
            body,
            attempts=attempts,
            raw=True,
            headers=headers,
            auth_scheme="api-key",
        )

    def embeddings(
        self, inputs: Any, *, model: str, attempts: int | None = None, **params: Any
    ) -> dict[str, Any]:
        payload = {"model": model, "input": inputs, **params}
        return self._post_with_rotation("embeddings", payload, attempts=attempts)

    def effective_timeout(self, path: str, timeout: float | None = None) -> float:
        """计算某条上游路径的实际单次请求读超时（秒）。

        图像接口（``images`` / ``images/*``）默认至少使用 180 秒（可由 ``image_timeout`` 覆盖），
        避免高分辨率生图 / 图生图被对话默认的 60 秒超时误杀。
        """
        if timeout is not None:
            return float(timeout)
        if is_image_path(path):
            if self.config.image_timeout is not None:
                return float(self.config.image_timeout)
            return max(float(self.config.timeout), DEFAULT_IMAGE_TIMEOUT)
        return float(self.config.timeout)

    def request(
        self,
        path: str,
        *,
        method: str = "POST",
        json_body: Mapping[str, Any] | None = None,
        attempts: int | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        """通用轮换请求（返回解析后的 JSON），方便接未封装的端点。"""
        return self._post_with_rotation(
            path, dict(json_body) if json_body is not None else None, attempts=attempts, method=method, headers=headers
        )

    def request_raw(
        self,
        path: str,
        *,
        method: str = "POST",
        raw_body: bytes | None = None,
        json_body: Mapping[str, Any] | None = None,
        attempts: int | None = None,
        headers: Mapping[str, str] | None = None,
        auth_scheme: str = "bearer",
        timeout: float | None = None,
        allow_stream: bool = True,
    ) -> Response | PassthroughStream:
        """原样字节透传轮换请求：兼容生图 JSON、multipart/form-data、二进制与 SSE 响应。"""
        return self._request_raw_with_rotation(
            path,
            method=method,
            raw_body=raw_body,
            json_body=dict(json_body) if json_body is not None else None,
            attempts=attempts,
            headers=headers,
            auth_scheme=auth_scheme,
            timeout=timeout,
            allow_stream=allow_stream,
        )

    def models(self) -> dict[str, Any]:
        return self._post_with_rotation("models", None, method="GET")

    def verify_key(self, key: ApiKey) -> tuple[bool, str]:
        """单独校验一把 Key（用于 ``check`` 命令），不走池调度。

        只回答"能不能用"；分不清"Key 坏了"和"暂时被限流"的场景请用 ``probe_key``。
        """
        verdict, detail = self.probe_key(key.key)
        return verdict != "invalid", detail

    def probe_key(self, key: str) -> tuple[str, str]:
        """探测一把裸 Key，返回 ``(verdict, detail)``。

        ``verdict`` 有三种，这个区分很关键：

        * ``"ok"``      —— 凭据有效。
        * ``"invalid"`` —— 401/403，凭据确实坏了，应该拒收。
        * ``"unknown"`` —— 429 / 5xx / 网络错误。**不能据此判定 Key 有问题**：
          限流恰恰说明凭据是有效的，只是当下没额度。批量导入 Key 时如果把 429 当成
          失效，会把好 Key 一起拒掉。
        """
        headers = {"Authorization": f"Bearer {key}"}
        try:
            response = self._client.get("models", headers=headers)
            status = response.status
            if status < 400:
                return "ok", "ok"
            detail = f"{status} {extract_error(safe_text(response))}"
            if status in AUTH_STATUS:
                lowered = (safe_text(response) or "").lower()
                if any(hint in lowered for hint in MODEL_UNAVAILABLE_HINTS):
                    # 探测用的是默认模型；模型不在套餐不等于 Key 失效
                    return "unknown", f"默认模型不可用（{detail}）"
                return "invalid", detail
            if status in RETRYABLE_STATUS:
                return "unknown", detail
            if status in (404, 405):
                # 网关不支持 /models，退回最小对话探测
                probe = self._client.post(
                    "chat/completions",
                    headers=headers,
                    json_body={
                        "model": self.config.default_model,
                        "messages": [{"role": "user", "content": "ping"}],
                        "max_tokens": 1,
                        "stream": False,
                    },
                )
                if probe.status < 400:
                    return "ok", "ok"
                probe_detail = f"{probe.status} {extract_error(safe_text(probe))}"
                if probe.status in AUTH_STATUS:
                    lowered = (safe_text(probe) or "").lower()
                    if any(hint in lowered for hint in MODEL_UNAVAILABLE_HINTS):
                        return "unknown", f"默认模型不可用（{probe_detail}）"
                    return "invalid", probe_detail
                if probe.status in RETRYABLE_STATUS:
                    return "unknown", probe_detail
                return "invalid", probe_detail
            return "invalid", detail
        except NetworkError as exc:
            return "unknown", f"网络错误: {exc}"

    def status(self) -> dict[str, Any]:
        """运行状态快照，便于接入监控。"""
        return {
            "summary": self.pool.summary(),
            "keys": self.pool.snapshot(),
            "rate_control": self.limiter.stats(),
            "upstream_attempts": self.upstream_attempts,
        }

    @property
    def upstream_attempts(self) -> int:
        """累计打到上游的请求次数（含重试）。"""
        with self._attempts_lock:
            return self._upstream_attempts

    def _note_upstream_attempt(self) -> None:
        with self._attempts_lock:
            self._upstream_attempts += 1

    # ------------------------------------------------------------ 运行时控制
    #
    # 下面这些方法给控制台（UI）用：不改进程、不重启网关就能调整运行参数。
    # 注意它们只改**内存中的 Config**，落盘由 UI 层的 ConfigStore 负责。

    def add_key(
        self,
        key: str,
        *,
        account: str | None = None,
        rpm_limit: int | None = None,
        rps_limit: int | None = None,
        max_concurrency: int = 16,
        weight: float = 1.0,
    ) -> ApiKey:
        """运行中加一把 Key，立刻参与轮换。"""
        acct_name = account or next_account_name(a.name for a in self.config.accounts)
        item = self.pool.add_key(
            key,
            acct_name,
            rpm_limit=rpm_limit,
            rps_limit=rps_limit,
            max_concurrency=max_concurrency,
            weight=weight,
        )
        # 同步更新 self.config.accounts，避免配置状态脱节
        found = False
        for acct_cfg in self.config.accounts:
            if acct_cfg.name == acct_name:
                if key not in acct_cfg.api_keys:
                    acct_cfg.api_keys.append(key)
                found = True
                break
        if not found:
            self.config.accounts.append(
                AccountConfig(
                    name=acct_name,
                    api_keys=[key],
                    rpm_limit=rpm_limit,
                    rps_limit=rps_limit,
                    max_concurrency=max_concurrency,
                    weight=weight,
                )
            )
        return item

    def remove_key(self, key: str) -> bool:
        """运行中移除一把 Key；返回是否真的移除了。"""
        removed = self.pool.remove_key(key)
        if removed is not None:
            # 同步更新 self.config.accounts
            for acct_cfg in list(self.config.accounts):
                if removed.key in acct_cfg.api_keys:
                    acct_cfg.api_keys.remove(removed.key)
                if not acct_cfg.api_keys:
                    self.config.accounts.remove(acct_cfg)
            return True
        return False

    def set_default_model(self, model: str) -> str:
        """切换默认模型。下一次请求即生效（``_build_payload`` 每次现读配置）。

        切换模型时顺带把被误判失效的 Key 全部复活：旧版会把"模型不在套餐"
        错当成凭据失效，导致切回可用模型后 Key 依然是 INVALID、池子瘫痪。
        现在切换模型就是一次"重新验证"的机会，让好 Key 立刻恢复参与轮换。
        """
        model = (model or "").strip()
        if not model:
            raise ConfigError("模型名不能为空")
        # 只复活被"模型不在套餐"误判失效的 Key；真失效（401/403 凭据问题）的不碰，
        # 避免复活后又白打一次请求。
        revived = self.pool.revive_invalid(MODEL_UNAVAILABLE_HINTS)
        self.config.default_model = model
        if revived:
            self._log(f"[配置] 默认模型切换为 {model}，已复活 {revived} 把被误判失效的 Key")
        else:
            self._log(f"[配置] 默认模型切换为 {model}")
        return model

    def set_strategy(self, strategy: str) -> str:
        """切换调度策略（round_robin / least_inflight / least_recent / weighted）。"""
        if strategy not in STRATEGIES:
            raise ConfigError(f"strategy 必须是 {STRATEGIES} 之一，当前为 {strategy!r}")
        self.config.strategy = strategy
        self.pool.strategy = strategy
        self._log(f"[配置] 调度策略切换为 {strategy}")
        return strategy

    def set_backoff(self, *, mode: str | None = None, fixed_seconds: float | None = None) -> dict[str, Any]:
        """切换重试退避模式（exponential / fixed）或固定模式下的秒数。

        改完立即生效：下一次重试就按新策略等待，不需要重启。
        """
        if mode is not None:
            if mode not in BACKOFF_MODES:
                raise ConfigError(f"backoff_mode 必须是 {BACKOFF_MODES} 之一，当前为 {mode!r}")
            self.config.backoff_mode = mode
        if fixed_seconds is not None:
            if fixed_seconds < 0:
                raise ConfigError("fixed_backoff 不能为负")
            self.config.fixed_backoff = fixed_seconds
        self._log(
            f"[配置] 退避模式={self.config.backoff_mode}"
            + (f"（固定 {self.config.fixed_backoff:g}s）" if self.config.backoff_mode == "fixed" else
               f"（{self.config.retry_backoff:g}s 起、{self.config.max_retry_backoff:g}s 封顶）")
        )
        return {"mode": self.config.backoff_mode, "fixed_seconds": self.config.fixed_backoff}

    def set_rate_control(self, **changes: Any) -> dict[str, Any]:
        """调整主动限速参数，并按新模式重建限速器。

        可改字段：``mode`` / ``qps`` / ``min_qps`` / ``max_qps`` / ``decrease`` /
        ``increase_step`` / ``recovery_seconds``。只传要改的字段。

        重建会**丢掉 AIMD 已经收敛到的速率**（回到 ``qps`` 起点）。这是刻意的：
        用户改了参数，就应该从新起点重新探测。
        """
        unknown = set(changes) - set(RateControlConfig.__dataclass_fields__)
        if unknown:
            raise ConfigError(f"未知的限速参数: {sorted(unknown)}")
        cleaned = {k: v for k, v in changes.items() if v is not None}
        if not cleaned:
            return self.limiter.stats()
        # 先构造新对象做校验，校验通过再赋值——避免把配置改坏后无法回滚
        updated = replace(self.config.rate_control, **cleaned)
        self.config.rate_control = updated
        self.limiter = self._build_limiter(self.config, self._clock, self._sleep)
        self._log(
            f"[配置] 限速重建: mode={updated.mode} qps={updated.qps} "
            f"区间={updated.min_qps}~{updated.max_qps}"
        )
        return self.limiter.stats()

    def model_filter(self) -> Any:
        """当前的模型可用过滤器（``config.model_filter``；老配置对象可能没有该字段）。"""
        return getattr(self.config, "model_filter", None)

    def is_model_allowed(self, model_id: str) -> bool:
        """模型是否允许使用：白名单为空 → 全部放行（可用模型过滤）。"""
        flt = self.model_filter()
        return flt is None or flt.is_available(model_id)

    def model_block_reason(self, model_id: str | None) -> str | None:
        """供路由层拦截：模型不在可用白名单时返回拒绝原因，放行返回 ``None``。

        ``available`` 白名单是**真拦截**：点名未列出模型（或未点名但默认模型
        不在白名单内的请求直接给出可读的拒绝文案，由网关返回 400。
        """
        flt = self.model_filter()
        if flt is None or not flt.available:
            return None
        effective = (model_id or "").strip() or self.config.default_model
        if not effective:
            return "未指定模型，且未配置默认模型"
        if flt.is_available(effective):
            return None
        allowed = "、".join(flt.available)
        return (
            f"模型 {effective!r} 不在可用模型白名单内（仅允许：{allowed}）。"
            "请在控制台「运行参数」配置可用模型，或改用白名单内的模型。"
        )

    def set_model_filter(self, available: Sequence[str]) -> None:
        """更新可用模型白名单（控制台「可用模型」配置）。

        空白名单 = 全部模型可用。配置后不仅 ``/v1/models`` 与控制台模型选择器
        只列出白名单内的模型，路由层也会真实拦截名单外模型的请求（400）；
        老配置对象（无 ``model_filter`` 字段）直接补一个过滤对象挂上去。
        """
        cleaned: list[str] = []
        for name in available:
            name = (name or "").strip()
            if name and name not in cleaned:
                cleaned.append(name)
        flt = self.model_filter()
        if flt is None:
            self.config.model_filter = ModelFilterConfig(available=cleaned)
        else:
            flt.available = cleaned

    def filter_models_payload(self, payload: Any) -> Any:
        """过滤模型清单并应用已验证的窗口纠偏，其余字段原样保留。

        用于网关把 ``/v1/models`` 透传给上层应用时保持与控制台一致——
        白名单外的模型不该出现在任何一份清单里。
        """
        if not isinstance(payload, dict):
            return payload
        data = payload.get("data")
        if not isinstance(data, list):
            return payload
        kept: list[Any] = []
        for item in data:
            if isinstance(item, dict):
                model_id = item.get("id") or item.get("name")
            elif isinstance(item, str):
                model_id = item
            else:
                kept.append(item)
                continue
            if not self.is_model_allowed(str(model_id or "")):
                continue
            kept.append(item)
        if kept == data:
            return payload
        filtered = dict(payload)
        filtered["data"] = kept
        return filtered

    def available_models(self, *, refresh: bool = False, ttl: float = 300.0) -> dict[str, Any]:
        """取上游模型清单（带缓存 + 按配置过滤），供 UI 的模型选择器使用。

        过滤在**返回时**做（而不是抓取时），所以改配置后不必等缓存过期即可生效。

        这里**故意吞掉所有异常**：模型清单是锦上添花的东西，而上游连不上/限流时，
        恰恰是用户最需要打开控制台排查的时刻。如果让网络错误冒出去，整个状态接口会
        502，界面直接白屏——那就本末倒置了。失败信息记在返回值的 ``error`` 里，
        由界面负责显示。

        Returns:
            ``{"models": [...], "fetched_at": 时间戳, "cached": bool,
            "error": str, "restricted": bool, "blocked": [被白名单拦截的模型名...]}``
        """
        with self._models_lock:
            # fresh 以「至少拉过一次」的时间戳判断，而不是 cache 真值：失败时 cache 恒为空
            # （falsy），用真值会让每次轮询都重拉重记，零 Key/上游不可达时警告刷屏。
            fresh = (
                self._models_fetched_at > 0.0
                and (time.monotonic() - self._models_fetched_at) < ttl
            )
            if fresh and not refresh:
                return self._models_result(cached=True)
            try:
                payload = self.models()
                self._models_cache = _parse_model_list(payload)
                self._models_error = ""
            except Exception as exc:  # noqa: BLE001 - 清单拉取失败绝不能影响主流程
                # 故意宽catch。上游不可达时 _post_with_rotation 会把 NetworkError 包装成
                # RotationExhausted 抛出，但真实环境里还可能冒出别的类型（JSON 解析异常、
                # 上游返回结构变化导致的 KeyError…）。模型清单只是锦上添花，
                # 绝不能让它把状态接口带崩——上游出故障时用户正需要打开控制台排查。
                self._models_error = f"{type(exc).__name__}: {exc}"
                self._log(f"[警告] 拉取模型清单失败: {self._models_error}")
            self._models_fetched_at = time.monotonic()
            return self._models_result(cached=False)

    def _models_result(self, *, cached: bool) -> dict[str, Any]:
        """把缓存里的模型清单按可用白名单过滤后打包返回（调用方需持 ``_models_lock``）。

        ``restricted`` 表示白名单是否生效（非空），``blocked`` 是名单外被拦截的模型名。
        """
        flt = self.model_filter()
        restricted = bool(flt is not None and flt.available)
        kept: list[dict[str, Any]] = []
        blocked: list[str] = []
        for model in self._models_cache:
            if self.is_model_allowed(model.get("id", "")):
                kept.append(model)
            else:
                blocked.append(str(model.get("id", "")))
        return {
            "models": kept,
            "fetched_at": self._models_fetched_at,
            "cached": cached,
            "error": self._models_error,
            "restricted": restricted,
            "blocked": blocked,
        }

    # ------------------------------------------------------------ 内部：载荷

    def _build_payload(
        self,
        messages: Sequence[Mapping[str, Any]],
        model: str | None,
        params: Mapping[str, Any],
    ) -> dict[str, Any]:
        if not messages:
            raise ValueError("messages 不能为空")
        payload: dict[str, Any] = {
            "model": model or self.config.default_model,
            "messages": list(messages),
        }
        payload.update(params)
        # 此处已经补齐默认模型，三个聊天入口共用策略，避免网关与直接调用分歧。
        return apply_chat_model_policy(payload)

    def _backoff(self, attempt: int) -> float:
        """第 N 次重试前的等待秒数。

        两种模式：
          fixed       —— 每次都是固定秒数（默认 1s），节奏可预测，
                         适合上游限流窗口很短、只想"错开一下"的场景；
          exponential —— 从 retry_backoff 起按 2 的幂增长、max_retry_backoff 封顶，
                         适合额度耗尽这类"越撞越慢"的场景。
        两种模式都叠 30% 以内的抖动，避免多个进程/并发同时苏醒再撞一次。
        """
        if self.config.backoff_mode == "fixed":
            delay = self.config.fixed_backoff
        else:
            delay = min(self.config.retry_backoff * (2 ** (attempt - 1)), self.config.max_retry_backoff)
        return delay + self._rng.uniform(0.0, delay * 0.3)

    @staticmethod
    def _auth(key: ApiKey, *, scheme: str = "bearer") -> dict[str, str]:
        """把当前租约对应的 Key 注入请求头。

        ``scheme`` 决定认证头形状：

        * ``"bearer"`` —— ``Authorization: Bearer <key>``（OpenAI 兼容端点，默认）；
        * ``"api-key"`` —— ``x-api-key: <key>``（Anthropic Messages 端点）。

        两者都指向同一把池内 Key：商汤上游对 ``/v1/messages`` 同时接受这两种写法，
        但 Anthropic 客户端/网关的惯例是 ``x-api-key``，这里跟随惯例以便与上游行为一致。
        """
        if scheme == "api-key":
            return {"x-api-key": key.key}
        return {"Authorization": f"Bearer {key.key}"}

    def _remaining(self, started_at: float, budget: float | None) -> float | None:
        """单请求剩余等待预算；None 表示不设上限。"""
        if budget is None:
            return None
        return budget - (self._clock() - started_at)

    def _acquire_timeout(self, remaining: float | None) -> float:
        """等 Key 的超时不能超过剩余预算，否则会白白挂死。"""
        if remaining is None:
            return self.config.acquire_timeout
        return max(0.001, min(self.config.acquire_timeout, remaining))

    def _sleep_between(self, attempt: int, started_at: float, budget: float | None) -> None:
        delay = self._backoff(attempt)
        remaining = self._remaining(started_at, budget)
        if remaining is not None:
            if remaining <= 0:
                return
            delay = min(delay, remaining)
        self._sleep(delay)

    def _warn_if_reasoning_ate_budget(self, result: Any) -> None:
        """推理模型的坑：max_tokens 太小会被 reasoning_content 吃光，content 返回空串。

        ``deepseek-flash`` 这类推理模型先输出 ``reasoning_content`` 再输出 ``content``，
        两者共用 ``max_tokens`` 预算。如果预算不够，就会拿到空回复 + ``finish_reason=length``。
        这不算错误，但排查起来很费时间，所以主动提示一句。
        """
        if not isinstance(result, dict):
            return
        choices = result.get("choices") or []
        if not choices:
            return
        first = choices[0] or {}
        message = first.get("message") or {}
        if message.get("content"):
            return
        if first.get("finish_reason") != "length":
            return
        details = (result.get("usage") or {}).get("completion_tokens_details") or {}
        reasoning = details.get("reasoning_tokens")
        if reasoning:
            self._log(
                f"[警告] content 为空：{reasoning} 个 token 全部被 reasoning_content 消耗，"
                f"请调大 max_tokens（推理模型需要额外预算）"
            )

    @staticmethod
    def _model_for_payload(payload: Any) -> str:
        if isinstance(payload, Mapping):
            value = payload.get("model")
            return value.strip() if isinstance(value, str) else ""
        return ""

    @classmethod
    def _model_for_raw(cls, json_body: Any, raw_body: bytes | None) -> str:
        model = cls._model_for_payload(json_body)
        if not model and raw_body and raw_body.lstrip()[:1] == b"{":
            try:
                model = cls._model_for_payload(json.loads(raw_body))
            except (json.JSONDecodeError, UnicodeDecodeError):
                model = ""
        return model

    def _record_rate_limit(
        self,
        key: ApiKey,
        response: Response | StreamResponse,
        body: str,
        retry_after: float | None,
        model: str,
    ) -> tuple[RateLimitInfo, float]:
        """429 分型 → 写入模型级/账号级状态 → 仅未知类型才惩罚全局 AIMD。"""
        info = classify_rate_limit(response, body)
        delay = self.pool.report_rate_limit(
            key, retry_after, model=model, kind=info.kind
        )
        if info.kind == "unknown":
            # 已知的 RPS / 模型级 TPM 不是“全局限速太高”的证据；惩罚全局速率
            # 会让一个账号的局部抖动拖慢所有账号。
            self.limiter.on_rate_limited()
        self._log(
            f"[限流] {key.masked}({key.account}) 429 {info.kind}"
            f"[{model or '-'}]，暂停 {delay:.1f}s"
        )
        return info, delay

    # ------------------------------------------------------------ 内部：非流式

    def _post_with_rotation(
        self,
        path: str,
        payload: dict[str, Any] | None,
        *,
        attempts: int | None = None,
        method: str = "POST",
        headers: Mapping[str, str] | None = None,
        auth_scheme: str = "bearer",
    ) -> dict[str, Any]:
        max_attempts = attempts or self.config.max_attempts
        excluded: set[str] = set()
        last_status: int | None = None
        last_body = ""
        last_exc: Exception | None = None
        started_at = self._clock()
        req_timeout = self.effective_timeout(path)
        budget = self.config.max_total_wait or None
        if budget is not None and req_timeout > budget:
            budget = req_timeout
        model = self._model_for_payload(payload)

        for attempt in range(1, max_attempts + 1):
            remaining = self._remaining(started_at, budget)
            if remaining is not None and remaining <= 0:
                last_exc = last_exc or TimeoutError(f"超出单请求等待预算 {budget:g}s")
                self._log(f"[放弃] 超出等待预算 {budget:g}s")
                break

            # 先过限速闸门（不持 Key 状态，避免排队休眠时霸占并发配额与锁死）
            try:
                self.limiter.acquire(timeout=remaining)
            except TimeoutError as exc:
                last_exc = exc
                self._log(f"[放弃] 限速等待超时: {exc}")
                break

            remaining = self._remaining(started_at, budget)
            try:
                key = self.pool.acquire(
                    exclude=excluded,
                    timeout=self._acquire_timeout(remaining),
                    fail_fast=self.config.acquire_fail_fast,
                    model=model,
                )
            except AllKeysInvalid:
                self.limiter.refund()
                raise
            except NoAvailableKey as exc:
                self.limiter.refund()
                last_exc = exc
                self._log(f"[放弃] 等待可用 Key 超时: {exc}")
                break

            retryable = False
            try:
                started = self._clock()
                self._note_upstream_attempt()
                req_headers = dict(headers) if headers else {}
                req_headers.update(self._auth(key, scheme=auth_scheme))
                response = self._client.request(
                    method, path, json_body=payload, headers=req_headers, timeout=req_timeout
                )
                body = safe_text(response) if response.status >= 400 else ""
                action, retry_after = classify(response, body)

                if action == "ok":
                    self.pool.report_success(key, latency=self._clock() - started, model=model)
                    self.limiter.on_success()
                    result = response.json()
                    self._warn_if_reasoning_ate_budget(result)
                    return result

                last_status, last_body = response.status, body
                if action == "invalid":
                    self.pool.report_invalid(key, extract_error(body))
                    excluded.add(key.key)
                    self._log(f"[失效] {key.masked}({key.account}) 凭据无效，已排除: {extract_error(body)}")
                    retryable = True
                elif action == "model":
                    # 模型不在当前 Key 的套餐：Key 本身是好的，绝不能标记失效。
                    # 本轮排除这把、换下一把试试（不同账号套餐可能不同）；
                    # 冷却只作用于“账号 + 当前模型”，其它模型不受影响。
                    # 若所有 Key 都报模型不可用，直接透传上游错误，不空等。
                    err_detail = extract_error(body)
                    delay = self.pool.report_model_unavailable(key, err_detail, model=model)
                    excluded.add(key.key)
                    self._log(f"[模型] {key.masked}({key.account}) 套餐不含该模型，冷却 {delay:.0f}s 换下一把: {err_detail}")
                    if all(k.key in excluded for k in self.pool.keys):
                        raise ApiError(response.status, body)
                    # 池子已整体不可用（都耗尽/冷却）→ 立即失败，别把剩下的 Key 一把把白打一遍
                    if not self.pool.any_usable(model):
                        wait = self.pool.soonest_wait(model)
                        last_exc = NoAvailableKey(
                            f"所有 Key 的套餐额度都不可用（最快 {wait:.0f}s 后复探）",
                            retry_after=wait or None,
                        )
                        break
                    retryable = True
                elif action == "retry":
                    if response.status == 429:
                        self._record_rate_limit(key, response, body, retry_after, model)
                    else:
                        delay = self.pool.report_server_error(key, f"HTTP {response.status}")
                        self._log(f"[异常] {key.masked}({key.account}) {response.status}，冷却 {delay:.1f}s")
                    retryable = True
                else:
                    self.pool.report_client_error(key, extract_error(body))
                    raise ApiError(response.status, body)
            except NetworkError as exc:
                delay = self.pool.report_server_error(key, f"{type(exc).__name__}")
                last_exc = exc
                self._log(f"[网络] {key.masked}({key.account}) {exc}，冷却 {delay:.1f}s")
                retryable = True
            finally:
                self.pool.release(key)

            if retryable and attempt < max_attempts:
                self._sleep_between(attempt, started_at, budget)

        raise self._exhausted(max_attempts, last_status, last_body, last_exc)

    def _request_raw_with_rotation(
        self,
        path: str,
        *,
        method: str = "POST",
        raw_body: bytes | None = None,
        json_body: dict[str, Any] | None = None,
        attempts: int | None = None,
        headers: Mapping[str, str] | None = None,
        auth_scheme: str = "bearer",
        timeout: float | None = None,
        allow_stream: bool = True,
    ) -> Response | PassthroughStream:
        """通用原样透传轮换实现：不改写原始请求体字节，兼容二进制 / multipart / SSE。"""
        max_attempts = attempts or self.config.max_attempts
        excluded: set[str] = set()
        last_status: int | None = None
        last_body = ""
        last_exc: Exception | None = None
        started_at = self._clock()
        req_timeout = self.effective_timeout(path, timeout)
        budget = self.config.max_total_wait or None
        if budget is not None and req_timeout > budget:
            budget = req_timeout
        upper_method = method.upper()
        use_stream = allow_stream and upper_method != "HEAD"
        model = self._model_for_raw(json_body, raw_body)

        for attempt in range(1, max_attempts + 1):
            remaining = self._remaining(started_at, budget)
            if remaining is not None and remaining <= 0:
                last_exc = last_exc or TimeoutError(f"超出单请求等待预算 {budget:g}s")
                self._log(f"[放弃] 超出等待预算 {budget:g}s")
                break

            try:
                self.limiter.acquire(timeout=remaining)
            except TimeoutError as exc:
                last_exc = exc
                self._log(f"[放弃] 限速等待超时: {exc}")
                break

            remaining = self._remaining(started_at, budget)
            try:
                key = self.pool.acquire(
                    exclude=excluded,
                    timeout=self._acquire_timeout(remaining),
                    fail_fast=self.config.acquire_fail_fast,
                    model=model,
                )
            except AllKeysInvalid:
                self.limiter.refund()
                raise
            except NoAvailableKey as exc:
                self.limiter.refund()
                last_exc = exc
                self._log(f"[放弃] 等待可用 Key 超时: {exc}")
                break

            retryable = False
            handed_off = False
            try:
                started = self._clock()
                self._note_upstream_attempt()
                req_headers = {
                    k: v
                    for k, v in (headers or {}).items()
                    if k.lower() not in ("authorization", "x-api-key")
                }
                req_headers.update(self._auth(key, scheme=auth_scheme))
                response = self._client.request(
                    upper_method,
                    path,
                    json_body=json_body,
                    raw_body=raw_body,
                    headers=req_headers,
                    stream=use_stream,
                    timeout=req_timeout,
                )
                body = safe_text(response) if response.status >= 400 else ""
                action, retry_after = classify(response, body)

                if action == "ok":
                    content_type = response.headers.get("content-type", "")
                    if upper_method == "HEAD" or response.status == 204:
                        response.close()
                        self.pool.report_success(key, latency=self._clock() - started, model=model)
                        self.limiter.on_success()
                        return Response(response.status, response.headers, b"")

                    if allow_stream and "text/event-stream" in content_type.lower():
                        self.pool.report_success(key, latency=self._clock() - started, model=model)
                        self.limiter.on_success()
                        handed_off = True
                        return PassthroughStream(response, on_close=lambda k=key: self.pool.release(k))

                    try:
                        payload = response.read_all()
                    except (http.client.HTTPException, OSError) as exc:
                        raise NetworkError(f"{type(exc).__name__}: {exc}") from exc
                    self.pool.report_success(key, latency=self._clock() - started, model=model)
                    self.limiter.on_success()
                    return Response(response.status, response.headers, payload)

                last_status, last_body = response.status, body
                if action == "invalid":
                    self.pool.report_invalid(key, extract_error(body))
                    excluded.add(key.key)
                    self._log(f"[失效] {key.masked}({key.account}) 凭据无效，已排除: {extract_error(body)}")
                    retryable = True
                elif action == "model":
                    err_detail = extract_error(body)
                    delay = self.pool.report_model_unavailable(key, err_detail, model=model)
                    excluded.add(key.key)
                    self._log(f"[模型] {key.masked}({key.account}) 套餐不含该模型，冷却 {delay:.0f}s 换下一把: {err_detail}")
                    if all(k.key in excluded for k in self.pool.keys):
                        raise ApiError(response.status, body)
                    if not self.pool.any_usable(model):
                        wait = self.pool.soonest_wait(model)
                        last_exc = NoAvailableKey(
                            f"所有 Key 的套餐额度都不可用（最快 {wait:.0f}s 后复探）",
                            retry_after=wait or None,
                        )
                        break
                    retryable = True
                elif action == "retry":
                    if response.status == 429:
                        self._record_rate_limit(key, response, body, retry_after, model)
                    else:
                        delay = self.pool.report_server_error(key, f"HTTP {response.status}")
                        self._log(f"[异常] {key.masked}({key.account}) {response.status}，冷却 {delay:.1f}s")
                    retryable = True
                else:
                    self.pool.report_client_error(key, extract_error(body))
                    raise ApiError(response.status, body)
            except NetworkError as exc:
                delay = self.pool.report_server_error(key, f"{type(exc).__name__}")
                last_exc = exc
                self._log(f"[网络] {key.masked}({key.account}) {exc}，冷却 {delay:.1f}s")
                retryable = True
            finally:
                if not handed_off:
                    self.pool.release(key)

            if retryable and attempt < max_attempts:
                self._sleep_between(attempt, started_at, budget)

        raise self._exhausted(max_attempts, last_status, last_body, last_exc)

    # ------------------------------------------------------------ 内部：流式

    def _stream_with_rotation(
        self,
        path: str,
        payload: dict[str, Any],
        *,
        attempts: int | None = None,
        raw: bool = False,
        headers: Mapping[str, str] | None = None,
        auth_scheme: str = "bearer",
    ) -> Iterator[Any]:
        max_attempts = attempts or self.config.max_attempts
        excluded: set[str] = set()
        last_status: int | None = None
        last_body = ""
        last_exc: Exception | None = None
        started_at = self._clock()
        req_timeout = self.effective_timeout(path)
        budget = self.config.max_total_wait or None
        if budget is not None and req_timeout > budget:
            budget = req_timeout
        model = self._model_for_payload(payload)

        for attempt in range(1, max_attempts + 1):
            remaining = self._remaining(started_at, budget)
            if remaining is not None and remaining <= 0:
                last_exc = last_exc or TimeoutError(f"超出单请求等待预算 {budget:g}s")
                break

            # 先过限速闸门（不持 Key 状态，避免排队休眠时霸占并发配额与锁死）
            try:
                self.limiter.acquire(timeout=remaining)
            except TimeoutError as exc:
                last_exc = exc
                self._log(f"[放弃] 限速等待超时: {exc}")
                break

            remaining = self._remaining(started_at, budget)
            try:
                key = self.pool.acquire(
                    exclude=excluded,
                    timeout=self._acquire_timeout(remaining),
                    fail_fast=self.config.acquire_fail_fast,
                    model=model,
                )
            except AllKeysInvalid:
                self.limiter.refund()
                raise
            except NoAvailableKey as exc:
                self.limiter.refund()
                last_exc = exc
                break

            retryable = False
            try:
                started = self._clock()
                self._note_upstream_attempt()
                req_headers = dict(headers) if headers else {}
                req_headers.update(self._auth(key, scheme=auth_scheme))
                response = self._client.request(
                    "POST", path, json_body=payload, headers=req_headers, stream=True, timeout=req_timeout
                )
                body = safe_text(response) if response.status >= 400 else ""
                action, retry_after = classify(response, body)

                if action == "ok":
                    emitted = False
                    try:
                        for chunk in self._iter_sse_chunks(response):
                            if raw:
                                emitted = True
                                yield chunk
                                continue
                            piece = self._chunk_text(chunk)
                            if not piece:
                                continue
                            emitted = True
                            yield piece
                    except NetworkError as exc:
                        last_exc = exc
                        if emitted:
                            # 已经吐字了，重试会导致内容重复
                            raise StreamInterrupted(f"流式响应中途断开: {exc}") from exc
                        self.pool.report_server_error(key, str(exc))
                        retryable = True
                    else:
                        self.pool.report_success(key, latency=self._clock() - started, model=model)
                        self.limiter.on_success()
                        return
                elif action == "invalid":
                    self.pool.report_invalid(key, extract_error(body))
                    excluded.add(key.key)
                    self._log(f"[失效] {key.masked}({key.account}) 凭据无效: {extract_error(body)}")
                    retryable = True
                elif action == "model":
                    # 同非流式：模型不在套餐 ≠ Key 失效，换下一把试试；
                    # 冷却只作用于“账号 + 当前模型”。
                    # 所有 Key 都报模型不可用时直接透传上游错误。
                    last_status, last_body = response.status, body
                    err_detail = extract_error(body)
                    delay = self.pool.report_model_unavailable(key, err_detail, model=model)
                    excluded.add(key.key)
                    self._log(f"[模型] {key.masked}({key.account}) 套餐不含该模型，冷却 {delay:.0f}s 换下一把: {err_detail}")
                    if all(k.key in excluded for k in self.pool.keys):
                        raise ApiError(response.status, body)
                    if not self.pool.any_usable(model):
                        wait = self.pool.soonest_wait(model)
                        last_exc = NoAvailableKey(
                            f"所有 Key 的套餐额度都不可用（最快 {wait:.0f}s 后复探）",
                            retry_after=wait or None,
                        )
                        break
                    retryable = True
                elif action == "retry":
                    last_status, last_body = response.status, body
                    if response.status == 429:
                        self._record_rate_limit(key, response, body, retry_after, model)
                    else:
                        delay = self.pool.report_server_error(key, f"HTTP {response.status}")
                        self._log(f"[异常] {key.masked}({key.account}) {response.status}，冷却 {delay:.1f}s")
                    retryable = True
                else:
                    self.pool.report_client_error(key, extract_error(body))
                    raise ApiError(response.status, body)
            except NetworkError as exc:
                delay = self.pool.report_server_error(key, type(exc).__name__)
                last_exc = exc
                self._log(f"[网络] {key.masked}({key.account}) {exc}，冷却 {delay:.1f}s")
                retryable = True
            finally:
                self.pool.release(key)

            if retryable and attempt < max_attempts:
                self._sleep_between(attempt, started_at, budget)

        raise self._exhausted(max_attempts, last_status, last_body, last_exc)

    @staticmethod
    def _iter_sse_chunks(response: Response | StreamResponse) -> Iterator[dict[str, Any]]:
        """解析 OpenAI 风格 SSE，逐块 yield 原始 JSON 对象（保留全部字段）。"""
        for line in response.iter_lines():
            if not line:
                continue
            line = line.strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                return
            if not data:
                continue
            try:
                chunk = json.loads(data)
            except json.JSONDecodeError:
                continue
            if isinstance(chunk, dict):
                yield chunk

    @staticmethod
    def _chunk_text(chunk: Mapping[str, Any]) -> str | None:
        """从 chunk 里抽出文本增量；没有文本（如纯 tool_calls 块）返回 None。"""
        choices = chunk.get("choices") or []
        if not choices:
            return None
        first = choices[0] or {}
        delta = first.get("delta") or {}
        return delta.get("content") or first.get("text") or None

    @classmethod
    def _iter_sse(cls, response: Response | StreamResponse) -> Iterator[str]:
        """解析 OpenAI 风格 SSE，只 yield 文本增量。"""
        for chunk in cls._iter_sse_chunks(response):
            piece = cls._chunk_text(chunk)
            if piece:
                yield piece

    # ------------------------------------------------------------ 内部：异常

    def _exhausted(
        self,
        attempts: int,
        last_status: int | None,
        last_body: str,
        last_exc: Exception | None,
    ) -> RotatorError:
        # 池子整体不可用（额度耗尽/全在冷却）时保留 NoAvailableKey 语义：
        # 网关会据此返回 429 + Retry-After，上层立刻改道，而不是当成上游故障（502）。
        if isinstance(last_exc, NoAvailableKey):
            return last_exc
        detail = extract_error(last_body) if last_body else (str(last_exc) if last_exc else "未知原因")
        return RotationExhausted(
            f"已尝试 {attempts} 次仍失败，最后一次状态 {last_status or 'N/A'}：{detail}",
            attempts=attempts,
            last_status=last_status,
            last_body=last_body,
        )
