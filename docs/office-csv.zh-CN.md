# 本地 CSV 工作台

沿现有资料入口导入 UTF-8、逗号分隔的 CSV，在 **Materials & drafts** 中点击副本旁
**CSV table**。显示原始来源、引用号、SHA-256、BOM、总行列数和当前范围。读取只在
本地进行，不发送模型请求，也不改变聊天当前选中的资料。

所有值是文字，保留前导零、大小写、空白、空单元格、引号内逗号／换行及双引号转义。
不猜编码、分隔符、数字或日期。开头 BOM 会披露并从首个表头排除，原始摘要仍包含它。
表头按大小写和原始空白区分；空、纯空白或完全相同的表头拒绝。引号必须包住完整字段。

每份资料仍限 12 KiB，最多 2,000 数据行、32 列，每个单元格（含表头）最多 2,048 个
Unicode 字符。行宽必须一致。错误显示原始逻辑行／可确定的列，不回显内容。引号内换行
不增加逻辑行号；原始第 2 行就是第一条数据。空物理记录拒绝，请使用显式空字段。

列索引从 0 开始，按希望的顺序填写，如 `2,0`；数据行从 1 开始，起止范围均包含。
**Preview selection** 预览，**Reopen all rows** 重开全部，也可用于失败后的明确重读。
只有表头时起始行 1、结束行 0；至少选择一个不重复的列。表格可用键盘聚焦、横向滚动。
**Close CSV** 或 Escape 关闭。关闭、换会话或刷新清空临时选择；重填相同参数可复现。

```sh
pocketchat office --data-dir PRIVATE_DIR --json csv preview \
  --conversation CONVERSATION_ID --source SOURCE_ID
pocketchat office --data-dir PRIVATE_DIR --json csv preview \
  --conversation CONVERSATION_ID --source SOURCE_ID \
  --source-sha256 SOURCE_SHA256 --column 2 --column 0 \
  --row-start 2 --row-end 3
```

输出 schema 为 `pocketchat-csv-preview.v1`。设置范围必须同时提供摘要、列和起止行。
过期摘要、跨会话来源、越界及未知参数拒绝。GET
`/api/conversations/CID/sources/SID/csv` 读全部，POST 同地址仅接受 `source_sha256`、
`columns`、`row_start`、`row_end`。POST 也是只读投影，不保存结果，不更改数据库版本。
归档、重开、备份与新目录还原保持来源身份，归档资料仍可读取。

## 启用计算结果保存

预览保持只读，无需升级或 provider 配置。要保存计算结果，显式选择
**Back up & enable CSV calculations**，或执行：

```sh
pocketchat office --data-dir PRIVATE_DIR --json upgrade --analyses
```

新工作区仍为 schema 5。此选项将 schema 5 或 6 升级到 7；schema 2/3/4 须先普通
`upgrade`。升级先保存并验证升级前备份，回读精确字节、同步目录，然后通过一个数据库事务
添加分析结果存储。正在运行或停止中的模型请求、不安全文件路径，以及不支持安全 I/O 的
环境都会使升级拒绝。schema 7 也保留既有精确报告块修订能力。普通 `upgrade` 在
5/6/7/8 上不做改动，不会启用分析结果。旧写入者拒绝 schema 7。不能原地降级；要使用
旧写入者，须把已验证的升级前备份恢复到新目录。

## 检查、计算与重开

完成 **Preview selection** 后，为每个选中列声明 `text`、`decimal` 或 `date`，默认
为 text。按预期顺序添加最多八个固定步骤。步骤索引对应当时的表格，因此分组会改变后续
步骤及可选图表能使用的列。选择 **Review range and recipe**，检查来源摘要、范围、
类型、步骤与图表，再单独选择 **Run and save exact result**。任何参数变化都会使检查
失效；在 Run 前关闭不会保存结果。

