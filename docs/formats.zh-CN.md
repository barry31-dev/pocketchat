# 文件格式

本文描述 `pocketchat` 写出的每一种文件、各自携带的版本键，以及版本之间的兼容
规则。内容与本版代码一致；每节注明拥有该格式的模块。

统领所有格式的规则：**已经写出的文件绝不改写。** 会话文件、trace、请求快照与
对比 manifest 都是独占创建、只追加；迁移读取旧文件、写出新文件，原件原地保留。

## 会话文件 — `sessions/<name>.jsonl`

归属：`pocketchat.sessions`。格式版本：**1**（header 键 `schema_version`，自
v0.3 身份层起写入；更早写的文件没有这个键，属旧格式）。

会话文件是 JSONL：一行 header，之后每条消息一行。

Header（格式版本 1）：

| 键 | 含义 |
|---|---|
| `session` | 拥有这段对话的 run id |
| `trace` | trace 路径，相对本文件 |
| `created` | 会话开始时间 |
| `pocketchat_version` | 写入方的程序版本 |
| `schema_version` | 文件格式版本（`"1"`） |
| `conversation_id` | 本文件所属的对话 |
| `branch_id` | 该对话中的路径 |
| `parent_branch_id` | 仅分支文件携带 |
| `parent_turn_id` | 本文件从父分支的哪个 turn 继续 |

消息行：`role`（`user` 或 `assistant`）、`content`、`turn_id`
（`turn_NNNNNN`，由行位置推导）。已完成的 assistant 行可带 additive
`tool_context`：该 turn tool loop 中按实际顺序发送的 provider messages，
包括 assistant `tool_calls` 与一一匹配的 `role: tool` 结果，位于最终
assistant `content` 之前。新 reader 重建模型上下文时校验并展开它；只读
`role`/`content` 的 reader 仍看到同一组 user/最终 assistant 交换。

兼容规则：

- 没有 `schema_version` 键的是 v0.1/v0.2 旧文件。照常读取，一字不改；
  conversation / branch id 读作 `not recorded`，turn id 由行位置推导，
  不会为了补键而改写。
- 带未知 `schema_version` 的文件出自更新的 pocketchat，拒绝读取
  （错误信息带版本号，不会被笼统的「no such session」掩盖）。
- 旧文件不能原地升级（append-only）。要在身份模型下继续旧对话，把它复制进
  新会话并保留原件；`branch` 拒绝没有 conversation id 的文件，出于同一理由。
- `tool_context` 在 schema 1 内是可选 additive 字段；没有该字段的文件绝不补写。
  形状错误或 tool call/result 未配对的上下文一律拒绝，不会残缺地发给 provider。

## Trace — `traces/<run-id>.jsonl`

归属：`pocketchat.trace`。格式：Agent Trace Doctor `trace.schema.json` v1
（随包携带于 `pocketchat/schemas/`）。event-only 导出（`export --format
trace`）逐字节复制；schema 与跨事件校验归 `trace-doctor validate`。

流式响应中，`time_to_first_token_ms` 仍表示首个非空 reasoning 或 content
delta。additive 的 `first_delta_kind`、`time_to_first_reasoning_ms`、
`time_to_first_content_ms` 分别说明两类 delta 的时点。它们描述 PocketChat
recorder，不代表 provider 官方 TTFT 定义；对应 delta 未到达时字段不写。

`retry.attempt` 与 `fallback.activated` 是 additive trace 事件。前者记录计划中的
物理请求重试与 backoff，后者记录主 profile 预算耗尽后的一跳 fallback 激活；
两者都不表示恢复成功，最终结果仍只看终止 `run.*` 事件。

## 请求快照 — `traces/requests/<run-id>.turn-N.json`

归属：`pocketchat.request`。格式版本：**1**。

| 键 | 含义 |
|---|---|
| `schema_version` | `"1"` |
| `run_id` | 发出该请求的 run |
| `profile` | 所用 profile（可为空） |
| `created` | 发送时间 |
| `request` | 实际发出的 body，不含任何 header |
| `request_sha256` | 规范化 body 字节的 SHA-256 |

摘要只覆盖 body（`canonical_bytes`：键排序、固定分隔符、结尾换行）。body
含所配置凭据的快照永远不会写出——写入方 fail-closed。快照独占创建、绝不改写；
`replay --dry-run` 重算摘要，不一致就报告，不信任存量值。

## 对比 manifest — `comparisons/<comparison-id>.json`

归属：`pocketchat.compare`。格式版本：**1**。

