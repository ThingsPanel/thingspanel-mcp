# ThingsPanel MCP · 社区版 v1.4.11

Mac 原生包未部署通知服务，mac 模式会跳过 19 个通知工具。

当前源码为 MCP 0.3.1.dev0。请按下方命令从源码安装，已发布的 0.3.0 wheel 不含本次网关适配。

独立客户端连接 Linux Docker 网关时设置 `THINGSPANEL_ENCORE_GATEWAY=1`。连接 Apple Silicon Mac 原生包时设置 `THINGSPANEL_ENCORE_GATEWAY=mac`，入口为 `http://127.0.0.1:54817`。直连 Encore 服务时请取消该变量。详见[社区扩展与网关配置](docs/community-cli.md)。

## 社区托管接入

需要包含 MCP 服务的配套安装包。超管在资源中心的插件页安装并检查状态。客户端选择 Streamable HTTP，地址为 https://平台域名/api/v1/mcp。使用个人会话令牌进行 Bearer 认证，令牌过期后重新登录。请勿把令牌发给模型。查询设备请用租户管理员身份，平台超管没有默认租户权限。

先通过 discover_tools 查询工具与参数，再用 invoke_tool 传入工具名称和参数。卸载会关闭平台入口，配套容器仍由安装包管理。

## 安装与配置

需要 Python 3.10 或更高版本。

```bash
python3 -m pip install -e .
export THINGSPANEL_ENCORE_BASE_URL=https://your-thingspanel-entry
export THINGSPANEL_ENCORE_GATEWAY=1  # Linux Docker
export THINGSPANEL_TOKEN='<登录令牌>'
thingspanel-mcp --transport stdio
```

MCP STDIO 的 stdout 用于协议消息，请使用宿主安全注入凭据，不要把令牌写进仓库。Encore 必须显式配置服务地址；HTTPS 为默认要求，仅本机回环允许 HTTP。`--base-url` 指定 Encore 地址，`--token` 可用但不建议在命令行历史暴露令牌。命名 profile 沿用本项目的配置方式，租户由令牌和服务端授权确定。

社区 v1.4.11 已包含核对过的 63 条原生设备接口。默认注册设备、接入模板和分组等工具。设置 THINGSPANEL_ENABLE_NATIVE_METADATA=0 仅关闭专用辅助工具，仍可使用通用原生接口。

Northbound 数据转发工具同样默认关闭；只有确认服务已构建并部署后才设置 `THINGSPANEL_ENABLE_NORTHBOUND=1`。单独打开开关不会让服务自动进入发行镜像。

调用写入工具须提供 `confirmed=true`；按工具说明提供请求体、`idempotency_key`、`if_match`。先读取最新 ETag，再按原样传回。写入未收到响应时结果未知，先查询实际状态；仅对接口保证幂等的请求用原键重试。凭据和调试信息可能敏感，不记录到日志。

`confirmed` 是工具调用参数，不能单独证明人已审阅或批准；实际用户确认由 MCP 宿主负责。敏感响应会返回给授权调用方，宿主也应避免记录和缓存。

运行 `python3 -m pytest -q` 检查本地测试。当前测试状态和真实服务联调限制以任务清单为准。实际部署、旧客户端迁移及每个工具的最终生产验收尚需单独完成。
