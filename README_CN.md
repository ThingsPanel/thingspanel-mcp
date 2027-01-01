# ThingsPanel MCP · 社区版 v1.4.11

Mac 原生包未部署通知服务，mac 模式会跳过 58 个通知工具。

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

社区 v1.4.11 已包含核对过的 81 条原生设备与资源接口。默认注册设备、接入模板和分组等工具。设置 THINGSPANEL_ENABLE_NATIVE_METADATA=0 仅关闭专用辅助工具，仍可使用通用原生接口。

Northbound 数据转发工具同样默认关闭；只有确认服务已构建并部署后才设置 `THINGSPANEL_ENABLE_NORTHBOUND=1`。单独打开开关不会让服务自动进入发行镜像。

调用写入工具须提供 `confirmed=true`；按工具说明提供请求体、`idempotency_key`、`if_match`。先读取最新 ETag，再按原样传回。写入未收到响应时结果未知，先查询实际状态；仅对接口保证幂等的请求用原键重试。凭据和调试信息可能敏感，不记录到日志。

`confirmed` 是工具调用参数，不能单独证明人已审阅或批准；实际用户确认由 MCP 宿主负责。敏感响应会返回给授权调用方，宿主也应避免记录和缓存。

运行 `python3 -m pytest -q` 检查本地测试。当前测试状态和真实服务联调限制以任务清单为准。实际部署、旧客户端迁移及每个工具的最终生产验收尚需单独完成。

## 社区版 v1.4.11 的业务联调

下面的顺序适用于独立进程连接 Docker 网关。MCP 的写操作要传 `confirmed=true`，CLI 写操作要显式加 `--confirm`。同一请求重试要保持请求体和幂等键不变。若响应是 `unknown`，先查设备实际状态和命令记录，避免重复执行。

| 业务 | MCP | tpctl |
| --- | --- | --- |
| 联系人、接收人组 | `encore_notify_contact_create`、`encore_notify_recipient_group_create` | `notify.contact-create`、`notify.recipient-group-create` |
| 模板试算、发布 | `encore_notify_preview`、`encore_notify_publish` | `notify.preview`、`notify.publish` |
| 通知实例、策略 | `encore_notify_instance_create`、`encore_notify_policy_publish` | `notify.instance-create`、`notify.policy-publish` |
| 告警和联动 | `encore_rule_create`、`encore_alarms_receipt` | `rules.create`、`alarms.receipt` |
| 命令和状态回读 | `encore_device_command_send`、`encore_device_command_get`、`encore_device_readings` | `device.execute`、`device.command`、`device.readings` |
| 运行统计、计算字段 | `encore_device_cumulative`、`encore_calc_preview` | `device.cumulative`、`calc.preview` |
| 批量聚合 | `community_records_batch_stats` | `records.batch-stats` |

1. 部署时用修复后的社区安装器执行数据库准备并重建 encore-api。只有旧镜像及旧配置时，控制可能返回 unknown，统计或回执可能报 503。安装器创建独立的命令写入账号及两种回执读账号。禁止把数据库密码、SMTP 密码或设备凭据放进示例或提交记录。
2. 先启用 MQTT 网关并确认在线。带模板的子设备先创建为未绑定状态。读取 `gateway-membership` 的 ETag，再用 `encore_device_gateway_set` 或 `device bind-gateway` 同时设置 gatewayId 和 subdeviceAddress。确认 activationState 为 active，并核对实际上报。已有设备不得自动解绑。
3. 用租户管理员创建联系人和接收人组。以 `{"eventType":"alarm","channel":"email","title":"{{subject}}","text":"{{text}} / {{alarmId}}"}` 预览，创建模板时再加 name。发布时传 channel 和 expectedVersion。创建通知组时，recipientSource 用 recipientGroup 并传 recipientGroupId，contentBinding 用 templateVersion 并传 templateVersionId。客户端自动发送版本头。发布策略后将组 ID 写入告警策略的 notify_policy_id，并用自动化规则绑定触发与恢复阈值。
4. 按 episode 和 transition ID 读取通知回执，再按 deliveryId 查询投递详情。SMTP 的 accepted 表示邮件服务器已接收。deliveryStatus 为 unsupported 时仍需查收件端。测试发送会真的投递，先核对目标。
5. 命令用当前物模型快照 ID。对照设备应答与最新遥测，区分 acknowledged、failed、timed_out、unknown。计划授权另受服务端功能开关控制。聚合查询的 device_ids、keys 按位置一一对应。同设备查多个键时重复设备 ID。历史时间用毫秒。计算字段试算在 samples 与 deviceID 之间选一种输入。

独立 MCP 进程可设置 `THINGSPANEL_ENABLE_COMMUNITY=1` 和可信的 `THINGSPANEL_COMMUNITY_BASE_URL` 启用 v1 扩展。托管进程不开放该扩展。清单共 219 项 Encore 和 144 项社区扩展，包含条件启用的接口。实际可用性取决于部署、插件和账号权限。

在 MCP 仓库根目录执行以下检查。第一条检查清单中的路由是否存在，并列出 v1 扩展之外的声明。通配路由只能验证前缀。第二条核对 CLI 和 MCP 的工具映射。两者均不验证运行时权限和外部投递。

```sh
python3 tools/check_community_routes.py "$BACKEND_SOURCE" --list-unmapped
python3 "$TPCTL_SOURCE/check_mcp.py" "$TPCTL_BINARY" "$PWD"
```