键：`schema_version`、`comparison_id`、`created`、`prompt`、`base_context`
（`session` 引用、`messages` 计数、`context_chars`）、`runs`——每个 profile
一条，含 `profile`、`run_id`、`trace`、`request`、`status`、`duration_ms`、
`usage`、`cost_usd`、`output_summary`、`error`。manifest 是索引：只指路，
不复制证据。独占创建、绝不改写，所以它记录的测量不可被修订。

## 恢复记录 — `.pocketchat/recovery/`

归属：`pocketchat.recovery`。checkpoint manifest 的 schema version 是
`pocketchat-checkpoint.v1`，rewind 事务是 `pocketchat-rewind.v1`。
checkpoint 记录源 session/trace、已完成 `turn_id`、消息数，以及精确消息前缀的
SHA-256（存在 additive `tool_context` 时一并覆盖）；rewind 事务记录 checkpoint、生成目标、branch 身份和
`prepared`/`completed` 状态。

checkpoint manifest 只创建一次、不回写。rewind 事务在生成目标通过校验后有意从
`prepared` 更新为 `completed`，这是崩溃恢复边界。两类记录都不改写源 session 或
trace；未知 schema version 一律拒绝。

Task Run checkpoint 在同一 manifest 上增加 `task_id`、`step_id` 与
`policy_sha256`。三个字段要么都有、要么都没有：legacy checkpoint 保持原
checkpoint/rewind 语义，`task resume` 则拒绝 legacy 或不完整绑定。task checkpoint
只能写在最新 task step 以 `completed` 或 `refused` 结束之后，checkpoint step 自身也
计入 `max_steps`。resume 在第一个新字节写入前校验 policy 摘要、task record 状态与顺序、
checkpoint 身份和 tool context；已 prepared 的 rewind 事务会被恢复，而不是重复创建。

## 任务 policy — 操作者提供的 JSON

归属：`pocketchat.task_policy`。格式版本：**`pocketchat-task-policy.v1`**
（`schemas/task.schema.json` 的 `$defs.policy`）。

task policy 是授权一次有界任务执行的那份文件，因此读取是严格的：任何一层的未知
字段都拒绝，不忽略。一份会默默接受未声明字段的 policy，读起来会比操作者实际写下的
授权更宽 —— 这正是要挡住的失败。

| 键 | 含义 |
|---|---|
| `schema_version` | `pocketchat-task-policy.v1` |
| `objective` | 这个任务要成立的那一句目标 |
| `workspace_root` | 任务工作的目录；`.` 表示 workspace 本身 |
| `max_steps` | 已记录步数的硬上限（1-64）；到上限即停 |
| `max_tool_calls` | 整个任务的工具调用次数（1-64），失败调用也计入 |
| `max_context_chars` | 交给既有压缩逻辑的字符预算 |
| `max_turn_tokens` | 单 turn token 预算，由既有护栏执行 |
| `max_session_tokens` | 可选的整任务预算；不得小于 `max_turn_tokens` |
| `tools` | `read_file`、`write_file`（create-only）与 `memory_search` 的授权 |
| `delegate` | 可选的有限串行委派，`enabled` 默认为 false |

allowlist 路径是 workspace 相对路径。绝对路径、空段、`.` 段与任何 `..` 一律拒绝，
而不是规范化后放过：授权是与工具层解析出的结果比对的，一条只有被改写之后才安全的路径，
等于一条没人读过的路径。`write_file` 不能被放宽为可覆盖。只有这三个工具存在；policy
写了包里没实现的工具，是拒绝，不是空操作。

## 任务记录 — `.pocketchat/tasks/<task-id>.json`

归属：`pocketchat.tasking`。格式版本：**`pocketchat-task.v1`**
（`schemas/task.schema.json` 的 `$defs.task_record`）。

一个任务一条记录，承载没有其他工件拥有的事实：任务走了多少步、当前处于什么状态、
为什么停下。记录独占创建，之后通过原子替换追加，所以崩溃只会留下旧记录或新记录，
不会留下半份。读取方在报告前校验封闭的记录与 step 形状：文件里的 `task_id` 必须与
文件名一致，step 序号必须连续且不超过声明的预算；终态必须带非空的 `terminal_reason`，
活动态不得带终态原因。

| 键 | 含义 |
|---|---|
| `schema_version` | `pocketchat-task.v1` |
| `task_id` | `task_<hex>`；同时是记录文件名主干 |
| `created` | RFC 3339 UTC |
| `objective` | 从 policy 复制 |
| `policy_sha256` | policy 规范化文档的摘要 |
| `state` | 见下方状态 |
| `max_steps` / `max_tool_calls` | policy 声明的上限 |
| `workspace_root` | 任务工作的根目录 |
| `terminal_reason` | 只在记录写了原因时出现；绝不推断 |
| `steps` | 追加列表，含 `index`、`kind`、`state`，可选 `tool`、`detail`、`run_id`、`checkpoint_id`、`recorded` |

