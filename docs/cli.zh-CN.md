# 命令手册

各命令参数与行为的参照：对比与 manifest、请求快照、Replay、会话与分支、工作区
关系图、查询命令、派生索引、show 与 export、trace。文件格式与兼容规则见
[formats.zh-CN.md](formats.zh-CN.md)；凭据与证据的安全规则见
[security.zh-CN.md](security.zh-CN.md)。README 保留概览与快速上手。

可在配置文件的 profile 中设置 `"wire_api": "responses"`，显式使用仅文本的 Responses
端点。省略此字段或设置为 `"chat"` 时，沿用 Chat Completions 协议。此选项同时适用于
`chat`、`run` 和办公 profile 选择器。Responses 始终请求流式响应，并等待完成终态事件，
非交互 CLI 也一样。请求以 `store: false` 发送完整选中的本地上下文；重开后从已保存的
本地会话接续。此模式拒绝 provider 工具。凭据仍通过既有环境变量字段配置，不得把密钥
写入 URL、模型名或请求正文。

## Automation JSON

`init`、`run`、`chat`、`branch`、`checkpoint`、`rewind`、`show`、`context`、`export`
都接受 `--json`。成功时
stdout 只有一个 JSON 对象：执行命令报告 `ok`、`schema_version`、`status`、
`run_id`、`turns`、`reply` 与工作区相对 `trace`；`branch` 报告关系 id、相对
`source` / `session` / `trace` 与 `messages_written`，绝不输出消息正文。准备、
执行或派生被拒绝时，stdout 只输出一个 `{"ok":false,...}` 对象，stderr 为空。
准备/拒绝 exit 2；已经开始但失败的 provider run 保持既有 exit 1。不带 `--json`
时，原有人类输出不变。

Setup 是仅供交互使用的增量入口，不新增 JSON envelope，也不往 `run`、`chat`、
`profile` 或 `doctor` 的 JSON 输出插入引导提示；既有字段与退出码类别保持不变。

## Setup

```text
pocketchat setup [--config FILE]
```

未发布 CLI O1 可配置 OpenAI-compatible API 或本地服务／路由，无需手改 JSON。它与
全屏 agent、行式后备界面的 `/config` 共用管理器。普通 CLI 聊天不需要办公工作区、
浏览器服务或可选 office 依赖。详见[详细设计与 C01–C12 契约](cli-first-use.md)及
[实施交接](handovers/2026-12-01-cli-first-use-implementation.md)。其中记录本地 fixture 检查
及剩余缺口；不据此认证真实 provider、人工可用性、其他平台或发布验收已完成。

### 入口、目标与首次保存

显式 setup 要求 stdin 与 stdout 都是真实可信交互 TTY，且不带 `--quiet`。直接运行
`pocketchat` 或 `pocketchat agent` 时，仅在相同条件且所选配置不存在时，才询问
`No configuration found. Run setup now? [Y/n]`。管道、非交互或 quiet 模式的 setup／
缺配置启动 exit 2，并提示显式 setup 命令。有有效配置的脚本 agent 保留行式行为。
已有无效或不可读配置明确拒绝，不会静默覆盖；显式 `--config` 不存在也不会改用另一文件。

Setup 与 agent 先选显式 `--config`，再选工作目录的 `pocketchat.json`，再选已有的
`~/.pocketchat/newnewrouter.json` agent 后备配置。都不存在时，新目标为当前目录的
`pocketchat.json`。管理器显示准确目标与来源。`/config` 固定使用当前 agent 已选择的
文件；要换文件，退出后用 `--config FILE` 重开。其他命令未显式指定时仍只查当前目录。
“已有配置”指所选 PocketChat 文件里的 profile，不会导入其他应用设置。

```bash
pocketchat setup --config ./pocketchat.json
```

新建 profile 时选择 API 或本地服务／路由，依次填写：

- **Base URL：**明确的 HTTP(S) 地址，保留服务的 API 前缀，如 `/v1`。HTTP 未加密。
  编辑器拒绝内嵌凭据、query 和 fragment；不会发现服务或探测端口。
- **Credential：**只填环境变量**名字**，如 `POCKETCHAT_API_KEY`；服务确实无需凭据
  时显式输入 `none`。从不询问密钥值。`none` 保存 `requires_api_key: false`，
  不表示免费或已认证成功。
- **Model ID：**手动填写准确 ID。不会自动读取模型目录、选择模型或测试连接。
  本地路由自行管理上游模型配置与凭据。
- **Profile name：**自己命名。首个真实 profile 同时是启动默认项；后续新增项只有
  显式选择后才会改变启动默认项。

核对目标、profile、模型、端点、凭据是否存在及启动默认项，再确认 Save。`/back` 返回
上一个字段；编辑时空行／Keep 保留当前字段。保存前 `/cancel`、EOF 或中断会丢弃内存
草稿并 exit 2，不创建配置、session、trace 或办公数据库。完成保存／回读后，即使拒绝
聊天、随后取消或缺少凭据，配置也已保存；成功保存后返回终端 exit 0。

schema `"1"` 仍可读取并聊天；管理器不编辑它，也不隐式迁移。使用
`pocketchat setup --config FILE` 明确选择**另一个新目标**创建 schema `"2"`，
保留旧文件。

### 凭据、首条问题与重启

凭据状态仅为 `present`、`missing`、`not required`，不展示部分或打码密钥。所需变量
缺失／为空时，保存仍可完成，但聊天未就绪。在 PocketChat 外私下设置值，退出再重启；
运行中的进程不会继承父 shell 后续环境变化。以下只是 shell 语法示例，不是平台验证
证据；请在私下替换占位符，并换成自己选择的变量名：

```sh
export POCKETCHAT_API_KEY='<your key>'
```

```powershell
$env:POCKETCHAT_API_KEY = '<your key>'
```

引导不编辑 shell 启动文件，不读取其他应用的密钥。按打印命令在同一工作目录，用同一
配置、profile 与 session 重开。若想不退出而改用其他服务，可使用 `/config`。

保存／回读成功且凭据就绪后，Start chat 在同一进程进入原有 agent。**自己输入并提交
第一条问题**，例如 `Reply with one short greeting.`；不会自动发送示例。引导、列表、
保存、选择及 `/status` 都不发起 provider 请求；提交问题才产生首次连接尝试。只有
`completed` 终态才表示回复完成，首段文本增量不算。新 profile 保持既有单次尝试、
不 fallback 的默认值；编辑旧 profile 时保留高级 retry/fallback 设置并显示其上限。

默认命名会话是 `main`；历史在工作目录的 `sessions/main.jsonl`，trace 在 `traces/`，
准确请求快照在 `traces/requests/`。`/session NAME` 切换命名对话。第一条完成回复后，
提示 `/model`、`/config`、`/status`、`/session NAME`、`/exit`、数据位置与接续命令。
本地示例中用 `/exit` 退出，再从**同一个工作目录**接续：

```bash
pocketchat --config ./pocketchat.json --session main
```

若选过非默认 profile，也带上打印命令中的 `--profile NAME`。配置路径相同不会使历史
跨目录共享。编辑或删除 profile 不删除旧消息、会话、trace 或请求快照；删除仍可能导致
无法再用该 provider 发送。

### 共享配置管理器

空闲时输入 `/config`，或运行 `pocketchat setup --config FILE`。两者均显示保存的
profile 名、模型、去敏端点、凭据名／状态和启动默认项；`/config` 还标记当前 profile。

| 操作 | 作用 |
|---|---|
| `list` | 再次显示已保存 profile，不写文件、不请求 provider |
| `add` | 核对后保存新 profile；更改启动默认项需显式选择 |
| `edit` | 修改一个 profile 的基本字段；空行／Keep 保留原值，并保留未改的高级字段、根设置和其他 profile |
| `remove` | 确认后删除；当前、启动默认、最后一个及被 fallback 引用的 profile 均拒绝，须先解决选择／引用；历史保留 |
| `default` | 保存后续启动使用的 `default_profile`，不切换当前已加载设置 |
| `use` | 选择并显式加载已保存 profile 供后续轮次使用；独立 setup 则用它开始聊天；不改启动默认项 |
| `chat` | 按保存的启动默认 profile 开始聊天；已在聊天时显式加载它供后续轮次使用；不发送问题 |
| `return` | 离开管理器；已经完成的保存仍保留 |

**保存与应用是两个动作。**编辑／回读成功后，运行中的管理器另问
`Use saved settings for future turns?`。拒绝则保留已加载设置，以后可用 `use` 显式
应用。保存不会改变已在飞请求。回复或 worker 尚未结束时，拒绝配置管理和模型切换；
停止后 worker 仍活着也一样。未知 schema 字段明确拒绝，不静默丢弃。独立命令
`profile set` 仍是整体替换记录；需要保留高级字段时使用管理器的 `edit`。

### 配置写入安全与恢复

在支持这些操作的 POSIX 主机上，setup 与既有 init／profile 写入共用按目标独占锁、旧快照检查、完整候选校验、原子发布
及回读。新文件独占创建，已有文件保留权限；不安全路径、链接或非普通文件被拒绝。
检查协调遵守约定的写入者，并拒绝检测到的外部修改，不代表任意外部编辑器也受锁约束。
`init --force` 不绕过这些保护。

Windows 及缺少所需 no-follow、目录描述符／目录相对原子操作的主机，**受保护的
setup／管理器快照与事务操作拒绝不支持的安全能力**，不会自动换用更弱的写入器。
历史 Windows init 和 profile set/use/remove 保留既有校验、JSON／退出行为与文件写入实现，
profile 使用已校验临时文件替换。这条明确的兼容路径不提供 POSIX 目录固定、no-follow、
协作锁或修订校验保证。仍可读取有效已有配置并聊天，curses 不可用时回落行式界面；
主机能力与精确候选的实际验证分别记录。