计算是有界的本地操作，不调用模型，不执行 Python、SQL、宏或公式，也不改变模型请求
所选资料。全部声明类型的输入单元格和完整步骤都会在执行前校验；筛选不能隐藏非法
decimal 或 date。拒绝时不保存部分分析。公式样和 HTML 样文字保留原文。为模型撰写的
报告显式选择已保存结果，是下文另行确认的动作；计算或重开结果不会选择或发送它。

每次成功保存不可变结果，包括来源身份、显式范围、原声明类型、有序步骤、图表配置、
精确表格、原始逻辑行来源、行数、规则及输入／输出摘要。关闭或重启后，通过
**Materials & drafts → Saved CSV results → Open exact result** 重开。读取时从归属
明确的来源重新计算，并比较完整文档；仅摘要匹配不能认证被改动的计算。改变输入须新建
结果。

六条数据的 T01 样例选择第 0、1 列，声明 text 和 decimal，对两列去重，再按第 0 列
分组、聚合第 1 列：

```sh
pocketchat office --data-dir PRIVATE_DIR --json csv run \
  --conversation CID --source SID --source-sha256 SOURCE_SHA256 \
  --column 0 --column 1 --row-start 1 --row-end 6 --types text,decimal \
  --step-json '{"op":"deduplicate","columns":[0,1]}' \
  --step-json '{"op":"group","columns":[0],"value_column":1}' \
  --chart bar --x 0 --y 3 --unit '' --request-id csv-t01-1
pocketchat office --data-dir PRIVATE_DIR --json csv list --conversation CID
pocketchat office --data-dir PRIVATE_DIR --json csv show --conversation CID --result RESULT_ID
```

样例数据为 `A/10.10`、`A/20.20`、`B/5.00`、`B/empty`、`A/10.10`、`B/15.00`，其中
empty 表示空单元格。去重后，A 有 2 行、2 个有效数字，和为 `30.30`、均值为
`15.150000`；B 有 3 行、2 个有效数字，和为 `20.00`、均值为 `10.000000`。若改为
聚合全部五条保留行，和为 `50.30`。上例图表的 `x`／`y` 索引对应最终分组表。CLI
`run` 会立即保存，执行前应先检查预览及显式参数。交互式办公 REPL 不编写 CSV 步骤。

## 类型、空值与固定步骤

只有空字符串是 null。空白保留为文本，在声明为 decimal 或 date 的列中无效。空数值
不填零。文本比较、排序和相等判断区分大小写及空白，使用 Unicode 码点顺序，不修剪或
归一化。

decimal 使用普通 ASCII 数字，可带正负号和小数点；接受 `.5` 和 `1.`。指数、分隔符、
首尾空白、非有限值及其他数字字符体系均拒绝。输入及每个精确中间和最多 28 位有效数字：
前导零不计，从首个非零位开始的所有位（包括尾零）均计入，零计一位。即使后续数值会
抵消超限中间和，也不会为满足限制而静默舍入。输入字符串保留原始写法。date 必须是
日历有效的 `YYYY-MM-DD`，不猜格式或类型。非法单元格报原始逻辑行及来源列，而不是
重排后的选择列，不回显值。

每一步都是封闭对象；未知操作、字段、索引及错误类型均拒绝。索引为从零开始的整数，
布尔值不能作索引。

| 步骤 | 精确字段与行为 |
|---|---|
| 筛选 | `{"op":"filter","column":0,"comparison":"eq","value":"A"}`。比较为 `eq`、`ne`、`lt`、`le`、`gt`、`ge`，或仅文本可用的 `contains`。值按当前列的声明类型解释。 |
| 空值筛选 | `{"op":"filter","column":1,"comparison":"is_empty"}` 或 `not_empty`，不带 `value`。其他比较（包括 `ne`）排除 null 操作数。空比较值是 null；空的 `contains` 模式匹配非空文本。 |
| 排序 | `{"op":"sort","columns":[{"column":0,"descending":false},{"column":1,"descending":true}]}`。至少一个、不重复的键，按列表顺序确定优先级。相等时保留当前行序，两个方向都把 null 放最后。 |
| 去重 | `{"op":"deduplicate","columns":[0,1]}`。键列表非空且不重复；按类型判断相等，保留当前顺序第一行及其原始显示值和行来源。 |
| 分组 | `{"op":"group","columns":[0],"value_column":1}`。键不重复，可为空以聚合全表。`value_column` 为 null 时只计行数，否则须指向声明为 decimal 的列。 |

