# 单次报告输入

UTF-8 JSON。示意结构如下；实际调用请替换为查得的证据与证券，不要保留示意链接。可以把金额和倍数写成十进制字符串，以保留来源精度。

```json
{
  "target": "issuer-1",
  "market": "A",
  "date_mode": "historical",
  "requested_date": "2025-05-09",
  "close_at": "2025-05-09T15:00:00+08:00",
  "basis": {"pe":"BaoStock peTTM","ps":"BaoStock psTTM"},
  "note":"样本范围、数据修订或期间差异等与本次相关的信息",
  "groups": {"340501":{"coverage":"部分样本","scope":"白酒样本的来源及筛选规则","url":"https://example.org/roster"},"340000":{"coverage":"部分样本","scope":"食品饮料样本的来源及覆盖范围","url":"https://example.org/sector"}},
  "companies": [{
    "id":"issuer-1","ticker":"600519.SH","name":"贵州茅台","market":"A",
    "memberships":{"340501":{"kind":"研究主业","basis":"可核对的具体业务和依据","url":"https://example.org/filing"}},
    "pe":{"date":"2025-05-09","basis":"BaoStock peTTM","value":"22.456227","url":"https://pypi.org/project/baostock/"},
    "ps":{"date":"2025-05-09","basis":"BaoStock psTTM","value":"11.160278","url":"https://pypi.org/project/baostock/"},
    "quarter":{"start":"2025-01-01","end":"2025-03-31","revenue":"50600957885.78","unit":"CNY 元",
      "prior_start":"2024-01-01","prior_end":"2024-03-31","prior":"45775517043.29",
      "published":"2025-04-30","prior_published":"2025-04-30",
      "url":"https://static.cninfo.com.cn/finalpage/2025-04-30/1223413786.PDF","prior_url":"https://static.cninfo.com.cn/finalpage/2025-04-30/1223413786.PDF"}
  }]
}
```

- 常规调用传入 date_mode="latest"，连同 latest 模式返回的 called_at、requested_date、latest_closed_date 和 close_at 一起记录。若改用更新行情源，close_at 随核实后的共同估值日更新。明确指定历史估值日使用 historical，旧快照按历史记录读取。
- market 为 A 或 US。close_at 是含时区的真实交易时点。id 是本市场内稳定的发行人标识，A 股可使用主证券代码，美股可用 CIK。避免重复纳入同公司不同股类或 ADR。
- groups 包含目标的所有叶节点，加上各叶最近有多个子分支的祖先节点。上层组应独立核对名册，包括目标叶之外的同行。例如申万白酒填 340501 与食品饮料 340000。二级白酒 340500 只有 340501 一个子节点，自动合列。上层名册无法取得时省略该祖先的键，页面会注明缺口。同行的 memberships 记录有证据且落在比较范围内的所有叶，脚本自动向上汇总、按发行人去重。kind 可为“主业”（时点分类证据）、“研究主业”（按主营活动映射）或“分部”（披露的额外业务）；同一代码只出现一次。scope 描述名册来源和范围；coverage 仅可为“完整名册”或“部分样本”。抽样或无法验证完备性时选后者。即使某个成员全部缺数也将其列入。
- 无法确认目标任何叶时 groups 和 memberships 可为空，同时用 gap 说明已经尝试的证据路径；页面仍生成。不把无关发行人放入快照。
- pe、ps 必须是滚动倍数。各自的 date 填实际行情日，分别取行情输出的 pe_date、ps_date，允许早于 close_at。基准 T 是回溯上界。快照录入前核对该日确为能查到的最近同口径记录，不能把旧值改标为 T。负 PE 本身可证明 TTM 亏损。供应商将亏损 PE 留空时，核实后在 pe 记录填写 earnings_status="loss"、date（判定截至的日期）、basis 和 url。普通缺数用 reason。value 是实际倍数，basis 必须和顶层所定算法一致。算法不明或单只来源不兼容则用 {"reason":"具体原因"}。财报收入是合并单季的金额，prior_published 指提供该基期值的版本公开时间，重列或差分时取涉及文件中最晚的披露时间。可增列 evidence 数组记录额外的推导来源（每项含 label 与 url）。仅有公告日期时按保守时间规则处理。缺本季或同期数据时 quarter 同样可用 reason。
- 用 note 说明财报季度错位、弱覆盖、来源的历史修订保证及研究归属；当次报告仅把四项同业分数用于描述相对位置。完整输入会随 HTML 内嵌，敏感凭据和订阅下载链接不要写入。

- 单季规模使用 quarter 的 start、end、published、revenue、unit 和 url，独立于同期数据。unit 使用大写币种代码，可带空格及金额单位，例如 CNY 元、USD 百万、TWD 十亿。非本市场币种时，在 quarter.fx 中写入 from、to、rate（1 单位原币折合的目标币金额）、date（实际汇率日）、published 和 url。