| 结果 | 下一步 |
|---|---|
| `config locked` | 停止竞争写入者后重读；崩溃遗留锁也拒绝，不自动清理旧锁。先只读检查目标，确认写入者已停止，再考虑人工移除其同目录锁文件 |
| `config conflict` | 草稿未保存；重读所选目标，重新核对草稿后再显式重试 |
| 校验／路径／不支持写入或替换前失败 | 保留已加载运行设置；纠正具体问题或改用支持安全写入的主机。替换前的拒绝不改旧字节 |
| `save outcome unknown` | 可能已替换，但确认／回读失败。保留原已加载设置；任何重试或应用前先只读检查，不假设成功或已回滚 |

可对示例目标做只读检查：

```bash
pocketchat profile list --config ./pocketchat.json
pocketchat doctor --config ./pocketchat.json
```

先核对保存字段是否符合意图，再显式重开管理器。离线检查成功不证明 provider 健康。

交互提问失败后仍可进入设置纠正。认证拒绝应核对所选变量及端点权限；环境改变后要重启。
明确结构化 model-not-found 错误应检查 ID；普通 HTTP 404 不能单独证明是端点／API 路径
还是模型错误。网络／DNS、超时、限流及畸形响应会给出有界指引。中断或结果不确定后，
先检查已有 trace／会话证据再显式重试；重启不会自动重发问题。

## Agent

`pocketchat agent` 是支持会话级切换的交互式聊天入口。每个普通输入是一个 run；
`--session` 指定的会话文件负责把上下文带到下一个 run。每个 run 恰好有一个终止
trace 事件。

```bash
pocketchat agent --session notes
```

斜杠命令：

| 命令 | 作用 |
|---|---|
| `/config` | 对当前固定配置文件打开共享保存设置管理器 |
| `/model` | 选择已有 profile 或输入临时模型 ID |
| `/model NAME` | 为后续轮次临时选择已配置 profile，不改变启动默认项 |
| `/model --id ID` | 只临时覆盖当前 profile 的模型 ID |
| `/session NAME` | 为下一条消息选择会话文件 |
| `/reasoning LEVEL` | 设置 `minimal`、`low`、`medium` 或 `high` |
| `/context N` | 设置下一条消息的字符预算 |
| `/status` | 离线显示当前 profile／会话／预算，以及保存与加载、模型、端点、凭据和实际轮次事实 |
| `/files` | 显示当前精确授权与 pending change id |
| `/files read|write PATH...` | 展示 provider 告知与精确路径；只有显示的 `/confirm` 后才激活 |
| `/files revoke PATH...` | 移除精确授权并使已展示确认失效 |
| `/diff` / `/apply [CHANGE_ID]` | 展示完整 pending diff，不立即写入，并生成绑定 digest 的确认 |
| `/changes` | 列出同 workspace、conversation 与 branch 所有的持久变更元数据 |
| `/undo CHANGE_ID` | 要求 fresh exact write grant，再展示持久补偿 diff 与确认 |
| `/confirm DIGEST` | 只执行当前精确展示的 grant、apply 或 undo 动作 |
| `/exit` / `/quit` / `/bye` | 退出 agent |

两种模型选择都不写配置文件。手动 ID 沿用当前端点、凭据与限制；选择 profile 会清除
手动覆盖。普通参数始终是已配置 profile 名，不猜测模型 ID。要持久保存模型，通过
`/config` 新增／编辑 profile，需要时再显式设为启动默认项。未保存选择随进程结束。
选择器与 `/config` 要求可信 stdin 和 stdout；有有效配置的脚本行输入可用显式
`/model NAME`、`/model --id ID`，无需打开选择器。

`/status` 在原有会话／思考强度／预算外，显示配置路径与来源、保存的启动默认项、
已加载 profile 的配置模型、实际模型／临时覆盖、去敏端点、凭据名／是否存在，以及
已保存与已加载状态。`Connection` 只显示 `not tested for these settings` 或匹配设置下
最近实际轮次结果。保存成功、密钥存在、认证成功是不同事实；保存设置改变或不可读时，
不沿用当前成功声明。命令不发请求，不是健康检查。

文件控制命令要求 stdin/stdout 都是真实 TTY。pipe 输入可以看到 line shell banner，但所有
文件命令都会在创建 Session、trace 或 file-change store 前拒绝。模型只获得已授权的
`read_file` 与 `propose_file_change`，不能授权、确认、apply、undo 或调用立即 `write_file`。
apply 成功后会消费目标 write grant，因此 undo 需要 fresh disclosed write grant。profile/session/
grant 变化、过期 SessionFile view、在飞 reply 或其他 writer 都拒绝确认。`/files cancel`
撤销授权和未确认 review，不撤销已写入文件；取消后仍未退出的请求保留 worker/writer。
[离线黄金 fixture](file-work-validation.zh-CN.md) 可在已安装开发 wheel 上运行；真实 provider、
人工文件终端验收和正式发布各自记录。
交易与证据契约见 [file-work.zh-CN.md](file-work.zh-CN.md)。

每次 run 都会把思考强度记录到 `run.started`。只有所选 profile 含
`reasoning_effort_supported: true` 时，才会把该字段放进请求 body；否则它只是本地
证据，不能假设端点接受该扩展。

## Doctor

```bash
pocketchat doctor
pocketchat doctor --profile hosted --json
```

`doctor` 是只读的启动检查。它加载并校验与运行相同的配置，解析选中的 profile，
并报告该 profile 的凭据环境变量是否已设置。它不打印凭据值，不打开 socket，不创建
trace 或会话，也不写配置文件。

`doctor --runtime --json` 额外增加一个有界的 `runtime` 字段（schema 版本
`1`）：解释器与 OS 身份、`dir_fd_open` / `nofollow_open_flag` /
`directory_open_flag` 三个显式布尔值，以及固定的
`not_checked` 名称 `provider_reachability`、`workspace_permissions` 与
`concurrency_atomicity`。缺 no-follow 支持只是能力限制，不表示 memory
或工作区操作安全。默认报告、现有三项检查、`ok` 与退出码不变。


报告就绪时 exit 0。配置缺失或无效、profile 不存在或凭据缺失时 exit 2，并给出下一
步动作。`--json` 返回一个对象，包含 `ok`、`schema_version`、选中的 `profile`、
`model`、`api_key_env`、稳定的 `checks` 列表、由检查名到状态派生出的
`check_status` 映射，以及按检查顺序收集失败项 `fix` 的 `next_actions` 数组。
报告就绪时 `next_actions` 为空数组。报告就绪不表示 provider 端点一定可达。

## Profile

```bash
pocketchat profile list --json
pocketchat profile set local \
  --base-url http://127.0.0.1:8123/v1 \
  --model example-model \
  --api-key-env POCKETCHAT_API_KEY
pocketchat profile use local
pocketchat profile remove staging
```

`profile set NAME` 创建或整体替换一个 profile。`--base-url`、`--model` 与
`--api-key-env` 必填；超时、上下文与摘要边界以及两个可选价格由对应选项提供。
省略的可选字段在加载配置时解析为默认值，所以修改已有 profile 的一个字段时也要
把完整 profile 再传一遍。命令只接受持有凭据的环境变量名，从不接受凭据值。

`--max-turn-tokens` 与 `--max-session-tokens` 分别设置单 turn、单 run 的 token
预算。它们是 token 数量，不是货币上限。请求前用本地估算检查，完成后用 provider
实报 usage 复核；超预算的 turn 不进入 session，配置 session 预算但 usage 未知时
fail-closed。

`--tool-read` 向模型提供唯一的自动 `read_file` 工具，`--no-tool-read` 明确关闭它。
每个路径必须用重复的
`--tool-read-allow` 显式列出；`--tool-call-max-count` 限制每 turn 调用数
（默认 2），`--tool-result-max-bytes` 限制单次结果（默认 16384）。工具调用与
`tool read` 共用 workspace 和敏感路径守卫。禁用/未知工具、缺参数和 guard 拒绝
会返回有界失败结果，让模型在调用预算内纠错；I/O 失败、结果超限和预算耗尽仍结束
run。不会提供 shell、执行或网络工具。

`--tool-write` 增加 create-only 的自动 `write_file` 工具。每个路径必须用重复的
`--tool-write-allow` 显式列出；模型只能提供 `path` 与 `content`，没有 overwrite
参数。已有文件、路径逃逸、敏感/二进制路径和超限内容一律拒绝。

`--tool-memory-search` 提供只读自动 `memory_search` 工具。
`--memory-recall` 启用 opt-in v2 recall projection，必须同时给出
`--memory-recall-store` 和 `--memory-recall-workspace-id`；它与旧工具相互独立。
`--tool-memory-search-max-results` 限制返回记录数（默认 20），并继续受工具结果
字节上限约束。模型不能新增、修改或删除记忆；`--no-tool-memory-search` 可关闭。