分组按首次遇到的顺序输出，相同类型键保留首次显示写法；null 键归为一组。输出列先是
带 `Group: ` 前缀的所选键，然后为 `Rows`；数值聚合再附 `Valid numbers`、`Sum`、
`Mean`。键保留类型，指标类型为 decimal。均值为和除以有效数字数，采用半偶舍入至
六位小数。六位补零只用于显示，不会在后续聚合中增加算术有效位数，也不允许原始输入
超过精度限制。没有有效数字时，计数为零、和／均值为空。空全表分组输出一行 `Rows=0`；
空的按键分组不输出任何组。分组行来源按当前遇到顺序拼接保留的原始行。筛选／去重计数
按每一步移除的当前行计算，分组后可能是聚合行；去重会丢弃被移除行的来源。

完整 `pocketchat-csv-analysis.v1` 文档最多 48 KiB UTF-8，超限返回 HTTP 413，不截行、
不保存部分结果。参数请求最多 24 KiB，每会话最多保存 250 份分析。现有模型资料选择预算
另计；一次分析处理一份选中的 CSV。报告把显式选中及继承的来源／结果合并后，适用下文
八项／48 KiB 限制。

## 回复丢失与数据生命周期

CSV 保存只有一次原子提交，没有后台作业或运行状态回执。request ID 绑定会话和精确
来源、范围、类型、步骤及图表。同 ID、同内容读取原保存结果；内容不同则拒绝。在结果
明确前保留 ID 和精确 CLI 参数。

浏览器提交前先在当前标签保存并回读请求回执。Run 后关闭或丢失响应，不代表计算已取消。
使用 **Recover saved result**，或执行：

```sh
pocketchat office --data-dir PRIVATE_DIR --json csv recover \
  --conversation CID --request-id csv-t01-1
```

恢复只读，绝不重新提交。无结果响应表示该 ID 没有保存结果；浏览器仍保留回执，另提供
**Recalculate this exact request**。CLI 可在这次查询后显式重用原 `run` 及 ID。恢复
路径不可用时，结果仍未明。标签关闭可能丢失其存储，且此存储不进入备份；跨此边界应
通过结果列表或保留的 request ID 恢复。

