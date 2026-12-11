# 本地 CSV 预览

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

本切片只有预览和选择；筛选、排序、去重、统计、图表、结果保存及 CSV 导出尚未提供。
公式样和 HTML 样文字按原文显示。导出需先有单独验证的办公软件转义契约。