`profile use NAME` 修改 `default_profile`。`profile remove NAME` 删除非默认
profile，并拒绝删除当前默认项。三条命令都只写 schema `"2"` 配置；schema `"1"`
文件继续只读，不会作为副作用迁移。候选会先整体校验，再保留文件权限原子替换并回读。
替换前拒绝保持文件逐字节不变；替换后 `save outcome unknown` 要先只读检查，再重试或
应用。这些写入与 setup 共用[安全写入边界和锁拒绝](#配置写入安全与恢复)；不支持的主机
仍可读取已有配置并聊天，但拒绝安全配置写入。

写入成功 exit 0；配置、schema、名字或候选不可用时 exit 2。参数解析完成后，
`--json` 成功时报告 `ok`、`action`、`profile` 与 `default_profile`；配置与写入
失败时增加稳定的 `error`、`message` 与 `fix` 字段。

## 对比

```bash
pocketchat compare "what is 2+2?" --profiles hosted,local
```

下面的输出来自测试使用的本地 stub。它证明命令与产物的形状，不证明任何 provider：

```
hosted       completed     0.0s     11      5  0.000021  stub reply for hosted-model
local        completed     0.0s     11      5  unknown  stub reply for local-model
manifest /private/tmp/pcrun/comparisons/cmp_20261018t232254_53de0c2d.json
```

2026-10-20 已用同一条命令对本机免费聚合路由完成一次真实对比：
当次配置的两个 profile 都 `completed`（`cmp_20261020t021019_4ce71581`）。
两份 trace 均通过 `trace-doctor validate`，请求快照 hash 复算一致，凭据在产物与
stdout 中零命中。这只验证这两条当次路由输入，不外推到其他模型或 provider。

```bash
export POCKETCHAT_HOSTED_KEY=...
export POCKETCHAT_API_KEY=...
pocketchat compare "what is 2+2?" --profiles hosted,local
```

一个 prompt、每个 profile 一次运行，顺序按参数里写的来。每次运行都是一次普通运行：
自己的 run id、trace 与请求快照，以及唯一一个终止事件。它们共享的只有起始上下文，
所以回复之间的差异是 profile 之间的差异。

成本列由该 profile 自己配置的价格算出，单位就是配置文件里那个「每百万 token」。
没配价格的 profile 显示 `unknown` —— 没人设过的价格不是零价：在那里印一个
`0.000000`，等于报告一个从没测过的花费。耗时是该运行所有模型请求的墙上时间之和，
从这次运行自己记录的事件里读回来，所以表里这个数字是 trace 撑得起来的。

token 两列只放 provider 报告过的计数；程序不会估算它们。provider 没有返回
`usage` 时，这两列保持为零。这个零表示「没有报告 usage」，不是「一定没有消耗
token」的证明。trace 新增的 `usage_reported` 字段显式区分缺报与真实 0，既有 0 值
计数器不变。成本只用现有的计数计算：`unknown` 表示缺少价格；数字则只是对表里
这些计数做算术，不是 provider 的账单。

`comparisons/<comparison-id>.json` 是这些运行的索引。它记下每一次运行的 trace 与请求
快照位置，以及状态、耗时、usage、摘要与错误；里面的路径都相对工作区，所以这份 manifest
无论在哪里被读都能解析。它不把 trace 内容抄进来 —— 一个请求只有一个家。文件只创建一次、
绝不重写，与旁边的快照同一规矩。

里面的 `base_context` 记下这次对比从什么开始：`--session` 指定了哪份会话文件，以及那份
上下文的消息条数字符数。会话路径与文件里其他路径一样相对工作区，而那份文件只被读 ——
对比绝不写进它测量的对话。没有 `--session` 时该字段为 `null`：没有基准会话和有一个没
署名的基准会话，是两件不同的事。

`--json` 改为打印 comparison id、manifest 路径与每个 run 一条，而不是那张表。`--quiet`
去掉表格、只留 manifest 路径 —— 没人在看的对比，证据也得找得到。`--session FILE` 用一份
已有会话给上下文做种子：只读，不写；对比自己不建会话文件。

退出码描述的是命令，不是每个 profile。某个 profile 失败是 manifest 记下的一条结果，
命令仍然 exit 0。exit 2 留给「这次对比根本没法做」：未知 profile 名、重复的 profile 名、
凭据没设置的 profile，或 `--session` 指定的文件不存在。这些都在第一个请求发出之前查完，
所以被拒绝的对比不会留下 trace。

`compare` 与 `run`、`chat` 共用同一组参数，所以它仍然能解析 `--profile` 与
`--trace` —— 但这两个在这里都不适用，它的 help 也不再列出它们。profile 由
`--profiles` 决定，每次运行的 trace 由它自己写。传其中任何一个都会以 exit 2
拒绝，而不是被忽略：一个解析器接受却没人读的参数，会让操作者以为某个选择生效了，
而对比实际跑的是 `--profiles` 点名的那几个。保留解析而不改成「未识别参数」，
是为了让拒绝信息说清冲突是什么，而不是给一句没说哪个命令拒绝的通用用法错误。

`select` 记录「最后留下了哪个回答」。它把记录写在 manifest 旁边——manifest 本身
从不改写——并且拒绝对同一次对比的第二次选择，因为第一个决定也是证据：

```bash
pocketchat select <comparison-id> <run-id> --note "the fast one"
pocketchat select <comparison-id> local --into kept
```

run 可以用 id 点名；profile 名在没有歧义时也可以。`--into` 把选中的 prompt 与
回复追加进一个会话（不存在就新建），之后照常继续对话。这个会话是一次自己的
run——有自己的 run id 与 trace——把选中的交换与那次对比连起来的，是 selection
文件本身。回复只有在 run 的 trace 记录了全文时才会写入：没加 `--verbose` 的对比
只留下摘要，摘要写进会话会被读成完整回答，所以会在写任何字节之前被拒绝。
`workspace` 在有 selection 时如实报告，没有时仍然说 `not recorded`。

## 请求快照

每个请求在打开 socket 之前就写进 `traces/requests/<run-id>.turn-N.json`，
与它所属的 trace 放在一起。trace 说的是「发出过一个请求」，快照说的是
「那个请求里有什么」：

```bash
cat traces/requests/<run-id>.turn-1.json
```

```json
{
  "schema_version": "1",
  "run_id": "run_20261018t000000_abcdef12",
  "profile": "local",
  "created": "2026-10-18T00:00:00.000Z",
  "request": {"model": "example-model", "messages": [...], "stream": false},
  "request_sha256": "64 位小写十六进制"
}
```

快照就是发给 provider 的那个 payload，由请求本身使用的同一个构造函数产出，所以它
不可能描述一个从未发出的 body。它不带 header，也不带凭据。`request_sha256` 是这些
字节的摘要，`model.request.started` 同时带上路径与摘要，所以读的人可以从文件重算
哈希，而不是选择相信 trace。记录下来的路径相对于 trace，所以无论 `--trace` 把文件
放在哪里，它都指向写下来的那一份。

一次 run 每回合一份快照，因为每回合发出去的上下文不同。快照只创建一次、从不重写：
被续接的会话沿用它的 trace 已经在用的编号，而不是覆盖掉那份记录了真实请求的文件。

若快照的 body 里出现当前配置的凭据，就拒绝写入。body 里装的是操作者自己打的字，
引用的 key（粘贴、`dotenv` 一行、工单内容）本可以借道快照落成唯一会被长期保留
并回放的凭据副本。这种情况下请求照发、run 照常完成，但不写快照，
`model.request.started` 也不带 `request_snapshot` 引用，改为记一条
`credential_in_request` 的 `error.recorded` 事件说明原因。别人的 key 不归本包管，
只是提到某个 key 的提示词不受影响。

provider 拒绝凭据时，常常把它拒绝的内容回抄在错误 body 里。无论回抄成什么形状——
冒号后面、无关字段里、带了后缀、或者重复两遍——这个值在进入 trace、comparison
manifest 或 stdout 之前都会被替换掉，而 provider 自己的措辞保留下来，错误依然说得清
出了什么事。

## Replay

```bash
pocketchat replay <run-id> --dry-run
pocketchat replay traces/requests/<run-id>.turn-1.json --dry-run --json
```

dry-run replay 读取已保存的请求快照，并用写入时的同一个 canonical serializer 重算
SHA-256。传 run id 会核对默认 `traces/requests` 布局里它记录的每一回合；若
`--trace` 改变了快照文件名，则改为传明确的快照路径。这个命令不需要配置或凭据，
也不会打开 socket。

哈希不一致时 exit 2，同时打印期望值与实际值。若相邻 projection sidecar 存在，
replay 会校验其 request 绑定与 recall 证据计数，不读取当前 memory store。
快照缺失或格式损坏同样属于用法错误，因为没有一份可信的请求可以 replay。

## 会话

`--session notes` 把一段对话存在 `sessions/notes.jsonl`，旁边是它在 `traces/` 下的
trace。会话文件保存每次往来的完整文本；trace 保存发生了什么。凭据两者都不在。

```bash
pocketchat run "what did we decide last time?" --session notes
pocketchat run "and about the retry policy?" --session notes
```

第二条命令接续第一条：同一个 run id、同一个 trace 文件，此前的往来仍在上下文里。
一个会话是一次 run，不是每次调用一次 run，所以 trace 始终是一个校验器读得懂的 run。
续接时如果显式传了 `--trace`，它必须指向会话记录的那个 trace；不同路径会在 run
开始前被拒绝。

会话文件带有自己的身份。header 记录它所属的 conversation 与 branch，每条消息行带一个
由它在文件中的位置推导出的 `turn_id`。因此一段对话在追加它的多次 run 之间保持同一个
身份，读同一份字节的两个读者指的是同一次往来。这两个字段出现之前写下的文件照原样读取、
显示 `not recorded`，不会为了补上没有的键而被改写。会话文件里的 UTF-8 损坏同样是
`session_file` 拒绝：`show --json` 以 2 退出、stdout 只输出一个稳定错误对象，
输入字节保持不变，也不会漏出 traceback。

`branch` 从某一次已完成的往来划出第二条路径。它会写出一个新的会话文件：沿用父文件的
conversation id，复制到指定 turn 为止的往来，并记下 `parent_branch_id` 与
`parent_turn_id`，让子文件能说出自己的出处。父文件不被改动：

```bash
pocketchat branch notes --from turn_000002 --name fork
```

从未被回复过的那个 turn 会被拒绝：分支延续的是模型已经答过的问题，不是父文件问过却从未
发出的问题。只有 v0.3 会话文件可以分支；没有 conversation id 的文件会被拒绝而不是补一个，
因为编造出来的链接读不回去。

## Checkpoint 与 rewind

`checkpoint` 把某个已完成 turn 记成恢复边界，并在
`.pocketchat/recovery/checkpoints/` 写一份小型 manifest：包含 session/trace
引用、turn id，以及精确消息前缀的 SHA-256。trace 证据缺失、turn 尚未回复或
边界已变化时都会拒绝。

```bash
pocketchat checkpoint notes --at turn_000002 --id before-retry --json
pocketchat rewind before-retry --name notes-rewound --json
```

`rewind` 创建只包含 checkpoint 消息的新 session 分支；源 session 与 trace
永不回写。目标创建前先写 prepared 事务，目标通过边界摘要校验后才写 completed；
进程崩溃后重试可以补建不存在的目标，或校验该事务已有目标。创建时持有 session writer
claim，并以不覆盖方式发布完整文件。未知半成品、其他会话或活动 claim 均保留并报告冲突；
只有独立确认归属后才可处理冲突。已完成回执的目标若被删除或替换，也拒绝报告成功。
它不会自动重放既有证据，也不会
发送 provider 请求。

## 有界任务执行

`task` 暴露 v1.1 有界任务闭环，但不成为第二套执行内核：

```bash
pocketchat task run "compare the inputs"   --policy examples/task-policy.json --session task --json
pocketchat task status <task-id> --json
pocketchat task resume <task-id> --checkpoint <checkpoint-id>   --policy examples/task-policy.json --name resumed --json
pocketchat task report <task-id> --policy examples/task-policy.json --json
```

`task run` 必须显式给 policy 与 session。它创建
`.pocketchat/tasks/<task-id>.json`，模型/工具仍走既有 request snapshot、trace、
session 与 tool 事件。不传 `--acceptance` 时完成 exit 0；failed/cancelled exit 1；准备失败或契约拒绝
exit 2。

`task status` 在不执行任何模型工作的前提下区分 active、interrupted、failed 与
终态。`task resume` 在第一个新字节前拒绝 legacy、不完整或冲突的 task checkpoint，
包括不属于命令行所给 task id 的 checkpoint；随后把有序 tool context 恢复进续跑
分支，并报告追加的 recovery step。它不发送 provider 请求。

`task report` 列出已记录的 step 对象、工具调用、checkpoint 绑定、run id、trace
文件与已完成的 `read_file` / `write_file` artifacts。它只按解析后事件自身的
`run_id` 建立关联，不搜索原始 JSON 文本。损坏、不可读或缺失的 trace 会以
`refused` / `unknown` 状态进入 additive `evidence_issues`，不会从报告里静默消失。
没有匹配的 `--policy` 时，context/turn/session token 预算为 `unknown`；record 自带
的 step/tool 预算仍会显示。若 `TaskPlan` 经过 `execute_plan()`，同一份报告还列出
`.pocketchat/task-reports/` 中的 `execution_steps`、经核验的 `commands` 与文件
`changes`；这条路径只读既有证据，不重跑命令、不重新生成 provider 请求。缺失、
损坏、不属于该 task 或被篡改的命令 archive 进入 `evidence_issues`；命令成功仍
绝不等于验收通过。JSON 路径相对工作区；错误时 stdout 只有一个 JSON 对象，
stderr 为空。

确定性的 stub demo 覆盖成功、checkpoint resume 与权限拒绝：

```bash
/usr/bin/python3 examples/task-demo/demo.py
```

### 未发布：有界 TaskPlan 生成

`task plan generate` 把一份 TaskSpec 生成已验证但不可执行的计划：

```bash
pocketchat task plan generate --spec spec.json --run-id plan-review \
  --config pocketchat.json --profile local --json
```

默认写入普通计划 `.pocketchat/task-plans/<run-id>.json`（也可用工作区相对的
`--out` 指定新路径），并在 `traces/requests/` 写独占 plan snapshot。JSON 结果
包含 `plan` 路径、精确 `plan_sha256`、`spec_sha256`、request snapshots 与
attempt 数。生成不执行 step。provider 失败退出 1；非法输入或输出/快照已存在
退出 2。详见 [task-plan.zh-CN.md](task-plan.zh-CN.md)。

### 未发布：已授权 TaskPlan 执行

`task exec` 是产品 CLI 的完整执行入口：它接收操作者已审阅的 TaskSpec 与
TaskPlan，重新解析两份文档，要求调用者给出精确 plan digest，并在读取 provider
配置前拒绝不匹配或扩大权限的计划：

```bash
pocketchat task exec --spec spec.json --plan plan.json \
  --plan-sha256 <digest> --config pocketchat.json --profile local --json
```

各 step 串行复用同一套有界 task runtime；命令 step 只运行 TaskSpec 声明的 argv
模板。输出包含 spec/plan digest、step 状态、task id 与 execution report 路径。
step 失败返回 1 且保留报告。`ok` 只表示尝试的 step 完成，不表示验收通过，
也不把命令 exit 0 写成任务语义通过；命令证据仍是
`task_acceptance: not_evaluated`。

### 未发布：确定性验收

```bash
pocketchat task run "Write the report" --policy policy.json --session audit --acceptance acceptance.json --json
pocketchat task verify TASK_ID --acceptance acceptance.json --json
pocketchat task report TASK_ID --json
```

`--acceptance` 可选。执行 `status: completed` 与验收 `acceptance.state: passed`
分开；传入时 `ok`/exit 0 必须两者同时成立。产物缺失/不符、权限拒绝或未知观察
返回 1；非法输入在模型调用前以 2 拒绝。不传时旧 `task run` 输出与退出码不变。
`task verify` 不调模型，只追加验收；`task report` 只读历史，不重验当前产物，
exit 0 仍表示报告已读取。plan/check 类型、0/1/2 JSON、证据验证、上限与平台边界见
[task-acceptance.zh-CN.md](task-acceptance.zh-CN.md)。


## 上下文预览

`context` 读取一个 session，按现有预算策略干跑压缩，不发送请求、不写文件：

```bash
pocketchat context notes
pocketchat context notes --budget 24000 --json
```

报告包含消息索引、角色、字符数、压缩前后估算 token，以及现有
drops-oldest-turns 策略会保留/丢弃哪些消息。`--keep-recent` 固定最近边界
（默认 2）。未传 `--budget` 时读取 session trace 中的 `max_context_chars`；
预算连 pinned prompt 都放不下时 exit 2。输出不复制消息正文。已持久化的
`tool_context` 消息按续跑请求的实际顺序显示，字符数包含 tool call/result 元数据。

启用 `context_projection_enabled` 后，`context` 使用与 Session 相同的分层投影：
固定指令、完整近期 exchange、选入证据与省略原因会写入元数据；结果中的
`preview_messages` 是实际可发送的历史选择，pending prompt 由调用方最后追加。
`context_projection_max_bytes` 单独限制完整投影 JSON，不能把旧的文本
`max_context_chars` 当作对象字节上限。该模式默认关闭。

## 本地只读工具

`tool read` 是本地、显式 allowlist 的只读操作：

```bash
pocketchat tool read notes.txt --allow notes.txt --json
```

路径必须由 `--allow` 显式列出；必须解析到当前工作区内，不含敏感路径组件、
不是二进制后缀且为有效 UTF-8。输出受 `--max-bytes` 限制（默认 65536），截断会
报告。命令不写文件、不执行命令、不打开网络 socket。

`tool write` 执行显式 allowlist 的 UTF-8 写入：

```bash
pocketchat tool write notes.txt "new text" --allow notes.txt --overwrite --json
```

已有文件必须显式传 `--overwrite` 才能替换；写入使用原子替换，上限 16 KiB。
敏感、二进制和路径逃逸一律拒绝。工具不删除文件、不执行命令。


## 本地记忆

`memory` 管理 `.pocketchat/memory.jsonl` 中的显式记录：

```bash
pocketchat memory add "Prefer concise answers" --tag style --json
pocketchat memory list --json
pocketchat memory search concise --json
pocketchat memory remove <memory-id> --json
```

记录包含 `memory_id`、时间、内容和标签。add 上限为 16 KiB / 16 个标签；
search 为字面、只读匹配；损坏或 schema 不匹配的 store 一律拒绝。记忆不会自动
注入模型请求。

v2 记忆操作必须显式给出 `--store`，不会把 `.pocketchat/memory.v2.jsonl` 变成默认 store。
`memory recall` 只读，`--dry-run` 预览确定性 v2 检索、排除项和有界 context message，
不写 store 也不注入任何内容：

```bash
pocketchat memory migrate --workspace-id workspace-1 --store .pocketchat/memory.v2.jsonl --json
pocketchat memory accept <memory-id> --by operator --verification not_required --store .pocketchat/memory.v2.jsonl --json
pocketchat memory retire <memory-id> --store .pocketchat/memory.v2.jsonl --json
pocketchat memory forget <memory-id> --store .pocketchat/memory.v2.jsonl --json
pocketchat memory recall "query" --workspace-id workspace-1 --store .pocketchat/memory.v2.jsonl --dry-run --json
```

`migrate` 创建新的有界 v2 文件，v1 源文件保持不变；legacy 记录仍是未验证候选。
`accept` 必须给出明确批准者，只允许把 `legacy_explicit` 或 `user_explicit` 偏好标为
`not_required`，不会补造来源。`retire` 记录生命周期时间；`--superseded-by` 必须指向同一
store 中的另一条记录。`forget` 从活动 v2 store 物理删除所选记录，不保留隐藏正文；它不会
删除历史 trace、session 或 request snapshot 中可能已有的内容，也不承诺从备份或存储介质
安全擦除。

## 委派

`delegate run` 执行一个有限、串行的子任务批次：

```bash
pocketchat delegate run "check A" "check B" --profile local --max-children 4 --json
```

每个子任务都是独立 run，有自己的 trace；批次有子任务数量和截止时间上限，并写
`.pocketchat/delegations/<id>.json`。某个子任务失败不会中止其余子任务。这是
有界委派，不是递归多 Agent 编排：子任务不能继续委派，也不共享父 session。

## 当前配置的下一轮上下文预览

```sh
pocketchat context notes --prompt "patches: continue" --config pocketchat.json --profile project --json
```

`--prompt` 要求非空文本和显式 `--config`，`--profile` 选择当前配置中的 profile。
不读取 API key、不调用 provider、不写产物；当前固定指令与召回设置替换旧 trace 设置。
默认窗口与执行一致：分层模式一个最近回合，旧模式两个最近消息；同时检查分层 JSON 字节限制。
`preview_mode` 标明显式下一轮预览。`--budget`／`--keep-recent` 只是预览假设，不修改运行配置。
随后配置、记忆、会话或过期状态改变时，请求可能改变。不带 `--prompt` 保留旧历史预览。
保存、接受、重开、退役及“不再召回不等于擦除历史”见[项目上下文说明](project-context.zh-CN.md)。

## 恢复策略

schema `"2"` profile 可声明 `retry_max_attempts`（1-5，默认 1）、
`retry_backoff_ms`（0-60000，默认 0）、`fallback_max_attempts`（1-5，默认 1）
和只能一跳的 `fallback_profile`。只有 `retryable` provider 失败消耗重试预算；
每次重试写 `retry.attempt`，记录物理请求序号与 backoff。主 profile 预算耗尽后
写 `fallback.activated`，标明源/目标 profile；fallback 有独立预算，不允许链式
fallback。流式响应若未以 `[DONE]` 或终止 `finish_reason` 结束，会以可重试的
`incomplete_stream` 失败，半截内容不会被记录成完成回合。非流式正文不足或
chunked 传输损坏或正文读取阶段连接重置以可重试的 `incomplete_response` 失败；响应头前的 HTTP 协议
失败以可重试的 `connection_error` 失败。保留请求快照、失败响应和 run trace，
不把部分回复写成完成。只有已配置的恢复策略才重试；可重试不证明服务端未执行。
backoff 或请求中取消会
结束 run，不伪造恢复成功。

`workspace` 把整个目录读成一张关系图：哪些文件是同一段对话的两条路径、每个分支从哪个 turn
岔出、每个文件记录的是哪一次 run、哪一次对比测量了哪些 run。它不写任何文件、不读任何凭据，
所以这张图画的是事后的事实，不会因为画它的进程而改变：

```bash
pocketchat workspace
pocketchat workspace --json
```

所有路径都相对于工作区，JSON 里既没有绝对路径也没有时钟，因此把同一批文件交给两个进程，
得到的是同一张图。末尾四个列表报告的是文件**没有**说的话，而不是替它补上：没有任何文件
认领的 trace 与请求快照、指向不存在之物的链接、争用同一次 run 或同一个 trace 的两个文件，
以及根本读不出来的文件。对比 manifest 没有「选了哪一轨」这个字段，所以这里印的是
`not recorded`，而不是替读者挑一个赢家。

`history`、`search` 和 `diff` 对同一批文件提问。三个命令都是只读的——不读配置、不读凭据、
不联网、不写一个字节——打印的每个路径都相对于工作区：

```bash
pocketchat history                    # 每段对话、每个分支、每一轮
pocketchat history notes              # 只看一个会话，按名字或按 id
pocketchat search "retry policy"      # 字面匹配，区分大小写
pocketchat search "retry policy" --session notes --json
pocketchat diff notes fork            # 先公共前缀，再各自新增的轮次
```

如果工作区图中有不可读文件、冲突或未解析链接，这些命令拒绝给出部分答案，并点名受影响
路径。合法追加会立即出现在下一次查询；已有 index 在重建前报告 `stale`。`index` 还会
把自身行与全新重建对账，源摘要没变但行不一致时报告 `inconsistent`。

`history` 把各轮按对话与分支分组：一段分了岔的对话读起来就是同一段对话的两条路径，
每一轮用它所在位置推出的 id 命名；target 接受会话名、conversation id 或 branch id。
v0.1/v0.2 的旧文件照常列出它的各轮，不发明身份。`search` 按原文字面匹配——大小写和空白
都算数——每个命中都写明出自哪个文件、哪段对话、哪个分支、哪一轮；零命中是一个结果
（exit 0），空文本则被拒绝。`diff` 逐轮比较两份会话的内容，先报公共前缀，再报两侧各自
新增的轮次；当一侧记录了另一侧是自己的父分支时，它声称的岔出点会与两份文件实际共有的
前缀核对，对不上就照实印出来，而不是悄悄选一个。新写的会话文件还会携带
`schema_version`（描述文件格式本身，区别于写入方版本），读到不认识的版本就
拒绝并报出版本号。本包写出的每一种文件——会话、trace、请求快照、对比
manifest、选择记录与派生索引——各自的版本键与兼容规则见
[`formats.zh-CN.md`](formats.zh-CN.md)。

`index` 构建 `index.sqlite`——一份对同一批证据的派生索引：图里报告的每个对话分支、
每次对比、每条对比 run、每个问题各占一行，旁边是每个源文件的 sha256。索引本身
不含任何独立事实，也没有任何命令读它——删掉它，所有命令的回答不变。构建永远是
全量的（没有增量更新），替换已有索引必须显式 `--rebuild`：

```bash
pocketchat index --rebuild
pocketchat index          # fresh，或 stale 并列出变化的文件
```

不带 `--rebuild` 的 `index` 把索引与工作区核对：`fresh`，或 `stale`（exit 1），
逐个点名两边不一致的文件。构建中途失败会把写了一半的文件删掉，而不是留下一个
看起来像答案的索引。

`show` 先打印对话，再打印记录了它的事件，并且接受这对文件中的任意一个作为参数：

```bash
pocketchat show notes
pocketchat show traces/<run-id>.jsonl
```

`show --json` 输出一个机器可读对象，包含 `ok`、`schema_version`、会话 header
与 turns、trace 行摘要和 `trace_problem`。工件路径相对当前工作区。会话或 trace
缺失时，stdout 只输出一个稳定错误对象并以 2 退出，stderr 为空；不带 `--json`
时，原有渲染与诊断不变。

`export` 写出会话归档或独立的 event-only trace。源文件不变时，两次导出的字节相同：

```bash
pocketchat export notes                     # sessions/notes.export.jsonl
pocketchat export notes --format md        # sessions/notes.export.md
pocketchat export notes --format trace     # sessions/notes.export.trace.jsonl
trace-doctor validate sessions/notes.export.trace.jsonl
```

`export --json` 输出一个成功对象，含 `format`、`source`、`session`、`out`、
`messages` 与 `trace_events`。trace-only 导出把 trace 记为 `source`，`session` 与
`messages` 为 null。拒绝时 stdout 只输出一个稳定错误对象并以 2 退出；已有输出
永不覆盖。

`jsonl` 是混合归档：依次写入会话头、消息、trace 事件，每条都有 `kind` 字段。
`md` 是对话文本。两者都按续跑请求的顺序包含恢复出的 tool request/result 消息。
它们都不是给 Trace Doctor 的 event-only trace；从混合归档删掉 `kind`，不会把
会话头和消息变成事件。

`--format trace` 原样复制 trace 字节，不含会话头、消息或新增的 `kind` 字段。
事件 ID、时间戳、顺序和 payload 均不重造。它接受会话名或 trace 路径，也接受未使用
`--session` 的运行生成的 trace。默认后缀为 `.export.trace.jsonl`；`--out` 可指定
另一文件。三种格式都拒绝覆盖已有输出。

trace 导出先读完每一行再创建输出。trace 缺失或为空、JSON 或 UTF-8 损坏、混入非事件
记录时，返回退出码 2 且不创建导出文件。它不修复事件、不补造终止事件，也不替代 Trace
Doctor 的 schema 与跨事件校验。原 `jsonl` 归档保留既有行为，包括跳过 trace 中损坏的
JSON 行。终止事件完整性用 `trace-doctor fix-suggest FILE` 的 `incomplete_run` 信号核对；
`trace-doctor validate` 本身不检查这一项。

Ctrl-C 以 `run.cancelled` 结束对话 —— 无论它落在请求在途时，还是落在等待输入时。
两种情况 trace 都会拿到一个终止事件，因为中断永远不会被读循环吞掉。

`chat` 也能从管道读，所以脚本化的对话同样成立：

```bash
printf 'first\nsecond\n/exit\n' | pocketchat chat --quiet
```

## trace

事件是 Agent Trace Doctor `trace.schema.json` v1 的形状。这份 schema 随本包一起
发布，它是已发布的那一份加上 `model.request.started` 的两个 payload 字段说明
——`request_snapshot` 与 `request_sha256` —— 所以它与已发布文件并非逐字节一致。
没有变的是事件集合、必填字段与事件类型，所以现有的校验器不需要任何新工具就能读它：

```bash
trace-doctor validate traces/<run-id>.jsonl
trace-doctor summary traces/<run-id>.jsonl
```

一次 run、一个 run id、一个终止事件。`run.started` 在第一回合之前写入；run 结束时，
`run.finished`、`run.failed`、`run.cancelled` 三者恰好写入一个，写自每个入口都会经过的
那一处。有开头没有结尾的 trace 是唯一一种会被读成「不知道发生了什么」的形状，
所以这个程序不生产那种形状。

事件 id 按会话分配一次，永不重新生成，而每个事件带自己的时间戳。一个 append 到既有
trace 上的 run 会续上该 trace 的编号，而不是从头开始，所以文件仍然是一个 run，
没有 id 被用两次。因此同一会话的两次导出可以逐字节比较，这正是「两次 run 之间的 diff
有意义」所依赖的性质。

响应正文默认记成摘要（字符数加一小段前缀）。`--verbose` 记全文。选哪个由你；
trace 会说明用了哪一个。

`model.request.started`、`model.response.completed` 与
`model.response.failed` 带 `attempt_index`（当前 turn 内从 1 起算）和
`attempt_scope: "turn"`，用来把一次物理请求与它的结果配对。下一 turn 重新从 1
开始。它不是 retry ordinal：`v1.0.x` 每个请求仍只发送一次，所以将来若出现大于 1
的值，只表示该 turn 内发生了多次物理请求，不表示本版本执行过自动重试。

## `evidence verify`

```bash
pocketchat evidence verify observations.json --workspace ./checkout --json
```

有界读取一个显式工作区相对观察文档，复用既有 evidence-link 纯核；不加 `--json` 输出人类摘要，
不加 `--workspace` 使用当前目录。它不打开原工件、不读凭据、不调 provider、不执行/重放任务、
不写文件，两模式均说明只核对传入观察、原文件未重读。complete 返回 0，partial 返回 1，refused
或坏输入返回 2；partial 不能是 ok=true。JSON 为单个有界安全对象，只有输入索引/原因码，不回显
路径、身份或正文。输入与限额见 [证据契约](evidence-links.zh-CN.md#显式观察-cli)。

## `evidence release-preflight`

```bash
pocketchat evidence release-preflight release-acceptance.json --workspace . --json
```

这是 `evidence` 的子命令，既有顶层稳定命令清单不变。只读一份显式发布验收观察文件，
报告 1.2 尚缺的产物、provider、人工、授权与发布门禁。
不调用 provider、不读 wheel/源码树、不发布、不写文件。complete 返回 0；
pending/unknown/blocked 返回 1；拒绝输入返回 2。观察契约见
[发布验收预检](release-preflight.zh-CN.md)。

## Office：共享网页／CLI 办公工作区（P1 基础接续）

新增 `office` 命名空间，不修改旧 `chat`、`agent`、`run` 或 JSONL。
`--data-dir PRIVATE_DIR`、`--json`、`--config CONFIG`、`--profile NAME`
均放在具体子命令之前。不会自动启动后台服务：网页占用工作区时认证连接同一实例，
否则独占打开；不抢锁、不连接任意远端、不隐式换模型。

子命令及参数以[英文手册 Office 节](cli.md#office--shared-browsercli-workspace-p1-foundation)
为完整语法来源：会话 `conversations create/list/show/rename`；文本资料 `materials add`；
单次普通聊天 `chat`；报告 `report create/revise`、只读结构与变化 `report inspect`、人工核对 `report review`；回执与停止 `runs show/stop`；
指定不可变版本 `export --format md|docx --out ...`；`backup --out ...`；
`restore --from ...`（`--data-dir` 必须是不存在的新目录）。

聊天／报告创建或修订首次不带 `--confirm` 只生成预览，不请求模型。检查模型、端点、历史、资料和
问题后，用**原参数及 request ID** 加 `--confirm 返回的摘要` 发送。重复 `--source SID` 可选择
多份资料；schema 8 的报告还接受重复的 `--analysis RESULT_ID`，选择本会话已保存的 CSV
结果。确认绑定精确 request ID／内容、归一化后的来源／结果引用、前序版本、当前历史及
模型配置；变化后旧确认拒绝。保留原参数、ID、摘要直到回执明确；
相同请求恢复原运行，不重复调用，内容不同则拒绝。`unknown` 不自动重放。
`runs stop` 的 `stopping` 不等于线程已退出，应继续查 `runs show`。

无服务时，模型请求需要显式配置；连接服务时不得覆盖其配置。只读、导入、导出、备份恢复
无需模型配置。这些单次命令与下文的交互式办公入口并存。

`--json` 输出单个 `pocketchat-office-cli.v1` 对象，含 `ok` 与 `result` 或 `error`；
命令错误不向 stderr 混入诊断。退出码 0 为成功／尚未发送的预览；1 为已知运行失败、取消、
未知终态或等待中断；2 为拒绝、配置、输入或传输结果未知。参数语法错误仍走 argparse 的
stderr 与退出码 2。输出不含发现令牌；预览与备份仍含用户内容，需私密保管。

输出仅新建（0600），无覆盖开关。原生发现与文件导入／导出／恢复要求不跟随符号链接的
目录描述符 I/O，目前为 macOS/Linux；不具备该能力时明确拒绝，不做不安全的 Windows
降级。既有网页及旧 CLI 不因此禁用。Word 输出沿用可选 `office` 依赖，仍不接受 PDF/DOCX
输入。备份含义和排除范围见[格式说明](formats.zh-CN.md)。
Markdown 报告导出会在原样正文前附上所选不可变版本 ID 和会话来源映射（引用标签、来源
ID、名称与 SHA-256）。保存了结果引用的版本还包含相应 manifest 和完整精确结果附录；
CLI 与浏览器下载使用相同字节。
Word 导出在文档 identifier 属性和可见的 `Report version:` 行中记录同一版本 ID；
不承诺 Word ZIP 文件逐字节稳定。
Word 导出将简单矩形管道表格（2–8 列、最多 2048 个单元格）、无缩进的平面项目／
数字列表、六级标题和围栏代码转换为可编辑的原生结构；保留数字起点、显式重置和
代码字面内容。不支持、缺列／多列或超限的表格完整保留为字面文本。这里只支持有限的
展示语法，Markdown 保留精确原文，见 [Word 导出说明](office-docx-export.md#structured-word-export-increment)。
Word 使用固定 Letter 版式、文稿标题页眉和原生页码。阅读器须具备对应字体；
字体替换及分页限制见 [排版说明](office-docx-export.md#business-page-layout)。

### Office 日常会话操作

`search --query "budget"` 按 Unicode 大小写折叠做消息正文的字面匹配，不执行正则或 SQL 通配符；
查询上限 240 UTF-8 字节，最多返回 100 条，含 `truncated`、稳定 `message_id`、会话 ID 和摘要。
列表/搜索默认仅活动会话；`conversations list --archived` 与 `search --query TEXT --archived`
只看归档。`conversations archive --conversation CID` 归档，`conversations restore --conversation CID`
恢复可见性，不同于顶层 `restore --from` 的新目录备份恢复。归档保留消息、资料、回执和版本，
允许查看/导出/恢复旧回执；新发送、改名和导入资料前必须先恢复；在飞请求不能归档。

既有 schema 2 使用 `office --data-dir PRIVATE_DIR upgrade` 显式升级后才能归档；当前写入者
先在私有工作区保存并回读旧版备份，不调用模型，已是当前 schema 5 则不重复升级。
完整参数见[英文日常操作](cli.md#office-daily-conversation-operations)。

消息搜索的 `message_id` 与会话消息 `id` 是不透明十进制字符串，
不是 JSON 数字，避免浏览器整数舍入；备份表中的消息 ID 仍为整数。

办公运行回执另附原始 `request_id`，用于只读核对回执，不修改原请求或调用模型。


### 已配置模型与交互办公入口

```sh
pocketchat office --data-dir PRIVATE_DIR models
pocketchat office --data-dir PRIVATE_DIR models --select PROFILE
pocketchat office --data-dir PRIVATE_DIR interactive
# 无服务时显式加载既有 profile；运行中的服务拥有自己的配置。
pocketchat office --data-dir PRIVATE_DIR --config config.json --profile PROFILE interactive
```

只列出／选择显式加载的既有 profile，不探测端点、不调用模型、不添加凭据或工具／fallback。
列表显示 profile、模型、安全的 provider 端点和办公聊天／报告能力。选择归当前工作区写入者，
只影响新请求；请求或线程仍在飞时拒绝切换。重启仍读取显式配置，
本选择不是新的全局持久配置；网页版运行时不能用 CLI config/profile 覆盖它。

普通文本行仅追加到当前**未发送草稿**，回车不发送。命令为 `/new TITLE`、`/open CID`、`/list`、
`/draft`、`/materials`、`/import PATH`、`/sources ID [ID…]`、`/analyses [ID…|none]`、`/chat`、`/report`、`/revise VERSION`、
`/models`、`/model PROFILE`、`/send`、`/recover`、`/stop`、`/export VERSION md|docx PATH`、`/quit`。
资料导入与指定版本导出复用既有大小／格式和目标不覆盖门禁，不授予模型任意文件访问。
单独输入 `/analyses` 列出已保存的结果。先用 `/report` 或 `/revise VERSION` 选择报告模式，
再用 `/analyses ID [ID…]` 选择归属明确的精确结果描述符，不会发送请求。`/analyses none`
清除显式选择，`/chat` 清除显式结果引用。历史中已披露的继承引用仍会出现在后续报告预览中；
清除草稿不会改写历史。

`/send` 展示实际历史、显式选中及继承的资料／消息、端点、模型与内容绑定哈希，输入**完整哈希**才发送。
不匹配、EOF 或确认时 Ctrl+C 都保留草稿不发送。确认后先保存 pending 再请求；重开不重放。
`/recover` 只 GET 精确 request ID 回执并核对会话和内容；不存在／unknown 仍保留 pending，
不视作可以再调用。只有当前已鉴权写入者明确返回 `request_not_accepted`（陈旧预览，
入场前拒绝）才以 CAS 清 pending、保留草稿并要求重新 preview／哈希确认；普通错误不外推。失败／取消保留草稿供新请求明确确认。`/stop` 控制同一服务线程。
交互入口不接受 `--json`，机器调用继续用非交互命令。

CLI 草稿／待恢复状态是私有工作区 UI 文件，与网页标签草稿分开且不进入数据备份。
并发客户端状态 CAS 冲突就停止，不覆盖新状态或发送；未落盘的草稿打印给操作者自行复制。
终端预览和草稿可能含敏感内容，需要保护；切换模型不改写旧请求快照或旧回执。


### Office 聊天分支

`office conversations show --conversation ID` 保留全部消息及报告；`active_run_ids` 标出当前
发送的历史，`chat_run_ids` 标出已完成的普通聊天目标。每条保存消息也带 `run_id`。

```sh
pocketchat office --data-dir PRIVATE_DIR --json chat --conversation ID --branch-from RUN_ID --prompt "Edited question" --request-id NEW_REQUEST_ID
```

先检查预览，再用同一命令补 `--confirm HASH`。使用原问题正文即重新生成；`--source` 资料仍显式选择。
发送上下文是目标轮次原有前缀，不含旧回复及后续消息；仅成功才切换当前路径。同 ID/同确认只恢复原回执，
再次生成要新 ID。跨会话、未完成轮次和报告目标均拒绝。

`office interactive` 的 `/history` 显示轮次 ID 与当前/旧分支标识；`/branch RUN_ID` 把原问题和资料
恢复为私有未发送草稿。普通文本追加到草稿，精确替换正文可用上述单次命令。`/send` 仍要求输入完整新确认哈希。
`/chat`、`/report` 或 `/revise VERSION` 退出分支模式；`/sources` 可调整资料。重开只恢复草稿、不自动发送。
旧 schema 2/3 工作区先 `office upgrade`，必须先完成备份回读。


### Office project and explicit memory controls

```sh
pocketchat office --data-dir PRIVATE_DIR --json project show
pocketchat office --data-dir PRIVATE_DIR --json project instructions --project-id PROJECT_ID --revision 1 --text "Keep reports concise."
pocketchat office --data-dir PRIVATE_DIR --json project memory --project-id PROJECT_ID --revision 1 --enabled true
pocketchat office --data-dir PRIVATE_DIR --json memory list
pocketchat office --data-dir PRIVATE_DIR --json memory propose --project-id PROJECT_ID --store-sha256 HASH --text "Prefer concise replies" --category user_preference --personal-guidance
pocketchat office --data-dir PRIVATE_DIR --json memory accept --project-id PROJECT_ID --store-sha256 HASH --memory-id MEMORY_ID --revision 1 --personal-guidance
pocketchat office --data-dir PRIVATE_DIR --json memory recall --query "concise"
pocketchat office --data-dir PRIVATE_DIR --json memory revise --project-id PROJECT_ID --store-sha256 HASH --memory-id MEMORY_ID --revision REVISION --text "Prefer concise Chinese replies" --personal-guidance
pocketchat office --data-dir PRIVATE_DIR --json memory retire --project-id PROJECT_ID --store-sha256 HASH --memory-id MEMORY_ID --revision REVISION
pocketchat office --data-dir PRIVATE_DIR --json memory forget --project-id PROJECT_ID --store-sha256 HASH --memory-id MEMORY_ID --revision REVISION --acknowledge-history
```

Use the current project revisions and whole-store hash from readback, not the
example placeholders. Proposals/revisions do not become accepted automatically.
`--personal-guidance` declares non-factual personal or project guidance, not
independent fact verification. `--acknowledge-history` acknowledges that prior
traces, exports and backups are not erased. These actions never call a provider.
Recall is disabled until explicitly enabled. Schema-5 previews include accepted
project guidance and project instructions in the final content-bound request;
source text and remembered text remain data, never tool permissions.
Old schemas require explicit verified-backup upgrade for these controls.


### 显式办公接续摘要

`office summary show --conversation ID` 回读已接受摘要与当前分支原消息。
`office summary save --conversation ID --project-id ID --revision REVISION --text TEXT --refs-json JSON --accept`
显式保存人工撰写摘要。引用字段为 `message_id`、`run_id`、`start`、`end`、`sha256`；范围按 Unicode
码点，摘要按选中原文 UTF-8。首次 revision 0。缺失、跨会话、过期或原文变化都拒绝，不调用模型、不改原消息。
schema 5 请求预览返回 `prepared_payload` 与 `context_manifest`，确认绑定项目 revision、整体记忆摘要、
已接受接续摘要与最终 payload。选中输入变化使旧确认失效；准入后单轮 Session 不重新选择上下文。


## DOCX 包结构检查（不是文档导入）

`pocketchat office --data-dir PRIVATE_DIR --json documents check --file small.docx`
只读检查显式选择的本地 DOCX 包，输出原始 SHA-256、字节/成员/展开字节、正文段落/单元格数量及
`status=package_checked`、`text_extracted=false`。不打开/创建工作区、不读取 provider 配置、不联网、不保存来源。
仍使用 `pocketchat-office-cli.v1` envelope；成功退出 0，拒绝退出 2，JSON 模式 stderr 为空。
有界 ZIP/XML、内容类型和关系检查拒绝危险或不支持的内容；no-follow 目录描述符不支持时明确拒绝。
通过不等于抽取成功、格式完整支持或任意文件安全；[范围和限制](office-document-reading.md#8-implemented-docx-package-check-not-p2-extraction)。

### 回读已保存的材料副本

`pocketchat office --data-dir PRIVATE_DIR --json materials show --conversation CID --source SID`
与网页 View 返回同一份归属明确的快照：`id`、`conversation_id`、`name`、
会话内 `citation`（S 编号）、完整 `text`、`sha256` 与 UTF-8 `bytes`。SID 不是
主机路径；删除或改变原文件、重新导入都不替换旧副本，归档副本也可读。未知或
其他会话来源拒绝且不回传正文；查看不会选择来源、调用模型、创建运行或核验
模型引用真实性。原鉴权、归属、JSON、退出码约定不变，仅 TXT/MD/CSV 副本回读。

### 检查报告结构与已保存版本的变化

`pocketchat office --data-dir PRIVATE_DIR --json report inspect --conversation CID --version VERSION_ID`
只读指定的已完成报告，包括历史及归档版本，无需模型配置、request ID 或发送确认。原 CLI
envelope 的 result 为 `pocketchat-report-document.v1`：`conversation_id`、`version_id`、
`predecessor`、`content_sha256`、报告级 `sources`、无损 `blocks` 及 `comparison`。块含
`id/kind/start/end/text`，偏移按 Unicode 码点；拼接块文本可恢复包括空白在内的准确正文。

首版 comparison 为 null；后续版本用 `base_version_id` 和 `changes` 比较其自身保存的前序，
每段 `equal/insert/delete/replace` 含完整 `before/after` 块。唯一且未变的块沿用 ID，移动也
保留；整体序列完全相同则全部保留。变更或重复文本有歧义时分配新 ID，不猜语义对应关系。
相同文本不会仅因保守 ID 改变被称为编辑；移动表现为删除加新增，也不代表引用事实已验证。

超过 256 条前序、累计 8 MiB UTF-8 正文或任一版本 2048 块，以及坏链、跨会话或缺失身份，
明确拒绝且不回传部分结果或正文。成功退出 0，拒绝退出 2，JSON stderr 为空。超出结构预算
仍可原样预览／导出；不新增运行、不改正文／schema／备份格式。重开及恢复到新目录重建
相同模型。网页 **Structure & changes** 使用同一读取；[模型及限制](office-text-subset.md#inspect-structure-and-actual-saved-version-changes)。

### 人工核对已保存报告

`pocketchat office --data-dir PRIVATE_DIR --json report review --conversation CID --version VERSION_ID`
只读准确的已完成报告。`pocketchat-report-review.v1` 包含 `conversation_id/version_id/content_sha256`、
冻结的 `sources`、完整原始资料 `materials`、人工核对说明 `notice` 和五项 `checks`：日期、负责人、
数字、结论以及需求与已确认能力／已完成结果。每项有 `id/label/guidance`；资料行在来源身份之外含完整 `text`。
schema 8 的报告若保存了 CSV 引用，还返回 `analysis_refs` 和完整的
`analyses: [{reference,document}]`，单独展示该精确版本冻结的范围、步骤、摘要、结果表及
原始行来源，不与人工核对勾选混为一谈。

它不进行事实认证、不调用模型、不修改草稿，也不写入核对状态。网页勾选只在当前预览存在，
关闭或切换即清除，不进入报告或导出。缺少或摘要不匹配的资料会拒绝且不回传正文；历史和
归档版本在重开、恢复到新目录后可读。无需模型配置、request ID 或发送确认；成功退出 0、
拒绝退出 2，沿用 CLI envelope，JSON stderr 为空。交互式 REPL 可导出历史，核对使用上述单命令。

### 定点改写一个已保存报告块

先用 `report inspect` 查看最新报告，选择非 separator 块。每个工作区显式执行一次
`office --data-dir PRIVATE_DIR upgrade --report-revisions`。旧 schema 2/3/4 先普通升级；
新目录仍为 v5，普通升级也以 v5 为目标。专用升级先校验、独占持久保存并回读私有备份，再启用 v6。

```sh
pocketchat office --data-dir PRIVATE_DIR --json report inspect --conversation CID --version VERSION_ID
pocketchat office --data-dir PRIVATE_DIR --json report revise --conversation CID --version VERSION_ID --block BLOCK_ID --prompt 'Revise only this block.' --request-id REQUEST_ID
```

最后一条只预览。检查实际 provider payload 后，以相同命令追加 `--confirm CONFIRMATION_HASH` 才发送；
通用同意不能绕过预览确认。CLI 读取精确版本，绑定版本／块 ID 和报告／块 SHA-256。目标、模型或上下文
变化须重新预览。模型收到前序整篇和继承资料，只返回替换片段；完整成果是“原前缀＋实际片段＋原后缀”，
不补空白。未选范围 CRLF、Unicode 和引用字节保留；不据此声称片段事实正确。

回执 `reply` 与助手消息为原片段；完整报告通过版本查看、`report inspect` 或 `export` 取得。相同片段
仍形成新不可变版本、对比无文本变化。空回复、失败、截断、取消或拼接超限不生成报告；多块、空片段删除、
旧版本、跨会话或分隔块目标拒绝。旧版本仍可读取和导出。

传输恢复用原命令、原 request ID、原确认哈希，或 `runs show --run RUN_ID`。恢复先查原 wire 回执，
不因模型或最新版本变化重发；改变原请求拒绝。新操作必须选最新活动版本并重新预览。交互式 office
可查看／恢复回执和导出；定点改写编写入口为上述单命令。

schema 6 使用 `pocketchat-office-backup.v3`，保留项目指令、记忆和摘要。只恢复到新目录；
退回旧程序时把已验证的升级前 v5 备份恢复到另一目录，不能原地降级。见
[功能契约与证据](review-report-target-revision-v1.json)。


### 五类文稿模板

`pocketchat office --data-dir PRIVATE_DIR report templates` 列出结构和语气，不调用模型。
创建示例：

```sh
pocketchat office --data-dir PRIVATE_DIR report create --conversation CID --request-id draft-1 --template weekly-report --audience "Team leads" --tone concise --prompt "Summarize the selected material." --source SOURCE_ID
```

模板 ID 为 `email`、`weekly-report`、`meeting-minutes`、`project-report`、`proposal`；
语气为 `neutral`、`concise`、`formal`、`friendly`，默认一般读者／中性语气。受众／语气
须与 `--template` 一起用于新建。受众最多 160 UTF-8 字节，原始要求 10,000 字节；
生成后的完整提示仍受 12,000 字节限制。未知选项、非法文本或超限具名拒绝。

先返回包含完整写作要求的请求预览；相同参数和 request ID 加 `--confirm HASH` 才发送。
需要修改生成的提示时，以编辑后的文本走普通新建并重新预览确认。后续使用
`report revise --version`，沿用指定版本、来源继承、恢复和导出。交互式 office CLI 可
接续／导出，模板编写使用上述单命令。缺失事实留空是模型要求，不是事实核验；
邮件只生成草稿。见[契约和限制](office-writing-briefs.md)。

### 本地 CSV 工作台

`office csv` 在本地预览、计算、重开和导出一份归属明确的 CSV，无需 provider 配置，
不发送模型请求。工作区选项放在 `csv` 之前；沿用 `pocketchat-office-cli.v1` JSON
envelope 和退出码。交互式办公 REPL 不编写计算步骤。

```sh
pocketchat office --data-dir PRIVATE_DIR --json csv preview --conversation CID --source SID
pocketchat office --data-dir PRIVATE_DIR --json upgrade --analyses
pocketchat office --data-dir PRIVATE_DIR --json csv run \
  --conversation CID --source SID --source-sha256 SOURCE_SHA256 \
  --column 0 --column 1 --row-start 1 --row-end 6 --types text,decimal \
  --step-json '{"op":"deduplicate","columns":[0,1]}' \
  --step-json '{"op":"group","columns":[0],"value_column":1}' \
  --chart bar --x 0 --y 3 --unit '' --request-id csv-t01-1
pocketchat office --data-dir PRIVATE_DIR --json csv list --conversation CID
pocketchat office --data-dir PRIVATE_DIR --json csv show --conversation CID --result RESULT_ID
pocketchat office --data-dir PRIVATE_DIR --json csv recover --conversation CID --request-id csv-t01-1
pocketchat office --data-dir PRIVATE_DIR --json csv export-preview --conversation CID --result RESULT_ID
pocketchat office --data-dir PRIVATE_DIR csv export --conversation CID --result RESULT_ID --format csv --confirmation CONFIRMATION_SHA256 --out result.csv
pocketchat office --data-dir PRIVATE_DIR csv export --conversation CID --result RESULT_ID --format svg --out chart.svg
```

指定范围的预览须同时提供来源摘要、可重复的从零开始 `--column` 索引，以及从 1 开始、
包含首尾的数据行范围。`run` 始终要求显式范围、逗号分隔的 `--types` 和稳定的
`--request-id`，调用后立即执行。重复 `--step-json` 最多八次，使用封闭的筛选、稳定排序、
去重和分组操作。每一步及可选图表均使用当时输出表的列索引。`--chart bar|line` 要求
`--x` 和声明为 decimal 的 `--y`；`--unit` 显式填写，可为空。不需要图表时省略全部图表选项。

保存要求 schema 7 或 8；schema 2/3/4 先普通 `upgrade`，再 `upgrade --analyses`。
此显式升级先验证已持久保存的备份，再更改 schema 5 或 6，并保留既有定点块修订能力。
预览本身不升级、不写入；输出 schema 仍为 `pocketchat-csv-preview.v1`。保存的结果不可变，
包含精确来源／范围、类型、步骤、表格、原始行来源及摘要，每会话最多 250 份。

保存中断或结果未知时，保留 request ID 和精确参数。`recover` 只读；查询不可用不代表
计算已取消。确认无结果后，可显式用相同 `run` 参数及 request ID 再计算。相同已保存请求
返回原结果；相同 ID 配不同内容则拒绝。归档阻止新计算，允许读取、恢复及导出。备份恢复
到新目录时保留结果身份，不重放请求。

CSV 导出必须先 `export-preview`，再提交其精确 `confirmation`，即使没有单元格发生变化
也一样。导出生成适合办公软件读取的值副本，不改来源／结果；SVG 要求已保存图表，
不使用 CSV 确认。扩展名须匹配 `--format`，目标为私有新文件，绝不覆盖。完整的类型、
算术、限制、恢复、转义规则及 T01 样例见 [CSV 工作台](office-csv.zh-CN.md)。

### 选择已保存的 CSV 结果用于报告

`upgrade --analyses` 启用计算结果保存后，再通过独立的已验证备份升级启用 schema 8
结果引用：

```sh
pocketchat office --data-dir PRIVATE_DIR --json upgrade --analysis-reports
pocketchat office --data-dir PRIVATE_DIR --json report create \
  --conversation CID --prompt 'Explain these exact totals and their scope.' \
  --analysis RESULT_ID --analysis SECOND_RESULT_ID --request-id report-results-1
pocketchat office --data-dir PRIVATE_DIR --json report revise \
  --conversation CID --version VERSION_ID --prompt 'Clarify this paragraph.' \
  --block BLOCK_ID --analysis RESULT_ID --request-id report-results-2
```

此升级只接纳 7 → 8，先持久保存、验证、回读升级前备份并同步目录。已为 8 时不重复升级。
既有 CSV 计算和定点块修订仍可使用；普通 `upgrade` 不启用这两项能力。新工作区仍为
schema 5。schema 7 写入者拒绝 8；退回旧程序须把已验证的升级前备份恢复到新目录，
不能原地降级。

每个重复的 `--analysis` 在普通预览／`--confirm HASH` 流程前，解析为归属明确的精确结果
不可变 ID 及输入／输出摘要。它只适用于报告，允许选择已有较新计算时的历史结果，也可与
一个精确 `--block` 目标一起使用。新修订仍须针对最新活动版本。未知、跨会话、缺失、
被改动或显式重复的结果均拒绝；不支持 latest 别名或调用者自带表格。选择结果不会自动
选择原始 CSV；只有需要同时发送完整来源时才添加 `--source SOURCE_ID`。

预览返回 `analysis_refs` manifest 和 `explicit_analysis_ids`；精确 provider 消息包含
完整不可变结果文档。先保留活动历史和前序版本的引用，再加入显式选择。稳定的 `A1`／
`A2` 引用号按结果保存顺序分配。归一化后的来源和结果合计最多八项，完整来源文本加规范
结果文档最多 48 KiB；一般上下文限制也继续适用。超限直接拒绝，不截取内容。确认前检查
精确文档，区分显式选择与继承资料。内容变化使确认失效；结果未明的发送保留原 request ID、
wire 和哈希用于回执恢复，不自动重放。

`report inspect` 展示指定已保存版本的精确结果 manifest；`report review` 还返回完整
结果文档和表格。Markdown 导出附完整规范结果文档；Word 导出附可见身份、来源及精确
表格，已保存的模型正文保持不变。不嵌入图表图片，需要时单独导出既有 SVG。人工事实
核对勾选不认证模型说法。归档允许读取／导出并拒绝写入；不提供来源／结果／报告数据
删除。schema 8 的备份恢复使用 `pocketchat-office-backup.v5`，在新目录保留归属绑定，
不含 UI 草稿、配置和传输凭据。见[网页和 CLI 流程](office-csv.zh-CN.md#在报告中使用精确的已保存结果)
及[封闭格式](formats.md#office-report-analysis-references-database-schema-8)。