状态与封闭转换表：

```text
created      --start-->      running
running      --checkpoint--> checkpointed --resume--> running
running      --interrupt-->  interrupted  --resume--> running
running      --complete-->   completed
running      --fail------>   failed
running|checkpointed|interrupted --cancel--> cancelled
```

`created`、`running`、`checkpointed`、`interrupted` 是活动状态；`completed`、
`failed`、`cancelled` 是终态，不能重启。转换表没写的事件被拒绝而不是被忽略；
进入终态必须带已记录的原因。

记录是索引，不是副本：一个 step 指出 `run_id`（其 trace 持有模型与工具证据）与
`checkpoint_id`（其 manifest 持有恢复边界），不复制任何 trace 事实，因此不可能与
trace 说法不一致。`policy_sha256` 让 resume 诚实 —— 在摘要不同的 policy 下 resume，
是另一个任务，会被拒绝。
checkpoint 的 `task_id` 同样要在写任何恢复目标之前，与 resume 命令点名的 task
核对一致。

## 选择记录 — `comparisons/<comparison-id>.selection.json`

归属：`pocketchat.selection`。格式版本：**1**。

键：`schema_version`、`comparison_id`、`run_id`、`profile`、`selected_at`，
可选 `note`。一次对比一个决定，独占创建：manifest 不改写，第二次 `select`
被拒绝。`--into` 把选中的交换写进会话文件（见上）；把该会话与对比连起来的
正是 selection 文件。

## 索引 — `index.sqlite`

归属：`pocketchat.indexing`。格式版本：**1**（在 `meta` 表）。

对证据文件的派生索引：每个对话分支、对比、对比 run、已报告的问题各一行，
外加每个源文件的 sha256。索引不含任何独立事实，没有命令读它——删掉它所有
回答不变。重建永远是全量（无增量）；记录的摘要与工作区失配时报告 `stale`
并以非零退出。本版实测（的 SQLite）上同字节两次构建文件字节相同（索引不含
时钟）；跨 SQLite 版本只承诺逻辑等价——行集一致。

## CLI 输出记录

`workspace`、`history`、`search`、`diff` 与 `index --json` 打印的 JSON 记录，
携带版本键的地方 `schema_version` 均为 `1`（工作区图与查询记录携带；index
报告不携带）。其中路径都相对工作区；除文件本身记录的时刻外不含时钟。

## 兼容策略

v1.0 的稳定兼容承诺、运行矩阵与弃用规则见
[`compatibility.zh-CN.md`](compatibility.zh-CN.md)。本页列出的格式版本在 v1.0.x
内稳定；新增字段属于向后兼容，改变既有字段含义需要新大版本。

## 迁移规则

- 旧文件照常读取，绝不回填。
- 迁移到新格式 = 在旧文件旁边写新文件，原件不动。
- 读到不认识的版本就拒绝并报出版本号，而不是对没见过的字段瞎猜。

## 未发布：验收计划与历史记录

`pocketchat-acceptance-plan.v1` 是独立封闭操作者输入，不扩展
`pocketchat-task-policy.v1`。`pocketchat-acceptance.v1` 记录独占追加在
`.pocketchat/acceptance/<task-id>/<acceptance-id>.json`，绑定 canonical
task-record/policy/plan 身份、时间、执行状态及逐项 bytes/SHA-256。
原 task/step/checkpoint/trace v1 格式不变；`schemas/acceptance.schema.json`
声明形状，运行时还校验唯一 id、hash、状态/原因匹配和聚合结果。
落盘记录内含操作者 plan；公开 JSON 不复制 plan 或产物正文。
字段语义、预算、历史报告与平台边界只见
[task-acceptance.zh-CN.md](task-acceptance.zh-CN.md)。

### 可选文件工作提案引用

