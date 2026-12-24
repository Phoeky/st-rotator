# st-rotator

**多 Key 轮换 + 限流自愈网关：同时提供 OpenAI 与 Anthropic 两套兼容端点。**

把多把 API Key 池化成一个稳定的本地端点，让上层应用在服务端限流下保持高成功率与低延迟。
适配商汤日日新（SenseNova）等 OpenAI 兼容服务，可直接接进 WorkBuddy 等上层应用；
同时提供 **Anthropic Messages 端点**，Claude Code 等 Anthropic 生态客户端也能直接接入。

> ⚠️ **使用前请先读 [合规与免责声明](#合规与免责声明)。**
> 本项目与任何服务商均无关联，仅供你使用**本人有权使用**的凭据。

[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey.svg)](#)
[![Release](https://img.shields.io/badge/release-v4.0.0-blue.svg)](https://github.com/Phoeky/st-rotator/releases/tag/v4.0.0)

> 📦 **Windows 用户**：[下载 `st-rotator-4.0.0-win64.exe`](https://github.com/Phoeky/st-rotator/releases/download/v4.0.0/st-rotator-4.0.0-win64.exe) —— 单个 exe 直接运行，无需解压，无需安装 Python、无需先配 Key。

![控制台](docs/console.png)

---

## 它解决什么问题

大模型服务的限流策略通常是动态的、不透明的。上游一旦开始返回 429，
最直接的后果不是"慢"，而是**请求失败**和**尾延迟爆炸**。

本工具的目标是让上层应用在限流期间**保持可用**：

| 问题 | 现象 | 本工具的处理 |
|---|---|---|
| **限流口径不透明** | 429 不再只有一种：账号 RPS、模型 TPM、共享资源池 TPM 的恢复时间完全不同 | 解析响应体分型：RPS 亚秒级停、TPM 按**模型**短冷却并逐级退避，不再一把 429 封整账号 |
| **错误分类不清晰** | 2026-12-24 复测：无效 Key 已返回 401；429 只表示限流 | 401/403 才判凭据失效；429 不再猜鉴权，只按限流类型路由 |
| **尾延迟爆炸** | 无限重试导致单个请求挂几分钟 | 单请求等待预算（`max_total_wait`），超预算立刻失败，把延迟上限钉死 |

**核心设计取向：先测清楚是哪一种 429，再做局部反应。**

2026-12-24 对当前商汤上游复测后的结论与旧版不同：

- 账号级 **RPS 约 5 req/s**，突发会立即 `429 rps exhausted`，但约 0.25s 后即可恢复；
- `deepseek-flash` 的 `EndpointTPMExceeded` / `resource pool instance tpm exhausted` 是**模型级软限流**，同 Key 立即重试就可能成功，且同账号其它模型仍可用；
- `sensenova-6.8-flash-lite` 单账号单分钟突发 18k output tokens 未触发 TPM 拒绝，旧版“1–2k TPM / 固定 60s 窗口”已过时；
- 所有 429 都没有 `Retry-After`，但响应体可以区分类型；`rps` 与 `resource pool tpm` 的 `code` 都是 `"8"`，不能只看 code。

所以撞到 429 时，不再统一把 Key/账号打入 30–90s 冷却，也不再让一个账号的局部 429 拉低全局 QPS。
网关只暂停真正受限的维度（账号 RPS 或“账号 + 模型”），其它账号、其它模型继续服务。

具体的实测方法、数字和调参结论见 [限流口径实测](#限流口径实测)。

## 特性

- **零第三方依赖** —— 纯 Python 标准库实现，`clone` 完就能跑，内网 / 容器 / 离线机器都不挑
- **本地 OpenAI 兼容网关** —— 上层只看到一个稳定端点，限流、冷却、Key 轮换全部在内部消化
- **本地 Anthropic Messages 网关** —— 独立 `/anthropic` 前缀，`Claude Code` 等 Anthropic 生态客户端可直接接入，与 OpenAI 链路共用同一个 Key 池
- **图形控制台** —— 看池子状态、加 / 删 / 体检 Key、切换模型、复制接入片段、看实时日志
- **系统托盘（Windows）** —— 图标颜色即健康度，双击开控制台，右键可操作
- **用户 Key** —— 签发多把独立对外凭据，按用户 Key 统计输入 / 输出 token 与缓存命中；用户 Key 只能调 API，无法访问管理页面
- **配置热更新** —— 控制台里改完立即生效并落盘，不需要重启任何东西
- **429 分型路由** —— 识别 RPS / 端点 TPM / 资源池 TPM；模型级冷却隔离，自适应调度优先避开连续限流的账号

## 商汤模型兼容规则

2026-12-24 实测 `/v1/models` 当前清单：
`sensenova-6.8-flash-lite`、`kimi-k3`、`deepseek-flash`、`sensenova-6.8-flash`、`glm-5.3`、`sensenova-u1.6-lite`、`sensenova-6.9-flash`。
已下线的 `deepseek-v4-flash`、`deepseek-v4.1-flash`、`glm-5.2`、`sensenova-u1.5-lite` 不再保留兼容策略或默认引用。

OpenAI 聊天入口（含 Python 客户端、默认模型与流式请求）按最终模型应用兼容策略：

- `glm-5.3` 只接受 `low / high / max`：`xhigh → max`，`none / off / minimal / medium → low`。其他已验证模型按各自词表归位，不做全局档位替换；未知模型保持原样。已知模型的无效档位字段会被移除。
- `kimi-k3` 的 `temperature` 只有 `1` 合法：已传且非 `1` 时纠正，未传不补。其他模型温度不变。
- 上游当前已为 `sensenova-6.8-flash` 返回 `context_length: 1048576`，不再做本地元数据覆盖；控制台与两条 API 模型清单原样保留上游字段。

上述请求参数策略不应用于 Anthropic Messages 或其他透传 API，不转换 Anthropic `thinking`；窗口/输出上限设置面板暂不提供。

离线回归：`python -B tests/test_model_policy.py`（无需真实 Key，不请求真实上游）。

## 快速开始

### Windows 免安装（推荐）

从 [Releases](https://github.com/Phoeky/st-rotator/releases/tag/v4.0.0) 下载 **[`st-rotator-4.0.0-win64.exe`](https://github.com/Phoeky/st-rotator/releases/download/v4.0.0/st-rotator-4.0.0-win64.exe)**，放到**有写权限**的目录直接双击即可，**不需要安装 Python**：

| 文件 | 用途 |
|---|---|
| `st-rotator-4.0.0-win64.exe` | 唯一的 exe（约 9 MB）。双击 = 托盘 + 网关 + 自动打开控制台；带子命令 = 命令行工具。示例配置见仓库里的 `config.example.json`，文档见本 README |

> ⚠️ **不要解压到 `C:\Program Files`**：程序运行时会往 **exe 同目录**写 `config.json`、`rotator.log`、`subkeys.json`、`.tray-token`、`.tray-icons/`，放到无写权限的目录会失败。

**首次运行（零配置）**：直接双击 `st-rotator.exe`。首次运行会自动在 exe 同目录生成一份 `config.json`（`accounts` 为空数组），网关与托盘照常启动，并**自动弹出控制台窗口**。在控制台的「添加 Key」里填入你的 API Key 即可开始使用 —— 无需手工编辑配置，也无需重启。

无 Key 时服务也能正常启动：状态接口秒回，只有真正发请求时才会返回「Key 池为空，请先添加至少一把 Key」。

> 未签名的 exe 首次运行可能被 SmartScreen 拦住：点「**更多信息**」→「**仍要运行**」即可。这是 Windows 对未签名程序的通用提示，不是报错。

双击后：托盘图标颜色表示健康度，**双击图标**打开控制台，右键有菜单；控制台默认在 `http://127.0.0.1:8080/`。也支持命令行传参，例如 `st-rotator.exe --port 8899` 或 `st-rotator.exe --port=8989`（两者都等价于 `tray --port <端口>`）；加 `--no-open` 则只起服务、不自动弹控制台。

> **全局单实例**：重复双击（或再次启动）不会起第二个网关，而是打开已有实例的控制台后退出（exit 0）。
> 端口被占用时会弹窗提示，而不是静默失败。

其他系统（Linux / macOS）**没有预编译包**（PyInstaller 不支持交叉编译），请按下面的源码方式运行，或在本机自行构建。

### 从源码运行

```bash
git clone https://github.com/Phoeky/st-rotator.git
cd st-rotator
```

启动（三选一）：

```bash
# 托盘 + 网关 + 自动打开控制台 —— 推荐日常使用
python -m st_rotator tray --port 8899

# 直接打开控制台窗口
python -m st_rotator ui --port 8899

# 只要网关，不要界面（适合部署到服务器）
python -m st_rotator serve --port 8080 --token <本地口令>
```

与 exe 版一样是**零配置首启**：不写 `-c` 时默认用当前目录的 `config.json`，不存在会自动生成（`accounts` 为空），启动后在控制台「添加 Key」即可。

`-c/--config` **可以省略**：省略时默认用 `config.json`（源码运行 = 当前目录，exe 版 = exe 同目录）。也可以先 `cp config.example.json config.json` 再手工编辑（`config.json` 已在 `.gitignore` 里）。

Windows 用户可以直接生成桌面快捷方式，之后双击启动：

```bash
python install_shortcut.py --desktop
```

### 从源码构建 exe

```bash
python -m venv .venv && .venv\Scripts\activate    # Linux/macOS: source .venv/bin/activate
pip install pyinstaller
python packaging/build.py                          # 产物：dist\st-rotator.exe + release\ 下的发布包
```

构建脚本按 `packaging/st-rotator.spec` 打出**单个** windowed exe（入口 `packaging/entry.py`），
并顺带生成 `st-rotator-<版本>-win64.exe`（**裸 exe 发布件，不打 zip**）、`st-rotator-<版本>-source.zip` 与 `manifest.json`。
PyInstaller 不支持交叉编译，Windows 的 exe 只能在 Windows 上构建。

## 接入上层应用

网关启动后，把它当成一个普通的 OpenAI 端点用：

| 配置项 | 值 |
|---|---|
| Base URL | `http://127.0.0.1:8899/v1` |
| API Key | 启动时 `--token` 指定的本地口令 |
| 模型名 | `deepseek-flash`（或其他已支持的模型） |

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8899/v1", api_key="<本地口令>")
resp = client.chat.completions.create(
    model="deepseek-flash",
    messages=[{"role": "user", "content": "你好"}],
)
```

> **对上层完全透明**：限流、冷却、Key 轮换都在网关内部消化，上层只看到一个稳定端点。
> 网关会原样透传原始 chunk，`tool_calls` / `finish_reason` / `usage` 一个字段都不改，
> 所以 Agent 的工具调用不会被吃掉。

支持的端点：

| 端点 | 说明 |
|---|---|
| `POST /v1/chat/completions` | 对话补全，支持 `stream` 与非流式 |
| `GET /v1/models` | 模型列表 |
| `POST /v1/*` | 其余端点（embeddings 等）原样透传，同样享受轮换 |
| `POST /anthropic/v1/messages` | **Anthropic Messages**，支持 `stream` 与非流式 |
| `GET /anthropic/v1/models` | Anthropic 侧模型列表（同样受可用模型白名单过滤） |
| `GET /healthz` | 健康检查（**无需 token**，可接监控探针） |
| `GET /stats` | 每把 Key 的成功 / 失败 / 429 次数、当前自适应速率 |

### Anthropic Messages 端点

上游商汤同时提供 OpenAI 与 Anthropic 两套 API。本网关把 Anthropic 放在**独立前缀**
`/anthropic` 下，与 OpenAI 兼容的 `/v1` 完全分开——两套的请求体语义、认证头、流式事件
格式都不同，混在一个前缀下会互相干扰。

| 配置项 | 值 |
|---|---|
| `ANTHROPIC_BASE_URL` | `http://127.0.0.1:8899/anthropic` |
| API Key | 启动时 `--token` 的本地口令（也接受用户 Key） |
| 认证头 | `x-api-key` 或 `Authorization: Bearer` 都行 |

```python
from anthropic import Anthropic

client = Anthropic(
    base_url="http://127.0.0.1:8899/anthropic",
    api_key="<本地口令>",
)
msg = client.messages.create(
    model="deepseek-flash",
    max_tokens=1024,
    messages=[{"role": "user", "content": "你好"}],
)
print(msg.content)
```

```bash
# 或者直接 curl
curl http://127.0.0.1:8899/anthropic/v1/messages \
  -H "x-api-key: <本地口令>" -H 'anthropic-version: 2023-06-01' \
  -H 'content-type: application/json' \
  -d '{"model":"deepseek-flash","max_tokens":256,
       "messages":[{"role":"user","content":"你好"}]}'
```

特点：

* **流式事件原样透传**：`message_start → content_block_start → content_block_delta* →
  content_block_stop → message_delta → message_stop`，事件名与 data 里的 `type` 保持一致，
  客户端状态机不会被破坏。
* **错误体是 Anthropic 形状**（`{"type":"error","error":{…}}`），而不是 OpenAI 的
  `{"error":{…}}`——给错形状会让 Anthropic SDK 抛更晦涩的异常。
* **同样享受 Key 轮换与 429 消化**：轮换发生在首字节之前，上层只看到稳定端点。
* **支持 `thinking` 块**：推理模型会先给 `thinking_delta`，再给 `text_delta`。
  注意 `thinking` 与 `text` 共用 `max_tokens` 预算，**建议 ≥ 500**。
* **请求体做等价清洗**：商汤对 Anthropic 请求同样比官方严，实测
  `assistant/user.content = null`、`system = null`、`temperature`/`max_tokens`
  传字符串都会 400，网关会自动规范化成等价写法再转发（详见
  [400 排查](#400-inference-request-is-invalidcode-3--invalid_parameter_error)）。
* **不代理** `POST /anthropic/v1/messages/count_tokens`：上游没有这个端点（404）。

> ⚠️ 调用方用来访问**本网关**的凭据头（`x-api-key` / `authorization`）**绝不会**透传给上游。
> 一旦透传，上游会同时收到「池 Key」和「网关 token」两个凭据，实测直接返回
> `401 Forbidden`，而 401 会被判成凭据失效，把一整池好 Key 全打成 INVALID
> （只能等 `invalid_ttl` 或重启恢复）。这是 v2.0.2 修掉的一个严重 bug。

### 用户 Key

不想把管理 Token 发给别人时，可以在控制台的「用户 Key」卡片里签发专用凭据：

| 能力 | 说明 |
|---|---|
| 签发 | 给每个使用方一把独立用户 Key（如「前端 Agent」「数据管道」），按名称管理，可加备注 |
| 停用 / 删除 | 停用立即生效；删除后该 Key 作废，历史用量明细仍保留 |
| 用量监控 | 每把用户 Key 独立统计请求数、成功 / 失败、输入 / 输出 token、缓存命中 token；用量明细**分页展示**（默认每页 10 条，最新在前），每条含时间 / 用户 Key / 模型 / 流式 / 结果 / 输入 / 输出 / **缓存命中率** / 延迟 |
| 访问边界 | 用户 Key **只能调用 `/v1/*` 与 `/healthz`，无法访问管理页面，也无法通过 `/api/*` 读写配置** |

- 用户 Key 数据保存在配置目录下的 `subkeys.json`（与 `config.json` 同级，由网关自动维护，
  无需手工编辑）。完整密钥只在签发时显示一次，请立即保存。
- 用户 Key 与 `--token` 是**两套凭据**：`--token` 是管理密钥（进控制台、改配置），
  用户 Key 只负责对外调用。**建议始终设置 `--token`**，否则管理页面本身也无鉴权保护。
- 命令行也可管理用户 Key：

  ```bash
  python -m st_rotator subkey list -c config.json      # 查看所有用户 Key 及用量
  python -m st_rotator subkey create -c config.json --name 数据管道 --note "ETL 专用"
  python -m st_rotator subkey toggle -c config.json --id <ID> --disable   # 停用（立即失效）
  python -m st_rotator subkey reset  -c config.json --id <ID>             # 清零该用户 Key 用量统计
  python -m st_rotator subkey revoke -c config.json --id <ID>             # 删除用户 Key
  ```

## 命令行

exe 版和源码版共用同一套子命令：源码运行写 `python -m st_rotator <子命令>`，exe 直接写 `st-rotator.exe <子命令>`。

| 命令 | 作用 |
|---|---|
| `tray [-c <cfg>] [--port P] [--token T] [--no-open]` | 系统托盘 + 网关 + 控制台（双击 exe 的默认行为） |
| `ui [-c <cfg>] [--port P] [--token T] [--no-open]` | 图形控制台 + 网关 |
| `serve [-c <cfg>] [--port P] [--token T]` | 只启动网关，无界面 |
| `status [-c <cfg>]` | 打印 Key 池状态与限速模式 |
| `check [-c <cfg>]` | 逐把 Key 单独体检（区分"真失效"和"暂时无法确认"） |
| `chat [-c <cfg>] [-s] <prompt>` | 发一次对话，`-s` 流式 |
| `bench [-c <cfg>] -n N -p P` | 并发压测，验证轮换效果 |
| `subkey <action> [-c <cfg>]` | 管理用户 Key（list / create / toggle / reset / revoke） |
| `demo` | 离线演示，不需要真实 Key |
| `--version` / `-V` | 打印版本号（exe 版输出 `st-rotator 4.0.0`） |

> `-c/--config` **可以省略**：省略时默认用 `config.json`（exe 版 = exe 同目录，源码运行 = 当前目录）。
> exe 版可直接 `st-rotator.exe status`、`st-rotator.exe --version`。

> ⚠️ **windowed exe 不会被 cmd / PowerShell 等待。** 在终端里交互使用没问题（入口用
> `AttachConsole(-1)` 挂回父控制台，输出正常可见），但**脚本里要取退出码或捕获输出**时，
> 请用 `Start-Process -Wait -RedirectStandardOutput out.txt st-rotator.exe -ArgumentList status`
> （只要退出码可省 `-RedirectStandardOutput`），直接调用会立刻返回、拿不到结果。

## 配置

```jsonc
{
  "base_url": "https://token.sensenova.cn/v1",
  "default_model": "deepseek-flash",

  // adaptive：先避开当前模型连续 429 的账号，再按在途分散；
  // 也保留 round_robin / least_inflight / least_recent / weighted
  "strategy": "adaptive",
  "max_attempts": 8,             // 单个请求最多换几次 Key
  "max_total_wait": 120,         // 单请求总等待预算（秒），0 = 不限
  "acquire_fail_fast": 15,       // 最快可用时刻超过该秒数时立即返回 429，不干等（0 = 关闭）

  "backoff_mode": "exponential", // exponential | fixed（控制台可切换）
  "retry_backoff": 0.5,          // 指数模式起始秒数，按 2 的幂增长
  "max_retry_backoff": 8,        // 指数模式单次退避上限
  "fixed_backoff": 1,            // 固定模式下每次都等这么多秒（默认 1s）

  "rate_control": {
    "mode": "fixed",             // off | fixed | adaptive（全局主动限速）
    "qps": 0.2,
    "min_qps": 0.15,
    "max_qps": 1.5,
    "decrease": 0.85,
    "increase_step": 0.05,
    "recovery_seconds": 8
  },

  "cooldown": {
    "base": 30,                  // 无法识别类型的 429 兜底序列
    "factor": 2,
    "max": 90,

    "rps_pause": 1,              // ★ 账号级 RPS 耗尽的短暂停（秒），不累计、不连坐模型
    "tpm_base": 5,               // ★ 可识别 TPM / 资源池耗尽的首次模型级冷却（秒）
    "tpm_factor": 2,             //   连续命中时 5 → 10 → 20 → 30s
    "tpm_max": 30,

    "jitter": 0.5,
    "invalid_ttl": 600,          // 失效 Key 多久后允许再探一次
    "server_error": 2,
    "model_unavailable": 300     // “模型不在套餐”只冷却当前模型
  },

  // 可用模型白名单：留空 = 全部可用；列出后只有这些模型能被调用，
  // 清单只列出它们，路由层对名单外的请求直接 400 拦截
  "model_filter": {
    "available": ["deepseek-flash", "sensenova-6.8-flash-lite"]   // 精确名或 * 通配
  },

  "accounts": [
    {
      "name": "账号1",
      "api_keys": ["${SENSENOVA_KEY_1}"],   // 支持 ${ENV} 占位符
      "rps_limit": 4,                       // 账号级本地 RPS 闸门（实测上游约 5 req/s）
      "max_concurrency": 16,                // 每把 Key 的最大并发请求数（默认 16）
      "weight": 1
    }
  ]
}
```

**`rps_limit` 是当前最重要的主动闸门。** 2026-12-24 实测上游约 5 req/s/账号，突发超过会立即 `429 rps exhausted`；本地按账号保留 1 秒滑动窗口，默认示例取 4 留余量。`rpm_limit` 仍可作为其它上游的可选 60 秒窗口限制，但当前商汤实测不再受旧的 2 RPM 约束，默认配置已不再填写。

**`cooldown` 已按 429 分型拆开。** `rps_pause` 只暂停账号约 1 秒；`tpm_base/factor/max` 只冷却“账号 + 当前模型”，默认 5→10→20→30s，同账号其它模型不受影响；`base/factor/max` 只给无法识别的 429 兜底。旧版把所有 429 统一按 30→60→90s 冷却整把 Key/账号的做法已废弃。

**`acquire_fail_fast` 决定“等还是立刻认输”。** 当某模型在所有账号上都处于冷却、最快可用时刻仍超过该秒数时，网关立即返回 **429 + `Retry-After`**，而不是继续干等。它只影响本地池不可用时的快速失败，不会把 RPS 的亚秒级暂停误判成长时间不可用。

**`backoff_mode` 决定重试之间等多久。** 两种模式，控制台「运行参数」里可直接切换、改动即生效：

| 模式 | 等待序列（默认值） | 适合 |
|---|---|---|
| `exponential` | 0.5s → 1s → 2s → 4s → 8s（封顶），叠 30% 抖动 | 额度耗尽、越撞越慢的场景，默认 |
| `fixed` | 每次都是 `fixed_backoff`（默认 1s），叠 30% 抖动 | 上游限流窗口很短，只想错开一下、别越等越久 |

**`model_filter.available` 是可用的模型白名单。** 留空表示不限制；配置后控制台与 `/v1/models` 只列出白名单内模型，路由层对名单外模型的请求直接 400 拦截。支持精确名与 `*` 通配。旧版 `model_filter.hidden` 已移除（不再接受该字段），请把想放行的模型写进 `available`。

**已移除的过时功能：**

- `flash_lite_exchange`（“智能一换一”推广池烧点）：依赖已过期的官方积分活动，且会主动放大上游流量；配置里出现该字段会直接报未知字段错误，控制台也不再显示相关表单。
- `model_filter.hidden`：只藏清单不拦截的旧黑名单语义，已由 `available` 白名单替代。
- 已下线模型 `deepseek-v4-flash` / `deepseek-v4.1-flash` / `glm-5.2` / `sensenova-u1.5-lite` 的默认值、示例和逐模型策略。
- `sensenova-6.8-flash` 的本地上下文元数据覆盖：上游现已返回正确的 `1048576`。
- 429 响应里的“鉴权伪装”猜测：当前无效 Key 统一返回 401。

> 💡 默认并发上限仍为 **16**（控制台加 Key 可填 1~256），HTTP 连接池 512。并发高不等于可以绕过账号 RPS；本地 `rps_limit` 与模型级软冷却会一起限流。

> ⚠️ 用全局 `adaptive`（AIMD）限速时，`decrease=0.85` / `recovery_seconds=8` 仍是温和收敛的默认值。但**已知的 RPS / 模型 TPM 429 不再惩罚全局 AIMD**，避免一个账号的局部抖动拖慢整池；只有无法识别类型的 429 才会触发全局降速。

### 配额估算（2026-12-24 复测后）

> **前提：只用你本人有权使用的凭据。**
> 请勿把他人账号的 Key 放进池子，也不要通过批量注册账号放大免费额度 ——
> 那既违反绝大多数服务商的条款，也不是本工具的设计用途。

旧版按“单账号约 1000–2000 output tokens/分钟”估算产能的公式已不适用于当前上游。当前实测更接近：

| 维度 | 当前观察 | 对配置的含义 |
|---|---|---|
| 账号 RPS | 约 5 req/s，边界 4–5 有抖动，超了立刻 `rps exhausted` | 每账号 `rps_limit: 4`，并发请求分散到不同账号 |
| `sensenova-6.8-flash-lite` | 单账号单分钟突发 **18,033** completion tokens 未触发 TPM 拒绝 | 不再需要把 QPS 压到 0.1–0.3 来“省 token” |
| `deepseek-flash` | 小请求几次后就可能 `EndpointTPMExceeded` / `resource pool tpm exhausted`，数秒到数十秒恢复 | 让路由按模型短冷却、换账号/Key 重试，不要封整账号 |
| 模型隔离 | `deepseek-flash` 429 时，同 Key 的 `flash-lite` 仍 200 | 一个模型限流不影响其它模型 |

容量规划优先看**账号数 × 每账号可用 RPS**；对 `deepseek-flash` 这类软限流明显的模型，多账号轮换与短退避比继续加全局 QPS 更有效。输出仍应尽量精简，但不再按旧 TPM 数值做硬公式。

## 限流口径实测

> 2026-12-24 对当前商汤上游的复测完整记录见
> [docs/429-recheck-2026-12-24.md](docs/429-recheck-2026-12-24.md)。
> 这一节保留方法和影响路由的结论；上游策略会变，换时间/换上游请按同样方法重测。

### 第 0 步 · 先看响应头与响应体

当前 429 **不返回** `Retry-After` / `X-RateLimit-*`，只有 `X-Request-Id`。必须读响应体：

```json
{"error":{"message":"rps exhausted","type":"quota_exceeded_error","code":"8"}}
{"error":{"message":"inference exceeds tpm/rpm limit","type":"rate_limit_error","code":"RateLimitExceeded.EndpointTPMExceeded"}}
{"error":{"message":"resource pool instance tpm exhausted","type":"quota_exceeded_error","code":"8"}}
```

注意 `rps` 与 `resource pool tpm` 的 `code` 都是 `"8"`，必须看 `message` / `type`，不能只看 code。

### 第 1 步 · 测 RPS 与作用域

- 同一账号零间隔并发 8 个请求：**5 个 200、3 个立即 429 `rps exhausted`**；6 并发为 5/1，5 并发多数 5/0 或 4/1（边界抖动）。
- 5 个长请求在途时，分别在 +1.2s、+2.4s 追加第 6、7 个：**都 200** → 不是并发数上限，是每秒请求预算。
- 三个账号同时各发 5 个：**15/15 200** → RPS 按账号独立。
- 命中 `rps exhausted` 后约 **0.25s** 重试成功 → 恢复远快于旧版 30s 冷却。
- 同账号顺序 8 个小请求（约 10s 内）全 200 → 旧的本地 `rpm_limit=2` 已明显不符合现实。

### 第 2 步 · 测 TPM / 资源池与模型隔离

- `flash-lite` 单账号并发 5×4096：**全部 200，共 18,033 output tokens**，未触发 TPM 拒绝；并发 8×2048 时 5 个 200（10,240 tokens），另外 3 个是 RPS 429。
- `deepseek-flash` 同 Key 约每 1s 发一个 `max_tokens=16` 小请求：很快出现 `EndpointTPMExceeded`，隔几秒又成功；随后可能出现 `resource pool tpm exhausted`，约 19–58s 后恢复。
- 同 Key 的 `deepseek-flash` 还在 429 时，`sensenova-6.8-flash-lite` 两次都 200 → **TPM/资源池冷却必须按模型隔离**。
- 不同账号在同一时刻对 `deepseek-flash` 的表现不完全一致（部分 429、部分 200），说明资源池/后端容量存在共享，不是“每账号固定 60s 窗口”。

### 第 3 步 · 据此调参

| 参数 | 当前建议 | 原因 |
|---|---|---|
| `strategy` | `adaptive` | 先避开当前模型连续 429 的账号，再按在途分散 |
| `accounts[].rps_limit` | **4** | 上游约 5 req/s/账号，留余量提前削峰 |
| `cooldown.rps_pause` | **1s** | RPS 亚秒级恢复；不累计、不连坐模型 |
| `cooldown.tpm_base` | **5s** | 端点 TPM 数秒内恢复；资源池可能更久，由连续命中逐级退避 |
| `cooldown.tpm_factor` / `tpm_max` | **2 / 30s** | 连续命中 5→10→20→30s，避免一次 429 封死整账号 |
| `rate_control.mode` | `fixed` 或 `off` 均可 | 已知 RPS/TPM 429 不惩罚全局 AIMD；全局 QPS 不再是主要旋钮 |
| `max_attempts` / `max_total_wait` | 保留预算上限 | 软限流可重试，但不能无限挂起 |

> 任何客户端参数都不能突破上游真实额度；本项目只做客户端侧的分型退避、账号轮换与模型隔离。

## 常见问题排查

### 400 `inference request is invalid`（`code: "3"` / `invalid_parameter_error`）

**症状**：Agent 通过网关发请求，上游返回

```json
{"error": {"message": "inference request is invalid",
           "type": "invalid_request_error",
           "code": "invalid_parameter_error"}}
```

有时 `code` 是 `"3"`、message 换成 `invalid arguments` 或 `user content required`。

**先说结论**：**这不是 st-rotator 造成的，是商汤网关对请求体本身的严格校验。**
把同一份请求体**直连**上游，会得到**一模一样**的 400；网关只是如实透传。
实测对比（2026-10-30，当时默认 `deepseek-v4-flash`；该模型现已下线，以下为历史记录）：

```
直连上游  HTTP 400 | ('inference request is invalid', 'invalid_request_error', 'invalid_parameter_error')
经网关    HTTP 400 | ('inference request is invalid', 'invalid_request_error', 'invalid_parameter_error')
状态码一致: True      错误三元组一致: True
```

**根因**：Agent 框架（Claude Code / Codex / WorkBuddy 等）用
`{"role": "assistant", "content": null}` 表示"这一轮没有文本、只有工具调用"，
OpenAI 与 DeepSeek 直连都接受，但商汤的 schema 更严：

| 请求体写法 | 商汤 `deepseek-v4-flash`（历史实测） | 说明 |
|---|---|---|
| `{"role":"developer","content":"…"}` | ❌ 400 | **Codex 等新框架常用**，商汤只认 `system` |
| `{"role":"assistant","content":null,"tool_calls":[…]}` | ✅ 200 | 带工具调用时 `null` 合法 |
| `{"role":"assistant","content":null}`（**无** tool_calls） | ❌ 400 | **最常见的坑** |
| `{"role":"assistant"}`（连 `content` 字段都没有） | ❌ 400 | |
| `{"role":"system","content":null}` | ❌ 400 | |
| `{"role":"tool","content":null}`／缺 `content` | ❌ 400 | **工具结果为空时很常见** |
| 历史里**任意一条**中招 | ❌ 400 | 与位置无关 |
| `tool_calls[*].function.arguments` 传**对象**（非 JSON 字符串） | ❌ 400 `invalid arguments` | OpenAI 规范要求字符串 |
| `content` 传数字（如 `123`） | ❌ 400 `invalid arguments` | 必须是字符串或数组 |
| `temperature` 传字符串（如 `"0.7"`） | ❌ 400 `invalid arguments` | 必须是数字 |
| `logprobs` / `top_logprobs` / `metadata` | ❌ 400 | 商汤不支持这些顶层字段 |
| `{"role":"user","content":null}` 或 `""` | ❌ 400 `user content required` | 真的空用户轮，不代为"修复" |
| `temperature` 越界（如 `3`） | ❌ 400 `should be in [0.0, 2.0)` | 数值越界，不代为"修复" |
| `frequency_penalty` 越界（如 `5`） | ❌ 400 `should be in [-2, 2]` | 同上 |

> ⚠️ 网上有资料说商汤还拒收 `response_format`、`thinking`、`tool_choice: "auto"`、
> 多条 `system` 消息、`tools[*].function.strict: null` —— 那套结论针对的是
> **`sensenova-6.7-flash-lite`** 等模型。在当时的 **`deepseek-v4-flash`** 上实测这些字段
> **全部 200**，不要照搬那套清洗规则。

**网关侧修复（v2.0.0 起）**：网关在转发前做**语义等价**的规范化
（`st_rotator/proxy.py` 的 `sanitize_messages()` / `sanitize_params()`），
所有接入的 Agent 自动免疫，无需逐个改客户端：

* `developer` 等未知角色 → 映射成等价的 `system`；
* `assistant` / `system` / `tool` 消息的 `content` 为 `null` 或缺失 → 补成 `""`；
* 带 `tool_calls` 的 `assistant` **保持 `null` 不动**（商汤接受，改动反而有风险）；
* `tool_calls[*].function.arguments` 传了对象 → 序列化成 JSON 字符串；
* `content` 传了数字/布尔 → 转成字符串；
* `temperature` / `top_p` / `frequency_penalty` / `presence_penalty` 传了字符串 → 转成数字；
* 摘掉 `logprobs` / `top_logprobs` / `metadata`。

**刻意不代改**的三类（改了就是把错误往后推，甚至篡改用户意图）：
`user.content` 为 `null`/空串（确实是非法请求）、数值**越界**（`temperature=3`、
`frequency_penalty=5`，上游报错信息已很明确）、`developer` 之外的其他未知 role。

修复前后实测（逐例直连真实上游，2026-10-30）：

| 形态 | 修复前 | 修复后 |
|---|---|---|
| `role: "developer"` | 400 | **200** ✅ |
| `assistant.content: null`（无 tool_calls） | 400 | **200** ✅ |
| `assistant` 缺 `content` 字段 | 400 | **200** ✅ |
| `system.content: null` | 400 | **200** ✅ |
| `tool.content: null` / 缺 `content` | 400 | **200** ✅ |
| 多轮历史中间的 `content: null` | 400 | **200** ✅ |
| `arguments` 传对象 | 400 | **200** ✅ |
| `content` 传数字 | 400 | **200** ✅ |
| `temperature` 传字符串 | 400 | **200** ✅ |
| `assistant.content: null` + `tool_calls` | 200 | 200（保持不动）✅ |
| 多模态 `content` 数组 | 200 | 200（保持不动）✅ |

**自己排查时怎么确认**：把网关日志里的原始请求体复制出来，用同一个 Key
**直连**打一次 —— 能复现就说明与网关无关，是请求体某处不合商汤的 schema。
最小复现用例：

```bash
curl https://token.sensenova.cn/v1/chat/completions \
  -H "Authorization: Bearer $SENSENOVA_KEY" -H 'Content-Type: application/json' \
  -d '{"model":"deepseek-flash","messages":[
        {"role":"user","content":"hi"},
        {"role":"assistant","content":null}]}'
```

### 429：先看响应体是哪一种

2026-12-24 复测当前上游有三类 429（详见 [限流口径实测](#限流口径实测)）：

| 响应体关键信息 | 类型 | 网关行为 |
|---|---|---|
| `rps exhausted`（`quota_exceeded_error`，code `"8"`） | 账号级 RPS 瞬时耗尽 | 账号暂停约 1s，不累计失败、不连坐其它模型；本地 `rps_limit` 提前削峰 |
| `inference exceeds tpm/rpm limit` / `EndpointTPMExceeded` | 端点 TPM 软耗尽 | 只冷却“账号 + 当前模型”，默认 5s 起，连续命中逐级退避 |
| `resource pool instance tpm exhausted`（同样是 code `"8"`） | 共享资源池 TPM 软耗尽 | 同上；换账号/Key 可能立即成功，资源池恢复可能要数十秒 |

这三类都没有 `Retry-After` 响应头。旧版把 429 当成“租户级固定 60s 窗口、统一冷却整账号”的做法已废弃；现在 `deepseek-flash` 的 429 期间，同 Key 的 `sensenova-6.8-flash-lite` 仍可正常调用。若请求最终仍失败，网关会按 `acquire_fail_fast` / 等待预算返回 429 或错误，不会无限挂起。

### `content` 返回空串

`deepseek-flash` 是推理模型，`reasoning_content` 与 `content` **共用
`max_tokens` 预算**：预算被思考过程吃光时 `content` 就是空的（`finish_reason: "length"`）。
把 `max_tokens` 调到 **500 以上**；网关检测到这种空回复时也会打一条警告日志。

## 注意事项

- **默认只监听 `127.0.0.1`。** 改成 `0.0.0.0` 等于同网段任何人都能用你的凭据，
  同时也会构成"许可他人使用"，可能违反你所使用的服务条款。
- **永远设 `--token`。** 不设口令等于本机任何进程都能白嫖。
- **"模型不在套餐"不会被当成 Key 失效。** 上游返回 `model is not available in the
  current token plan` 这类错误时（常见于请求了当前 Key 套餐里没有的模型），
  Key 本身是好的：网关会换下一把 Key 试试，全部不行就把上游错误原样透传，
  **绝不把 Key 标记失效**。否则 6 把好 Key 会被误判成"凭据失效"、整个池子瘫痪，
  而且切回可用模型也无法恢复（只能等 `invalid_ttl` 或重启）。现在在控制台
  切换默认模型时会顺带复活被误判的失效 Key，切回可用模型即可立即恢复。
- `config.json` 含明文密钥，已加入 `.gitignore`，**不要提交**。推荐用 `${ENV}` 占位符写法。
- 日志里的 Key 一律脱敏（`sk-J79...aZuN`），可以安全外发。
- **控制台页面会明文显示 token**（复制接入片段需要），截图外发前注意避开。
- **用户 Key 不等于管理 Token。** 用户 Key 只能调 API，永远打不开管理页面；管理页面与 `/api/*`
  只认 `--token`。签发用户 Key 后若仍未设 `--token`，控制台会给出醒目提示。
- `subkeys.json` 含用户 Key 明文密钥，与 `config.json` 同级存放，同样**不要提交 / 外发**；
  删除某个用户 Key 后，其历史用量明细仍保留在该文件中（用作审计）。
- `deepseek-flash` 是推理模型，`reasoning_content` 与 `content` 共用 `max_tokens` 预算，
  **建议不低于 500**，否则 `content` 会返回空串。

## 合规与免责声明

### 凭据使用

- **只使用你本人有权使用的凭据。** 请勿把他人的 API Key 放进池子 ——
  多数服务条款都明确禁止账号借用、出租、转让或以其他方式许可他人使用。
- **不要通过批量注册账号来放大免费额度。** 这不属于本工具的设计用途。
- **不要把网关暴露给他人。** 默认只监听 `127.0.0.1`；对外提供接入等同于把你的凭据
  许可给他人使用。
- 你对自己如何使用本工具负全部责任，包括遵守你所使用服务的服务条款与当地法律法规。

### 免责

- 本项目是**独立的第三方开源工具**，与商汤科技及任何其他服务商
  **没有任何隶属、合作、赞助或背书关系**。
- 项目名称及文档中出现的服务名、模型名，仅为**说明兼容性**而作的描述性引用，
  相关商标归其各自权利人所有。
- 本工具**不破解、不绕过任何服务商的技术措施**，也不提供任何凭据。
  它只在你提供的凭据之上做客户端侧的**重试、限速与容错**。
- 软件按 MITNC-1.0（MIT + NO CLAUDE）协议「原样」提供，不附带任何明示或默示担保。作者不对使用本工具产生的
  任何后果负责，包括但不限于账号被限制或终止、服务中断、数据或业务损失。
- 商业场景使用前，请自行咨询法律意见。

## 项目结构

```
st_rotator/
├── keypool.py      # ★ 核心：Key 池调度、429 分型、模型级冷却、RPS/RPM 窗口、统计
├── client.py       # ★ 核心：错误分类、轮换重试、流式/原始 chunk 透传
├── proxy.py        # ★ 本地 OpenAI 兼容网关（管理 Token / 用户 Key 双鉴权 + 按用户 Key 记用量）
├── ui.py           # ★ 控制台后端：状态快照、写操作、路由（含用户 Key 管理接口）
├── subkeys.py      # 用户 Key：签发、鉴权、用量统计（subkeys.json）
├── tray.py         # ★ Windows 托盘（纯 ctypes 调 Shell_NotifyIcon）
├── trayicons.py    # 状态图标生成（手工拼 ICO 字节，不需要 Pillow）
├── dashboard.py    # 控制台前端（单文件 HTML，零 CDN 依赖）
├── transport.py    # 零依赖 HTTP 客户端（连接池 + 流式读取）
├── limiter.py      # 固定限速 + AIMD 自适应限速
├── config.py       # 配置加载、校验、${ENV} 展开、定点落盘
├── runtime.py      # 运行环境适配（源码运行 vs PyInstaller 打包：路径、默认配置、首启生成）
├── logs.py         # 日志环形缓冲 + 文件轮转
├── cli.py          # 命令行
└── demo.py         # 内置模拟上游

packaging/          # 打包（单 exe：build.py 构建脚本、entry.py 入口、st-rotator.spec、图标与版本资源）
```

## 环境要求

- **exe 版无需 Python**：解压即用，见上文「Windows 免安装（推荐）」。
- **源码运行需 Python 3.10+**（用到了 `X | Y` 类型语法）
- 无任何第三方依赖，无需 `pip install`；仅自行构建 exe 时需要 `pyinstaller`

## 历史版本

- **v4.0.0（当前）· 2026-12-24 429 复测、路由重构与控制台改版**：
  - 重新实测当前上游：账号 RPS 约 5 req/s；`EndpointTPMExceeded` 与 `resource pool instance tpm exhausted` 是模型级软限流；无效 Key 已返回 401；旧 `rpm_limit=2` / 固定 60s 窗口 / 统一 30→60→90s 冷却过时。详见 [复测记录](docs/429-recheck-2026-12-24.md)。
  - 429 细分为 `rps` / `tpm` / `pool_tpm` / `unknown`，RPS 只做账号级约 1s 暂停，TPM/资源池只冷却“账号 + 当前模型”（5→10→20→30s），同账号其它模型继续可用；已知 429 不再惩罚全局 AIMD。
  - 新增账号级 `rps_limit` 本地削峰（示例默认 4）；默认调度策略改为 `adaptive`，优先避开当前模型连续 429 的账号，再按在途分散。
  - 移除 `flash_lite_exchange`（推广池烧点）、`model_filter.hidden`、已下线模型的策略/默认值、`sensenova-6.8-flash` 本地元数据覆盖和 429 鉴权猜测。默认模型更新为 `deepseek-flash`。
  - **控制台改版**：深色侧栏导航 + 概览 / 接入与模型 / Key 池 / 用户与用量 / 运行参数五个独立视图；新增 KPI 图标、实时日志终端、统一表单/表格/状态样式、亮暗主题与窄屏适配，移除原单页堆叠布局的冗余留白。
  - 离线回归新增 `tests/test_rate_limit_routing.py`；同步更新模型策略、配置示例与文档。
- **v3.1.0**：**支持生图模型与 `/v1/*` 通用接口原样透传（同步自 `dsh-sensenova-pool` v1.3.0）。**
  - **生图与 `/v1/*` 通用透传**：除 `/v1/chat/completions` 与 `/v1/models` 外，现完整支持 `sensenova-u1.5-lite` 等生图模型使用的 `/v1/images/generations`、`/v1/images/edits`、`/v1/images/variations` 及其他合法 `/v1/*` 端点（支持 `GET` / `HEAD` / `POST` / `PUT` / `PATCH` / `DELETE`），均走多 Key 轮换池。
  - **原样请求体与多格式兼容**：透传路径直接转发原始字节与 `Content-Type`，同时兼容商汤 JSON（`images` / `image_url` / `watermark` / `prompt_extend` 等）与 `multipart/form-data` 二进制表单上传，不经对话请求体清洗；响应原样透传状态码、二进制内容、HEAD/204 与 `text/event-stream` 流式数据（请求体上限提升至 64 MiB）。
  - **生图独立超时保护**：`/v1/images/*` 默认单次上游读超时至少 **180 秒**（可通过配置项 `image_timeout` 覆盖），避免高分辨率生图/图生图被对话默认的 60 秒超时误杀并触发重复重试。
  - **路径安全边界校验**：严格校验拼接后的上游 URL 同源且不越出 `base_url` 基准路径，拦截 `..`、`%2e%2e`、`//`、非法 `%` 编码、控制字符与非 `/v1/*` 路由，离线回归见 `tests/test_passthrough_images.py`。
- **v3.0.1**：**同步上游模型的真实参数限制，修掉一批「本来合法却被 400」的请求。**
  商汤的合法参数是**按模型**判定的，不是全局一张表，所以本版把策略做成「按最终模型查表」：
  * `glm-5.3` 的 `reasoning_effort` 只认 `low / high / max`：`xhigh` 由最高档承接，
    `none / off / minimal / medium` 就近落到 `low`；其余已验证模型按各自词表归位，
    **未知模型一律不改**（没有实测依据就不猜，避免掩盖上游的真实报错）。
  * `kimi-k3` 的 `temperature` 只有 `1` 合法：已传且不等于 `1` 时纠正，**没传就不补**。
  * `sensenova-6.8-flash` 的上下文元数据纠偏为 **1M**（上游误报 256K，实测
    `1,047,536` tokens 仍成功）；Flash-Lite 实测确实是 256K，保持不变。控制台、
    `/v1/models`、`/anthropic/v1/models` 三处口径一致。
  策略只作用于 OpenAI 聊天参数，**不碰 Anthropic 的 `thinking`，也不套到
  embeddings / responses 等透传端点**；元数据纠偏只影响「上层应用怎么算窗口」，
  不会扩大上游真实上限，也不改写请求里的 `max_tokens`。
  离线回归：`python -B tests/test_model_policy.py`。
- **v3.0.0**：**新增 Anthropic Messages 端点（独立前缀 `/anthropic`）—— 大版本更新。**
  在此之前网关只服务 OpenAI 兼容客户端；现在 **Claude Code 等 Anthropic 生态客户端可以直接接入**，
  两条链路共用一个 Key 池。
  把上游的 `/v1/messages` 也纳入 Key 轮换与 429 消化：非流式与流式（`message_start` /
  `content_block_delta` / `message_stop` 具名事件原样透传）、Anthropic 形状错误体、
  `x-api-key` 与 `Bearer` 双认证、`thinking` 块透传、Anthropic 侧请求体清洗
  （`content:null` / `system:null` / 数值字符串）。控制台「网关接入信息」同时给出两条链路
  地址，速贴片段新增 `Anthropic / Claude` 页签。
  同时修掉一个**严重的凭据泄漏 bug**：
  调用方用来访问网关的 `x-api-key` / `authorization` 以前会被透传给上游，导致上游同时
  收到「池 Key」和「网关 token」而返回 `401 Forbidden`，进而把一整池好 Key 误判失效
  （只能等 `invalid_ttl` 或重启）。另修正 403 分类：非凭据文案的 403 不再判失效。
- **v2.0.1**：**补齐 400 的清洗规则。** v2.0.0 只处理了 `content: null`，
  实测仍有一批写法会 400，本版全部覆盖：`role: "developer"`（Codex 等新框架常用）
  → 映射成 `system`、`tool` 消息的 `content: null`、`tool_calls[*].function.arguments`
  传对象（序列化成 JSON 字符串）、`content` 传数字（转字符串）、
  `temperature` 等数值参数传字符串（转数字）。详见
  [常见问题排查](#400-inference-request-is-invalidcode-3--invalid_parameter_error)。
- **v2.0.0**：**修复 Agent 接入必现的 400 `inference request is invalid`。**
  根因是商汤网关的 schema 比 OpenAI 官方严：Agent 表达"这一轮只有工具调用"的
  `{"role":"assistant","content":null}`（无 `tool_calls`）会被判 400，直连同样复现。
  网关在转发前做**语义等价规范化**（`null`/缺失的 `assistant`·`system` `content`
  → `""`，带 `tool_calls` 的保持不动，摘掉 `logprobs`/`metadata`），
  所有接入的 Agent 自动免疫。
- **v1.7.0**：控制台新增**指数/固定退避**切换（固定模式默认 1s 可调）；
  冷却序列改为 **30s → 60s → 90s** 递增；「对外子 Key」栏目更名**用户**，
  Key 池状态显示归属用户、右上角汇总「正在尝试」的用户名。
- **v1.6.1**：可用模型改为**下拉多选**（可搜索、全选/清空、勾选不被打断）。
- **v1.6.0**：模型过滤改为**可用白名单**并真实拦截；Key 池新增在途状态；发布件改裸 exe。
- **v1.4.0**：合并为**单个** `st-rotator.exe`（windowed，约 9 MB），双击即托盘 + 控制台；
  零配置首启（自动生成空 Key 的 `config.json`，Key 在控制台里添加）。
- **v1.3.0**：旧的双 exe 形态 —— `st-rotator.exe`（控制台/CLI 版）+ `st-rotator-tray.exe`（无黑窗托盘版），
  首启需手工编辑配置并填 Key。已不再发布，如需旧行为请用对应 tag 的源码自行构建。

## License

[MITNC-1.0](LICENSE)（MIT + NO CLAUDE）