归档会话允许预览、读取保存结果、恢复和导出，恢复会话前拒绝新计算。来源与结果保留，
此切片不提供分析删除或来源修改。纯数据备份 v4 保存 schema 7 分析；v5 保存 schema 8
报告／结果绑定，两者都保留来源／结果／请求身份及行来源。导出备份／恢复前重新计算
校验结果；恢复总是使用新目录，验证确定性结果，不重放模型或保存请求，也不新建替代
结果。外部 CSV／SVG 副本和浏览器／CLI 的 UI 状态不进入备份。见
[数据库与备份格式](formats.md#office-csv-analysis-database-schema-7)。

## 在报告中使用精确的已保存结果

先启用 CSV 计算结果保存，再单独启用结果引用：

```sh
pocketchat office --data-dir PRIVATE_DIR --json upgrade --analysis-reports
```

此操作在持久保存、验证并回读升级前备份后，显式将 schema 7 升级到 8，不增加第二份
可变结果或报告 manifest 列。新工作区仍为 schema 5，只启用计算仍以 schema 7 为目标。
schema 8 保留既有 CSV 计算、结果读取和块修订。已为 8 时重复升级不做改动。schema 7
写入者拒绝 8；退回旧代码须把已验证的升级前备份恢复到新目录。

在 **Saved CSV results** 中选择 **Use result in report**，或打开精确结果后选择
**Use exact result in report**。浏览器保留未发送问题和单独选中的来源资料，切换为
报告模式并选择该不可变结果，不会发送请求。在 schema 7 工作区，
**Back up & enable result references** 执行显式升级。即使已有新计算，历史结果仍可
选用。只有另外把原始 CSV 选为资料，才会发送原始 CSV。

描述报告，再在确认前检查 **Preview request**。预览区分 **Explicitly selected**
结果与活动历史或前序报告中已披露的 **Inherited** 结果，展示各完整精确结果文档、来源
身份／摘要、含首尾的范围、声明类型、有序步骤、图表配置、输入／输出摘要、完整表格及
原始逻辑行来源。选择、问题或模型变化使预览和同意失效。选择尚在加载时关闭结果或
Materials，或打开其他视图，会丢弃延迟返回的选择。

引用按结果保存顺序分配稳定的会话级编号，如 `A1`、`A2`。依次归一化活动历史、前序
版本和显式选择；相同结果 ID 只有两个摘要都相等才合并。归一化后的来源与结果合计
最多八项；完整来源文本加规范完整结果文档最多 48 KiB UTF-8，一般上下文限制另行适用。
内容超限、跨会话或缺失结果、摘要改动均拒绝，不截取内容。移除显式选择只改变未发送
草稿；已经披露的继承引用仍显示在预览中。

```sh
pocketchat office --data-dir PRIVATE_DIR --json report create \
  --conversation CID --prompt 'Explain the exact totals and missing information.' \
  --analysis RESULT_ID --source BRIEF_SOURCE_ID --request-id report-1
# 检查完整预览，再用相同参数加 --confirm HASH。
pocketchat office --data-dir PRIVATE_DIR --json report revise \
  --conversation CID --version VERSION_ID --prompt 'Clarify the scope.' \
  --analysis RESULT_ID --request-id report-2
```

重复 `--analysis RESULT_ID` 可显式选择不同结果，也可与 `--block BLOCK_ID` 一起进行
精确块修订；目标仍须为最新活动版本。发送中断时保留 request ID、精确参数和原确认。
恢复使用原回执，绝不静默退回发送未确认或不同的报告。

交互式办公入口用 `/analyses` 列出结果。先选择 `/report` 或 `/revise VERSION_ID`，
再用 `/analyses RESULT_ID [RESULT_ID…]` 选择精确描述符。`/analyses none` 清除显式
选择；`/chat` 清除显式结果引用。`/send` 先披露归一化后的继承与显式资料，再要求输入
完整确认哈希。这些命令选择既有结果，不生成计算步骤。

每个保存的报告版本在整篇和块修订中保留原结果身份。**Fact review** 把可追溯的步骤、
精确表格与临时人工核对勾选分开展示。勾选只表示人工查看过某项；计算或引用不认证
模型撰写的结论。指定精确版本的 Markdown 和 Word 导出附结果身份、来源和精确表格，
保留已保存的模型正文。图表仍单独导出为 SVG，不嵌入报告或转为位图。归档允许查看／
导出，拒绝新写入。来源、结果和报告版本不可变，不提供删除端点。schema 8 纯数据备份
使用 `pocketchat-office-backup.v5`，恢复到新目录后保留相同归属绑定，不重放请求。

## 固定图表

保存的图表为 null，或精确对象 `{"kind":"bar","x":0,"y":3,"unit":""}`，也接受
`line`。两个索引均指向最终表，`y` 必须为 decimal，`x` 可为任意类型。单位显式填写、
可为空，最多 80 UTF-8 字节。柱状图最多 30 行，折线图最多 500 行，含数值为空的行。
请求超限图表前应先显式筛选或分组，不会静默省略数据。

在完整精确表旁选择 **Show saved chart**。SVG 按保留顺序使用行序号位置；完整标签与
精确值见标记标题和表格，轴标签仅为显示近似。支持负数和零；数值空值留下缺口，折线
在此处断开。不猜单位。渲染器转义标签和单位，保留引号内换行，只使用固定 SVG 元素，
没有脚本、外部资源或 `foreignObject`。XML 无法表示的标签／单位字符具名拒绝。未保存
图表的结果拒绝 SVG 导出。CLI 导出同一图表：

```sh
pocketchat office --data-dir PRIVATE_DIR csv export \
  --conversation CID --result RESULT_ID --format svg --out chart.svg
```

## 检查后导出办公安全 CSV 副本

在保存结果中选择 **Preview safe CSV export**，检查编码、策略、每个受影响单元格的
原始／导出字符串及副本摘要，再选择 **Download reviewed CSV copy**。不可变来源和
结果均不改变。CLI 使用相同两阶段：

```sh
pocketchat office --data-dir PRIVATE_DIR --json csv export-preview \
  --conversation CID --result RESULT_ID
pocketchat office --data-dir PRIVATE_DIR csv export \
  --conversation CID --result RESULT_ID --format csv \
  --confirmation CONFIRMATION_SHA256 --out result.csv
```

策略 `office-safe-csv.v1` 在以下文本表头／单元格前加一个英文单引号：以 tab、CR 或 LF
开头，或首个非空白字符为 `=`、`+`、`-`、`@`。后一检查不修剪导出文本。表头均为文本，
数据格按最终列声明类型处理。decimal 与 date 不变，包括合法负 decimal。这是仅含值的
CSV 副本，不求值公式；仅 CSV 引号本身并非防护。输出为无 BOM 的 UTF-8、CRLF 记录，
逗号、引号和内嵌换行按普通 CSV 引号规则编码。单引号有意改变文本，副本不能还原原始
来源字节。

预览把精确结果 ID、输出摘要、策略、全部变化单元格、编码／规则和 CSV 字节 SHA-256
绑定到确认哈希。即使没有变化单元格也须提交哈希；缺失或不匹配拒绝。浏览器提供下载前
也核对实际字节与预览摘要。CLI 目标必须是与格式对应的新 `.csv` 或 `.svg` 文件，私有
新建、绝不覆盖。这些契约不代表已通过原生 Excel 验收或所有表格阅读器行为验证。

## 本地 API

以下路由复用既有已鉴权回环服务和浏览器 CSRF 规则。`CID` 为所属会话，`AID` 为不可变
分析结果 ID。

| 方法和路由 | 请求／结果 |
|---|---|
| POST `/api/analysis-upgrade` | 精确 `{}`；验证备份后显式启用 schema 7。 |
| POST `/api/analysis-report-upgrade` | 精确 `{}`；验证备份后显式从 schema 7 升级到 8；返回 `database_version`、`upgraded`，实际升级时还含 `backup`／`sha256`。 |
| GET `/api/conversations/CID/analyses` | `{items:[{id,request_id,created},...]}`，最新在前。 |
| POST `/api/conversations/CID/analyses` | 精确接受 `request_id`、`source_id`、`selection`、`types`、`steps`、`chart`；selection 含 `source_sha256`、`columns`、`row_start`、`row_end`。返回保存记录。 |
| GET `/api/conversations/CID/analyses/AID` | 读取并验证精确保存记录。 |
| GET `/api/conversations/CID/analysis-requests/REQUEST_ID` | 只读回执恢复；本会话不存在结果时返回 404。 |
| GET `/api/conversations/CID/analyses/AID/export-preview` | 精确副本策略、变化单元格、摘要及确认。 |
| POST `/api/conversations/CID/analyses/AID/csv` | 精确 `{"confirmation":"HASH"}`；检查后的 `text/csv` 字节。 |
| GET `/api/conversations/CID/analyses/AID/svg` | 保存图表的固定 `image/svg+xml` 字节。 |

分析结果记录包含 `id`、`conversation_id`、`request_id`、`created`、`document`。跨会话
ID、未知字段、不支持的 schema 及身份／计算不匹配均拒绝。下载带 `X-Content-SHA256`
头。规范摘要及备份表示见[格式说明](formats.md#office-csv-analysis-database-schema-7)。