只有宿主显式启用的文件工作 Session 提供 `propose_file_change`。其配对
`pocketchat-tool-result.v1` envelope 使用 `kind=propose_file_change`、
`status=pending`、`effect_disposition=pending`：模型提出文本，但没有 apply。
`content` 是包含 `change_id`、`proposal_sha256`、`path`、`operation` 的有界 JSON 引用；
完整 diff 与 before bytes 仍属于文件工作服务/存储，截断引用不是批准。
既有 read/write/task envelope 与 trace schema 不变。提案 `tool.call.completed` trace payload
单独记录 `file_change_status=proposed` 与 `change_id`，不写 generic effect 字段，因为稳定 trace enum
没有 pending 分类。后续可信文件动作需要自己的证据，模型完成不等于该动作。
详见[文件工作](file-work.zh-CN.md#session-readpropose-检查点)。

## Office 数据备份 v1

`pocketchat-office-backup.v1` 是最大 32 MiB 的**逻辑数据快照，不是整个目录备份**。
`data.database_version` 为 2 或 3；`data.tables` 顺序保存会话、资料、运行回执、消息及文档版本。
`sha256` 对 `data` 的 UTF-8、键排序、紧凑且保留非 ASCII 的 JSON 求摘要。
摘要检查不是签名、身份认证或加密。

当前写入者持锁，用 SQLite online backup 取得一致快照；在飞／停止中请求拒绝备份。
恢复先检查版本、封闭字段、ID、资料摘要、同会话引用、完成消息／报告对、无环版本链和
每会话原有限额，再新建 0700 目录；发布数据库全过程持有目标工作区写锁。
只用固定 schema 和 SQL 参数，不执行备份里的 SQL。现有目录／文件、链接、坏摘要及
未知版本均拒绝，原工作区不改动。来源顺序、版本和 request ID 保留，不重放模型调用。
CLI 回执在受支持版本 payload 中均可附加 `confirmation` 及 `model_snapshot`。schema 3 仅给会话新增
`archived` 整数字段（只接受 0 或 1），消息 ID 和其他表形状不变。

schema 3 引入归档；当前新建工作区使用 schema 5（见下节）。既有 schema 2/3 不静默升级。显式 `office upgrade` 或网页
**Back up & upgrade** 会先在私有工作区写入 0600 的 `office-vVERSION-before-upgrade-SHA256.json`，
校验、回读字节并同步备份父目录后才在一个事务中更新版本（版本 2 同时补归档列）。失败不删除备份；中断留下的完全相同备份可复用，
不同字节或不安全路径拒绝。备份恢复到新目录时保留记录中的 schema 版本；旧版会话在显式升级前仍不启用归档；
旧实现应拒绝未知的新 schema，不降级。

**排除**原始 trace／请求快照文件、配置／凭据存储、服务与浏览器令牌、浏览器本地草稿和
待恢复 UI 状态、工作区外导出物。恢复了回执不代表重建了原始 trace；需要原始证据时
保留原目录。用户资料可能自带秘密，因此备份不是“已脱敏／无秘密”，也不提供加密、
安全擦除或自动导入模型配置。未来存储升级仍需先做对应版本的备份及恢复验证。

消息搜索的 `message_id` 与会话消息 `id` 是不透明十进制字符串，
不是 JSON 数字，避免浏览器整数舍入；备份表中的消息 ID 仍为整数。

消息 ID 按序分配；若无法再容纳一对用户／助手消息，新请求在发送前拒绝，旧回执、读取和
备份仍可用。目录同步故障注入不等于验证所有文件系统的真实断电恢复。


### Office CLI UI 状态 v1

`office-cli-state.json` 是 0600、最大 3 MiB 的私有 UI 状态，不是办公数据库且不进入备份。
`schema=pocketchat-office-cli-state.v1`，`workspace` 绑定规范目录／device／inode；
`state` 含 `revision/current/drafts/pending`。草稿按会话 ID 或 `new` 隔离，字段为
`prompt/intent/source_ids/revision_id`，不带 consent、不算发送历史；pending 另存已确认
请求、哈希与可选 run ID。当前独占写入者以版本 CAS、私有 no-follow 临时文件、fsync 和
原子替换保存。旧版本、越界引用、超限、链接、不同目录与 stale revision 均拒绝；
复制到新恢复目录不是草稿迁移。目录同步失败只说明保存结果未知，不代表实测真实断电。
新 run 可单独带 `{model,provider}` 的 `model_snapshot`，但必须有原 `wire`；
确认请求仍需要 snapshot 与完整 hex confirmation，旧记录保持可读、可恢复。

CLI state HTTP 路由仅允许 native 身份，网页 cookie／CSRF 不授予 CLI 草稿访问。
`request_not_accepted` 仅来自原请求无回执且在入场前拒绝的陈旧预览；不是通用 4xx 判据。


### Office 分支上下文（数据库 schema 4）

新工作区使用 schema 5，schema 4 保留为原分支格式；旧 schema 2/3 的已有操作仍可使用，创建聊天分支须先显式备份升级。
数据备份信封仍为 `pocketchat-office-backup.v1`，支持数据库 2、3、4；恢复保留原数据库版本，
不暗中升级。旧程序拒绝 schema 4，不会把各分支串接为单一路径。

schema-4 请求的 `history_run_ids` 固定实际使用的已完成轮次前缀。可选 `branch_from` 指向同会话
更早的已完成普通聊天轮次，并纳入精确 `wire`；其前缀必须等于目标轮次当时的前缀，普通请求使用
接收时的当前路径。旧请求缺少快照时沿前一当前路径解释。只有成功完成才切换路径，失败/取消/未知
不切换。原消息、回执、报告版本全部保留。备份拒绝跨会话、未来、未完成、错配或循环祖先。

会话 JSON 新增 `active_run_ids`、`chat_run_ids`；`messages` 仍返回按时间保存的完整消息。
办公请求及草稿仅在 chat 下接受可选 `branch_from`；它属于内容，不授予新权限。发送同意、
模型/上下文绑定确认和原请求回执恢复不放宽。旧 CLI 会话 JSONL 不变。


### Office 项目基础数据（数据库 schema 5）

真正新建的工作区创建一次逻辑 `project_id`（`project-` 加 32 位小写十六进制）、
空项目指令及 revision 1、默认关闭召回及 memory revision 1。它不替代基于路径的服务身份。
旧 schema 2/3/4 只通过显式 `office upgrade` 升级：先验证并持久保存 v1 备份、回读及同步目录，
再在一次 SQL 事务内创建项目元数据。

`pocketchat-office-backup.v2` 在五张原逻辑表之外包含 `project`、`summaries`、`memory`。
摘要绑定同会话当前分支的原 message/run、Unicode 码点范围及 UTF-8 SHA-256；
记忆保留固定私有 `office-memory.v2.jsonl` 的原 v2 记录。替换 DAG 区分候选出处与
accepted/retired 已生效替换；已忘记的历史 ID 可缺失，不复活记录。v1 仍只接受数据库 2/3/4，
恢复保持原版本不生成身份；v2 保留逻辑身份，不保留原传输凭据或预览授权。

办公接受／召回仅限带项目与正文摘要绑定的原始办公提案事件及显式非事实个人指引。
替换接受与前任退休在一次受锁 v2 写入完成；整体摘要与记录 revision 拒绝过期修改。
忘记不删除历史 trace、导出或备份。本检查点已接服务／CLI，统一冻结请求已接入，浏览器控件仍待完成。

### Office 精确块改写（数据库 schema 6）

新目录仍为 v5。显式 `office upgrade --report-revisions` 或 `POST /api/report-upgrade {}`
仅接受 v5：先校验快照、独占持久保存备份、逐字节回读并 fsync 父目录，再单事务将 user_version 改为 6，
不改表／列。普通升级仍为 2/3/4 → 5，在 5/6 不重复升级；缺安全文件系统能力的主机拒绝专用升级。
禁止原地降级 v6。

原始 wire 和持久 report payload 可带闭合对象 `report_target`，仅含
`schema_version: pocketchat-report-target.v1`、`version_id`、`block_id`、`content_sha256`、
`block_sha256`。摘要为 64 位小写十六进制；块 ID 为既有 `b_` 加 64 位小写十六进制。
仅 report、匹配的非空 revision_id、v6、无 branch 才能使用。按精确归属的 report-document.v1 投影
重算位置，不接收调用者偏移、separator、未知字段或不匹配摘要。信封增加
`report_target: {descriptor: TARGET, block: EXACT_TEXT}`，仍含前序整篇和资料。确认绑定原文、目标、
当前配置与项目／记忆／摘要；原 wire 回执查询先于新请求准入。

该操作的 run.reply 和助手消息 content/context 为实际模型片段；artifact 由已保存前序和 Unicode
码点跨度独立重算“原前缀＋片段＋原后缀”，检查 128 KiB UTF-8 上限，不补空白。普通报告仍要求 reply
等于 artifact 正文。相同片段仍形成新版本；失败／取消／unknown 无 artifact，空片段拒绝。来源按既有
会话归属与继承规则保留；摘要不证明引用事实正确。

`pocketchat-office-backup.v3` 是只支持 v6 的闭合信封，保留 v2 五张逻辑表、项目、摘要和记忆。
校验重建目标、prepared context、原片段消息和完整成果；即使重算外层摘要，伪造正文、跨会话／缺失目标
及未知字段仍拒绝。v1/v2 维持原严格数据库版本范围。恢复保留 v6 逻辑身份，只到新目录，
不恢复传输令牌和页签草稿。回退旧程序时将已验证的升级前 v5 备份恢复到另一目录。
