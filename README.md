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
[![Release](https://img.shields.io/badge/release-v3.1.0-blue.svg)](https://github.com/Phoeky/st-rotator/releases/tag/v3.1.0)

> 📦 **Windows 用户**：[下载 `st-rotator-3.1.0-win64.exe`](https://github.com/Phoeky/st-rotator/releases/download/v3.1.0/st-rotator-3.1.0-win64.exe) —— 单个 exe 直接运行，无需解压，无需安装 Python、无需先配 Key。

![控制台](docs/console.png)

---

## 它解决什么问题

大模型服务的限流策略通常是动态的、不透明的。上游一旦开始返回 429，
最直接的后果不是"慢"，而是**请求失败**和**尾延迟爆炸**。

本工具的目标是让上层应用在限流期间**保持可用**：

| 问题 | 现象 | 本工具的处理 |
|---|---|---|
| **限流口径不透明** | 429 何时出现无法预判；有的服务按**请求数**限，有的按 **token 量**限 | 主动限速（固定 / AIMD）+ **按实测窗口长度冷却**，把 429 在网关内部消化 |
| **错误分类不清晰** | 有的网关用 429 表达鉴权失败，简单的"遇 429 就重试"会在坏凭据上空转 | 解析响应体，区分"暂时限流"与"凭据失效"，分别处理 |
| **尾延迟爆炸** | 无限重试导致单个请求挂几分钟 | 单请求等待预算（`max_total_wait`），超预算立刻失败，把延迟上限钉死 |

**核心设计取向：先把限流口径测出来，再决定调哪个旋钮。**

限流参数里最容易被调错的是 QPS。如果上游实际是按 **token 量**限流的，
那么把 QPS 从 `0.3` 调到 `0.1` 对失败率**毫无改善** —— 请求频率根本不是瓶颈，
限速器降速只是在对着一个它没造成的现象做反应。真正该调的是**冷却时长**：
上游的恢复窗口有多长，冷却就该有多长。

撞到 429 时，本工具会**降低**发往上游的速率，而不是立刻换一把 Key 继续冲。
把 429 在网关内部消化掉，成功率、延迟、429 次数都能显著改善，
同时对上游更友好 —— 这既是工程上的更优解，也是更稳妥的用法。

具体的实测方法、数字和调参结论见 [限流口径实测](#限流口径实测)。

## 特性

- **零第三方依赖** —— 纯 Python 标准库实现，`clone` 完就能跑，内网 / 容器 / 离线机器都不挑
- **本地 OpenAI 兼容网关** —— 上层只看到一个稳定端点，限流、冷却、Key 轮换全部在内部消化
- **本地 Anthropic Messages 网关** —— 独立 `/anthropic` 前缀，`Claude Code` 等 Anthropic 生态客户端可直接接入，与 OpenAI 链路共用同一个 Key 池
- **图形控制台** —— 看池子状态、加 / 删 / 体检 Key、切换模型、复制接入片段、看实时日志
- **系统托盘（Windows）** —— 图标颜色即健康度，双击开控制台，右键可操作
- **用户 Key** —— 签发多把独立对外凭据，按用户 Key 统计输入 / 输出 token 与缓存命中；用户 Key 只能调 API，无法访问管理页面
- **配置热更新** —— 控制台里改完立即生效并落盘，不需要重启任何东西

## 商汤模型兼容规则

OpenAI 聊天入口（含 Python 客户端、默认模型与流式请求）按最终模型应用兼容策略：

- `glm-5.3` 只接受 `low / high / max`：`xhigh → max`，`none / off / minimal / medium → low`。其他已验证模型按各自词表归位，不做全局档位替换；未知模型保持原样。已知模型的无效档位字段会被移除。
- `kimi-k3` 的 `temperature` 只有 `1` 合法：已传且非 `1` 时纠正，未传不补。其他模型温度不变。
- 控制台及 OpenAI / Anthropic 模型列表统一将 `sensenova-6.8-flash` 的上下文元数据纠正为 `1048576`，Flash-Lite 仍为 `262144`。依据为源项目 2026-11-17 的实测记录；上游真实限制变更时需复验。这只纠正元数据，不会扩大真实窗口或改写请求的 `max_tokens`。

上述请求参数策略不应用于 Anthropic Messages 或其他透传 API，不转换 Anthropic `thinking`；窗口/输出上限设置面板暂不提供。

离线回归：`python -B tests/test_model_policy.py`（无需真实 Key，不请求真实上游）。

## 快速开始

### Windows 免安装（推荐）

从 [Releases](https://github.com/Phoeky/st-rotator/releases/tag/v3.1.0) 下载 **[`st-rotator-3.1.0-win64.exe`](https://github.com/Phoeky/st-rotator/releases/download/v3.1.0/st-rotator-3.1.0-win64.exe)**，放到**有写权限**的目录直接双击即可，**不需要安装 Python**：

| 文件 | 用途 |
|---|---|
| `st-rotator-3.1.0-win64.exe` | 唯一的 exe（约 9 MB）。双击 = 托盘 + 网关 + 自动打开控制台；带子命令 = 命令行工具。示例配置见仓库里的 `config.example.json`，文档见本 README |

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
| 模型名 | `deepseek-v4-flash`（或其他已支持的模型） |

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8899/v1", api_key="<本地口令>")
resp = client.chat.completions.create(
    model="deepseek-v4-flash",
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
    model="deepseek-v4-flash",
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
  -d '{"model":"deepseek-v4-flash","max_tokens":256,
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
| `--version` / `-V` | 打印版本号（exe 版输出 `st-rotator 3.1.0`） |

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
  "default_model": "deepseek-v4-flash",

  "strategy": "round_robin",     // round_robin | least_inflight | least_recent | weighted
  "max_attempts": 8,             // 单个请求最多换几次 Key
  "max_total_wait": 120,         // 单请求总等待预算（秒），0 = 不限
  "acquire_fail_fast": 15,       // 最快可用时刻超过该秒数时立即返回 429，不干等（0 = 关闭）

  "backoff_mode": "exponential", // exponential | fixed（控制台可切换）
  "retry_backoff": 0.5,          // 指数模式起始秒数，按 2 的幂增长
  "max_retry_backoff": 8,        // 指数模式单次退避上限
  "fixed_backoff": 1,            // 固定模式下每次都等这么多秒（默认 1s）

  "rate_control": {
    "mode": "fixed",             // off | fixed | adaptive
    "qps": 0.2,                  // fixed 的目标速率；adaptive 的初始速率
    "min_qps": 0.15,
    "max_qps": 1.5,
    "decrease": 0.85,            // 撞 429 时的乘性衰减系数（仅 adaptive）
    "increase_step": 0.05,
    "recovery_seconds": 8        // 距离上次 429 多久才允许提速（仅 adaptive）
  },

  "cooldown": {
    "base": 30,                  // ★ 首次冷却秒数（默认 30s）
    "factor": 2,                 // 连续 429 时翻倍 → 30s → 60s → 90s
    "max": 90,                   // 单次冷却上限
    "jitter": 0.5,
    "invalid_ttl": 600,          // 失效 Key 多久后允许再探一次
    "server_error": 2
  },

  // 可用模型白名单：留空 = 全部可用；列出后只有这些模型能被调用，
  // 清单只列出它们，路由层对名单外的请求直接 400 拦截
  "model_filter": {
    "available": ["deepseek-v4.1-flash", "some-vendor-*"]   // 精确名或 * 通配
  },

  "accounts": [
    {
      "name": "账号1",
      "api_keys": ["${SENSENOVA_KEY_1}"],   // 支持 ${ENV} 占位符
      "rpm_limit": 2,                       // ★ 该账号每分钟最多几次，按实测额度填
      "max_concurrency": 16,                // 每把 Key 的最大并发请求数（默认 16）
      "weight": 1
    }
  ],

  // 智能一换一：账号因「套餐额度耗尽」冷却时，自动用该账号并发烧推广池模型
  //（长文+大图），按官方活动「1 推广池积分换 1 通用池积分」加速回补。
  // 控制台「运行参数」里有开关和参数表单，改动即生效并落盘。
  "flash_lite_exchange": {
    "enabled": false,             // 总开关
    "model": "sensenova-6.8-flash-lite",
    "concurrency": 2,
    "requests_per_trigger": 4,
    "min_interval_s": 300,        // 同账号触发最小间隔
    "long_text_max_tokens": 1024,
    "image_enabled": true,
    "image_size": 512,
    "max_workers": 8              // 全局最多同时烧点的账号数
  ]
}
```

**`rpm_limit` 是账号级配额**：同一账号下的多把 Key 共享同一个 60 秒窗口，撞到上限时整个账号一起停（避免同账号的多把 Key 连环送死）。所以这里填的是**账号总配额**，不要再除以 Key 数量 —— 除以 Key 数量是旧的「每把 Key 各自一个窗口」语义，会让闸门被收窄 N 倍。

**`acquire_fail_fast` 决定"等还是立刻认输"。** 当池子里所有 Key 都在冷却（如套餐额度耗尽、整体 429）时，`acquire()` 会按 `acquire_timeout` 一直等下去——额度耗尽的场景下所有 Key 的冷却往往长达数分钟，干等会把单个请求的首字延迟拖到几十秒甚至超时。设了 `acquire_fail_fast`（秒）后，若「最快可用时刻」仍大于该值，网关立即返回 **429 + `Retry-After`**，让上层立刻改道，而不是傻等。默认 `15`；不想快速失败可设 `0` 恢复旧行为。

> ⚠️ 这是"本地池子不可用"时的快速失败，不影响正常限流路径。它把「全部 Key 都不可用」从上游故障（502）降级成可重试的限流（429），上层按 429 处理即可。

**`backoff_mode` 决定重试之间等多久。** 两种模式，控制台「运行参数」里可直接切换、改动即生效：

| 模式 | 等待序列（默认值） | 适合 |
|---|---|---|
| `exponential` | 0.5s → 1s → 2s → 4s → 8s（封顶），叠 30% 抖动 | 额度耗尽、越撞越慢的场景，默认 |
| `fixed` | 每次都是 `fixed_backoff`（默认 1s），叠 30% 抖动 | 上游限流窗口很短，只想错开一下、别越等越久 |

两种模式都带 30% 以内的随机抖动，避免多进程/多并发同时苏醒又同时撞墙。切换 `fixed` 时，指数模式的 `retry_backoff` / `max_retry_backoff` 不起作用；切回 `exponential` 立即恢复原序列。

**`model_filter.available` 是可用的模型白名单。** 有些上游会在 `/v1/models` 里列出实际跑不通或极不稳定的模型（例如商汤的 `deepseek-v4.1-flash`），自己或上层 agent 一旦选中就会反复失败。旧版 `model_filter.hidden` 只能把它们"藏"出清单（且不拦显式请求）；`available` 反过来用**白名单**：留空（默认）不限制；配进 `available` 后，**控制台选择器和网关透传的 `/v1/models` 只列出白名单内的模型**，同时**路由层对点名名单外模型的请求直接返回 400 拦截，不再转发给上游**——是真封锁，不是只藏不拦。支持精确名与 `*` 通配，例如 `"deepseek-v4.1-*"`；控制台模型清单下方会显示"已启用可用模型白名单，拦截 N 个不可用模型"。**在控制台「默认模型」卡片里直接勾选**：模型清单下方有可用模型多选框（可「全选 / 清空 / 应用」），改动立即生效并落盘到 `config.json` 的 `model_filter.available`。

> 旧配置文件里的 `model_filter.hidden` 会被**忽略**（语义与白名单相反，无法安全转换），相当于不限制；请把想放行的模型改写进 `available`。请求未点名模型时按默认模型判断，默认模型不在白名单内同样会被 400 拦截。

> 💡 **v1.6.0 起：冷却起算点改为"在途结束"。** 撞上游 429 时，如果这把 Key 还有在途请求没返回，冷却窗口**不**立即起算——先记下本次冷却时长，等这把 Key 的占用（在途）全部归零后才开始计时，请求本身占用的时间不会白耗冷却窗口；期间该 Key 也不会被调度到。另外每把 Key 的默认并发从 4 提到 **16**（控制台加 Key 可填 1~256），HTTP 连接池随之扩到 512，可以更充分地吃满多把 Key 的吞吐。

> ⚠️ **`cooldown.base` 是最容易调错、也最该调的一个参数 —— 它应该 ≈ 上游的限流恢复窗口。**
> 默认按「30s → 60s → 90s」的递增序列（`base=30`、`factor=2`、`max=90`）设计：
> 第一次撞墙停 30s 就能再试，连续撞墙才逐级拉长，避免一次 429 就把 Key 长时间封死。
> 填小了会让一把已经撞墙的 Key 在几秒后被反复重试，全是白打的请求，
> 实测能把重试放大 **3 倍以上**，成功率反而更低（详见 [限流口径实测](#限流口径实测)）。

> ⚠️ **`rpm_limit` 填太大等于这个闸门不存在。** 如果你填 `30` 而上游真实额度只有 `2`，
> 那么池子永远不会拦，只会把 429 留给上游去回。按实测额度填。

> ⚠️ 用 `adaptive` 模式时**不要改小 `decrease`、也不要把 `recovery_seconds` 调大。**
> `0.85` / `8` 是实测调出来的：改成 `0.6` / `20` 会让速率触底爬不回来，吞吐掉到原来的三分之一。
> 但如果上游是按 token 量限流，AIMD 控制的就是错的变量 —— 这种情况请改用 `fixed`。

### 配额估算

> **前提：只用你本人有权使用的凭据。**
> 请勿把他人账号的 Key 放进池子，也不要通过批量注册账号放大免费额度 ——
> 那既违反绝大多数服务商的条款，也不是本工具的设计用途。

**先测口径，再算产能。** 很多 OpenAI 兼容端点（包括商汤日日新）的实际限制是
**每分钟 output tokens（TPM）**，而不是每分钟请求数（RPM）。
这种情况下产能与「单次输出多大」直接挂钩：

```
可持续 req/s = 账号数 × 单账号额度(tokens/min) ÷ 单次输出(tokens) ÷ 60
```

实测商汤日日新的单账号额度约 **1000~2000 output tokens/分钟**，按 1500 估算，
6 把 Key 的产能随单次输出大小的变化：

| 单次输出 | 可持续速率 | 典型场景 |
|---|---|---|
| 300 tokens | 0.50 req/s | 短问答、分类、信息抽取 |
| 500 tokens | 0.30 req/s | 短代码片段、摘要 |
| 750 tokens | 0.20 req/s | 中等 HTML 片段 |
| 1000 tokens | 0.15 req/s | 整页 HTML / 长文 |
| 2500 tokens | 0.06 req/s | 大文件生成 |

> **降输出比加 Key 更划算。** 让上层 agent 输出 diff/patch 而不是整个文件，
> 产能立刻翻几倍，而且不增加凭据数量。

在合规使用自有凭据的前提下，按下面的方式估算所需 Key 数：

```
所需 Key 数 ≈ 峰值请求数/分钟 ÷ 单把 Key 的实测可用速率 × 1.5（安全余量）
```

| 场景 | 峰值调用量 | 建议 Key 数 |
|---|---|---|
| 个人轻量 | ~2 req/min | 2 把 |
| 单人 Agent | ~5 req/min | 3~4 把 |
| 3~5 人小团队 | ~15 req/min | 8~10 把 |
| 20 人团队 | ~60 req/min | 25~30 把 |

> 上表按「单次输出 ≤500 tokens」估算。接 Agent 类应用要按工具调用循环估：
> 一个用户回合可能触发 5~20 次模型调用，远高于聊天场景。
> 如果单次输出动辄上千 tokens，请用上面的公式重新算 —— Key 数要多得多。

**如果加了 Key 吞吐仍然上不去**，先按 [限流口径实测](#限流口径实测) 的方法测一遍口径：
瓶颈可能不在凭据数量，而在上游按账号独立的 token 额度。这种情况下
**降低单次输出或错峰使用**比继续加 Key 有效。

## 限流口径实测

> 这一节是**方法 + 实测数字**。换一个上游时照这个流程重测一遍，比凭感觉调参有效得多。

### 为什么不能靠猜

判断"该不该调 QPS"，只需要一个数：**你实际发往上游的请求速率**。

```
实际上游尝试速率 = upstream_attempts ÷ uptime_seconds     # 见 GET /stats
```

把它和限速器的设定值比。如果实测值**远低于**设定值，说明**限速器从未成为瓶颈** ——
它每次降速都是在对一个它没造成的现象做反应。此时调 QPS 不会改善任何指标。

### 四步探测法

**第 0 步 · 先看有没有现成答案**

```bash
curl -si -H "Authorization: Bearer $KEY" https://<host>/v1/models | head -30
```

找 `x-ratelimit-*` / `retry-after` 响应头，有就直接读。很多网关什么都不返回
（商汤只返回 `X-Request-Id`），那就只能行为探测。同时把 429 的**响应体原文**打出来 ——
措辞本身就是线索（`tpm/rpm limit` 还是 `insufficient_quota`）。

**第 1 步 · 排除 RPM / RPS**

同一批 Key 各发 1 次极小请求（`max_tokens=8`），**零间隔**。

- 全 200 → RPM/RPS 不是瓶颈，别再调 QPS
- 出现 429 → 按请求数限流，去看 `retry_after`

**第 2 步 · 定位 TPM**

先让一个账号生成一大段文本，**紧接着零间隔**用其余账号各发一次极小请求。

- 其余账号大量 429 → 额度**共享**（同账号多 Key / 同 IP 级限流）
- 其余账号基本正常 → 额度**按账号独立**

**第 3 步 · 单账号自证 + 测恢复窗口（最关键的一组）**

只用一个账号，按顺序执行，记录每一步的状态码：

```
2 次极小请求            → 基线
1 次大生成（如 2000 tokens）
紧接着 3 次极小请求      → 看第几次 429
等 65 秒
再 3 次极小请求          → 看是否完全恢复
```

大生成后立刻 429、65 秒后全恢复 → **确认是 TPM + 60 秒滚动窗口**。
65 秒后仍 429 → 不是分钟级窗口，可能是日配额耗尽，得换思路。

**第 4 步 · 量化单账号容量**

同一账号**零间隔**连发「业务真实大小」的请求，打到第一次 429 为止，
累计 `usage.completion_tokens`。**这个累计值就是单账号额度**，代入上面的产能公式。

### 实测结果（商汤日日新，2026-09-15）

| 实验 | 做法 | 结果 |
|---|---|---|
| 排除 RPM | 6 把 Key 零间隔各发 1 次极小请求 | **6/6 全 200**（0.6 req/s 突发） |
| 跨账号影响 | 账号1 生成 2500 tokens 后打其余 5 把 | 4/5 成功 → 额度**按账号独立** |
| 单账号自证 | 大生成 → 连发 3 次 → 等 65s → 再连发 3 次 | 200,**429,429** → 65s 后 **200,200,200** |
| 量化容量 | 账号6 连发千 token 级请求 | 第 1 次成功，**第 2 次立刻 429** |

**结论**

- 限制是 **TPM（每分钟 output tokens）**，不是 RPM
- 单账号额度 **≈1000~2000 tokens/分钟**，且**各账号不一致**（实测 1000 vs 2024）
- 撞墙后 **60 秒完全恢复**
- 429 响应体统一为 `{"error":{"message":"inference exceeds tpm/rpm limit",...}}`
- 上游**不返回任何限流响应头**，只能行为探测

### 调参结论

| 参数 | 怎么定 | 为什么 |
|---|---|---|
| `cooldown.base` | 默认 **30s**，配 `factor=2`/`max=90` 得 30→60→90s | 填 3s 会让撞墙的 Key 在几秒后被反复重试，白打 5 次才停满窗口 |
| `rpm_limit` | **单账号额度 ÷ 单次输出**（账号级总配额，勿再除以 Key 数） | 填 30 而真实额度是 2，这个闸门等于不存在 |
| `rate_control.qps` | 按产能公式算 | 别拍脑袋 |
| `rate_control.mode` | 上游按 TPM 限流时用 `fixed` | AIMD 调的是 QPS 而瓶颈是 token 量，控制变量错了 |
| 单次输出大小 | **尽量小** | 产能与输出 token 数成反比，这是最大的杠杆 |

> 按这套参数（商汤 6 把 Key）：重试放大**预期**从 3.25× 降到接近 1×，
> 那些白打的 429 不再发生，客户端等待时间大幅下降。
> 注意这**不提升峰值吞吐** —— 峰值由上游额度决定，任何客户端参数都突破不了。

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
实测对比（2026-10-30，`deepseek-v4-flash`）：

```
直连上游  HTTP 400 | ('inference request is invalid', 'invalid_request_error', 'invalid_parameter_error')
经网关    HTTP 400 | ('inference request is invalid', 'invalid_request_error', 'invalid_parameter_error')
状态码一致: True      错误三元组一致: True
```

**根因**：Agent 框架（Claude Code / Codex / WorkBuddy 等）用
`{"role": "assistant", "content": null}` 表示"这一轮没有文本、只有工具调用"，
OpenAI 与 DeepSeek 直连都接受，但商汤的 schema 更严：

| 请求体写法 | 商汤 `deepseek-v4-flash` | 说明 |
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
> **`sensenova-6.7-flash-lite`** 等模型。在 **`deepseek-v4-flash`** 上实测这些字段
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
  -d '{"model":"deepseek-v4-flash","messages":[
        {"role":"user","content":"hi"},
        {"role":"assistant","content":null}]}'
```

### 429 `inference exceeds tpm/rpm limit`

商汤的 429 是**租户级共享滑动窗口**，换 Key、换模型都解不开（详见
[限流口径实测](#限流口径实测)）。网关内部会轮换 Key 并按其恢复窗口冷却，
冷却期间请求在池里排队等释放——所以"变慢"通常是在等窗口恢复，不是卡死。
按实测额度配好 `rpm_limit` 与 `rate_control`，比事后重试更有效。

### `content` 返回空串

`deepseek-v4-flash` 是推理模型，`reasoning_content` 与 `content` **共用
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
- `deepseek-v4-flash` 是推理模型，`reasoning_content` 与 `content` 共用 `max_tokens` 预算，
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
├── keypool.py      # ★ 核心：Key 池调度、冷却、RPM 窗口、统计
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

- **v3.1.0（当前）**：**支持生图模型与 `/v1/*` 通用接口原样透传（同步自 `dsh-sensenova-pool` v1.3.0）。**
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
