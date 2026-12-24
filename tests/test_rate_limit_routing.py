"""429 分型与路由算法离线回归（2026-12-24 实测口径）。

不访问网络；真实上游观察见 docs/429-recheck-2026-12-24.md。
"""
from __future__ import annotations

import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from st_rotator.client import StRotator, classify, classify_rate_limit
from st_rotator.config import AccountConfig, Config, CooldownConfig, RateControlConfig
from st_rotator.errors import ConfigError, NoAvailableKey
from st_rotator.keypool import KeyPool
from st_rotator.limiter import AdaptiveRateLimiter
from st_rotator.transport import HttpClient, Request, Response

RPS_BODY = '{"error":{"message":"rps exhausted","type":"quota_exceeded_error","code":"8"}}'
POOL_TPM_BODY = (
    '{"error":{"message":"resource pool instance tpm exhausted",'
    '"type":"quota_exceeded_error","code":"8"}}'
)
ENDPOINT_TPM_BODY = (
    '{"error":{"message":"inference exceeds tpm/rpm limit","type":"rate_limit_error",'
    '"code":"RateLimitExceeded.EndpointTPMExceeded"}}'
)


class FakeClock:
    def __init__(self, now: float = 1000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def pool_with(*, keys=("sk-a1",), accounts=None, **cooldown):
    accounts = accounts or [AccountConfig(name="a1", api_keys=list(keys), max_concurrency=8)]
    cfg = CooldownConfig(
        base=30.0,
        factor=2.0,
        max=90.0,
        rps_pause=1.0,
        tpm_base=5.0,
        tpm_factor=2.0,
        tpm_max=30.0,
        jitter=0.0,
        **cooldown,
    )
    clock = FakeClock()
    return KeyPool(accounts, cfg, clock=clock), clock


class RateLimitClassificationTests(unittest.TestCase):
    def test_live_429_shapes_are_distinguished(self):
        for body, expected in (
            (RPS_BODY, "rps"),
            (POOL_TPM_BODY, "pool_tpm"),
            (ENDPOINT_TPM_BODY, "tpm"),
            ('{"error":{"message":"Too Many Requests"}}', "unknown"),
        ):
            with self.subTest(expected=expected):
                response = Response(429, {}, body.encode())
                self.assertEqual(classify_rate_limit(response, body).kind, expected)
                self.assertEqual(classify(response, body)[0], "retry")

    def test_429_no_longer_guesses_invalid_credential(self):
        body = '{"error":{"message":"authentication failed: invalid api key"}}'
        response = Response(429, {}, body.encode())
        self.assertEqual(classify(response, body)[0], "retry")
        self.assertEqual(classify_rate_limit(response, body).kind, "unknown")


class PoolRateLimitPolicyTests(unittest.TestCase):
    def test_rps_pause_is_short_account_gate_not_model_cooldown(self):
        accounts = [AccountConfig(name="a1", api_keys=["sk-1", "sk-2"], max_concurrency=8)]
        pool, clock = pool_with(accounts=accounts)
        first, second = pool.keys

        delay = pool.report_rate_limit(first, model="deepseek-flash", kind="rps")

        self.assertEqual(delay, 1.0)
        self.assertEqual(first.status.value, "healthy")
        # 账号级 RPS 闸门：同账号另一把 Key、另一个模型也短暂等待
        self.assertFalse(first.is_usable(clock(), model="deepseek-flash"))
        self.assertFalse(second.is_usable(clock(), model="sensenova-6.8-flash-lite"))
        clock.advance(1.01)
        self.assertTrue(first.is_usable(clock(), model="deepseek-flash"))
        self.assertTrue(second.is_usable(clock(), model="sensenova-6.8-flash-lite"))
        # RPS 不计入模型连续失败，不触发 TPM 指数退避
        self.assertEqual(first.model_failures("deepseek-flash"), 0)

    def test_tpm_cooldown_is_model_scoped_and_escalates(self):
        pool, clock = pool_with(keys=("sk-1", "sk-2"))
        first, second = pool.keys
        model, other = "deepseek-flash", "sensenova-6.8-flash-lite"

        delays = []
        for expected in (5.0, 10.0, 20.0, 30.0, 30.0):
            delay = pool.report_rate_limit(first, model=model, kind="tpm")
            delays.append(delay)
            self.assertEqual(delay, expected)
            # 同账号另一把 Key 对该模型一起冷却，但其它模型仍可用
            self.assertFalse(first.is_usable(clock(), model=model))
            self.assertFalse(second.is_usable(clock(), model=model))
            self.assertTrue(first.is_usable(clock(), model=other))
            self.assertTrue(second.is_usable(clock(), model=other))
            clock.advance(delay + 0.01)

        self.assertEqual(delays, [5.0, 10.0, 20.0, 30.0, 30.0])
        # 成功一次只清掉该模型的失败计数
        pool.report_success(first, model=model)
        self.assertEqual(first.model_failures(model), 0)
        self.assertTrue(second.is_usable(clock(), model=model))
        self.assertEqual(pool.report_rate_limit(first, model=model, kind="tpm"), 5.0)

    def test_pool_tpm_uses_same_soft_model_policy(self):
        pool, clock = pool_with()
        key = pool.keys[0]
        self.assertEqual(pool.report_rate_limit(key, model="deepseek-flash", kind="pool_tpm"), 5.0)
        self.assertFalse(key.is_usable(clock(), model="deepseek-flash"))
        self.assertTrue(key.is_usable(clock(), model="glm-5.3"))

    def test_model_unavailable_does_not_block_other_models(self):
        pool, clock = pool_with()
        key = pool.keys[0]
        delay = pool.report_model_unavailable(key, "model is not available", model="kimi-k3")
        self.assertEqual(delay, 300.0)
        self.assertFalse(key.is_usable(clock(), model="kimi-k3"))
        self.assertTrue(key.is_usable(clock(), model="deepseek-flash"))

    def test_local_rps_limit_paces_same_account(self):
        accounts = [AccountConfig(name="a1", api_keys=["sk-1"], rps_limit=2, max_concurrency=8)]
        pool, clock = pool_with(accounts=accounts)
        a = pool.acquire(timeout=0, model="m")
        b = pool.acquire(timeout=0, model="m")
        self.assertIs(a, b)
        with self.assertRaises(NoAvailableKey) as ctx:
            pool.acquire(timeout=0, fail_fast=0.1, model="m")
        self.assertGreater(ctx.exception.retry_after or 0, 0.9)
        clock.advance(1.01)
        self.assertIs(pool.acquire(timeout=0, model="m"), a)

    def test_adaptive_prefers_healthy_then_less_inflight(self):
        accounts = [
            AccountConfig(name="a1", api_keys=["sk-1"], max_concurrency=8),
            AccountConfig(name="a2", api_keys=["sk-2"], max_concurrency=8),
        ]
        pool, clock = pool_with(accounts=accounts)
        first, second = pool.keys
        # 1) 轮转起点在 A；B 曾 TPM 失败且仍在冷却 -> 选 A
        pool.report_rate_limit(second, model="m", kind="tpm")
        self.assertIs(pool.acquire(timeout=0, model="m"), first)
        # 2) A 已有在途，B 对另一模型健康 -> 选 B
        self.assertIs(pool.acquire(timeout=0, model="other"), second)
        # 3) 同模型冷却到期后，B 仍带失败计数 -> 优先无失败的 A（等 A 释放）
        clock.advance(6.0)
        pool.release(first)
        self.assertIs(pool.acquire(timeout=0, model="m"), first)


class ClientRateLimitRoutingTests(unittest.TestCase):
    def _rotator(self, handler, **kwargs):
        cfg = Config(
            base_url="https://offline.invalid/v1",
            default_model="m",
            accounts=kwargs.pop(
                "accounts",
                [AccountConfig(name="a1", api_keys=["sk-1"], max_concurrency=4)],
            ),
            max_attempts=kwargs.pop("max_attempts", 2),
            retry_backoff=0.0,
            max_retry_backoff=0.0,
            cooldown=CooldownConfig(
                base=0.01, factor=1.0, max=0.02, rps_pause=0.02,
                tpm_base=0.02, tpm_factor=1.0, tpm_max=0.03, jitter=0.0,
                server_error=0.01,
            ),
            rate_control=kwargs.pop(
                "rate_control",
                RateControlConfig(
                    mode="adaptive", qps=1.0, min_qps=0.1, max_qps=5.0,
                    decrease=0.85, increase_step=0.05, recovery_seconds=8.0,
                ),
            ),
            **kwargs,
        )
        rot = StRotator(cfg, client=HttpClient(cfg.base_url, handler=handler))
        self.addCleanup(rot.close)
        return rot

    def test_rps_429_retries_same_key_without_global_penalty(self):
        calls = []

        def handler(req: Request) -> Response:
            calls.append(req.headers.get("Authorization"))
            if len(calls) == 1:
                return Response(429, {"content-type": "application/json"}, RPS_BODY.encode())
            return Response(200, {"content-type": "application/json"},
                            b'{"choices":[{"message":{"content":"ok"}}]}')

        rot = self._rotator(handler)
        result = rot.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(result["choices"][0]["message"]["content"], "ok")
        self.assertEqual(calls, ["Bearer sk-1", "Bearer sk-1"])
        self.assertEqual(rot.limiter.stats()["penalties"], 0)
        key = rot.pool.keys[0]
        self.assertEqual(key.stats.rate_limited, 1)
        self.assertEqual(key.stats.successes, 1)

    def test_tpm_429_switches_account_but_other_model_still_uses_throttled_one(self):
        calls = []

        def handler(req: Request) -> Response:
            payload = json.loads(req.body or b"{}")
            auth = req.headers.get("Authorization", "")
            calls.append((auth, payload.get("model")))
            if auth == "Bearer sk-a" and payload.get("model") == "m":
                return Response(429, {"content-type": "application/json"}, POOL_TPM_BODY.encode())
            return Response(200, {"content-type": "application/json"},
                            b'{"choices":[{"message":{"content":"ok"}}]}')

        rot = self._rotator(
            handler,
            accounts=[
                AccountConfig(name="a", api_keys=["sk-a"], max_concurrency=4),
                AccountConfig(name="b", api_keys=["sk-b"], max_concurrency=4),
            ],
        )
        rot.chat([{"role": "user", "content": "hi"}], model="m")
        self.assertEqual(calls[0], ("Bearer sk-a", "m"))
        self.assertEqual(calls[1], ("Bearer sk-b", "m"))
        # 被模型 m 冷却的 a 账号，对 other 模型仍应可用
        rot.chat([{"role": "user", "content": "hi"}], model="other")
        self.assertEqual(calls[-1][1], "other")
        self.assertTrue(any(auth == "Bearer sk-a" for auth, _ in calls[2:]))

    def test_unknown_429_still_penalizes_global_limiter(self):
        def handler(req: Request) -> Response:
            return Response(429, {"content-type": "application/json"},
                            b'{"error":{"message":"Too Many Requests"}}')

        rot = self._rotator(handler, max_attempts=2)
        with self.assertRaises(Exception):
            rot.chat([{"role": "user", "content": "hi"}])
        # 两次上游尝试都命中未知 429，因此全局 AIMD 被惩罚两次
        self.assertEqual(rot.limiter.stats()["penalties"], 2)


class ConfigCleanupTests(unittest.TestCase):
    def test_defaults_match_rechecked_routing(self):
        cfg = Config(accounts=[])
        self.assertEqual(cfg.strategy, "adaptive")
        self.assertEqual(cfg.default_model, "deepseek-flash")
        self.assertEqual(cfg.cooldown.rps_pause, 1.0)
        self.assertEqual(cfg.cooldown.tpm_base, 5.0)
        self.assertEqual(cfg.cooldown.tpm_max, 30.0)

    def test_removed_promotion_and_legacy_filter_are_rejected(self):
        with self.assertRaises(ConfigError):
            Config.from_dict({"accounts": [], "flash_lite_exchange": {"enabled": True}})
        with self.assertRaises(ConfigError):
            Config.from_dict({"accounts": [], "model_filter": {"hidden": ["old"]}})
        cfg = Config.from_dict({"accounts": [], "model_filter": {"available": ["deepseek-flash"]}})
        self.assertTrue(cfg.model_filter.is_available("deepseek-flash"))


if __name__ == "__main__":
    unittest.main()
