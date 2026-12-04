# 行业估值与经营景气 · industry-valuation-trend

输入一只 A 股或美股，按子行业和更宽行业分别查看平均 PE、PS 在过去 12 个完整交易月的走势，并用同一批公司的涨跌家数、季度收入与净利率解释行业变化。报告可以离线打开并下载计算底稿。

## 安装

将本目录和 [peer-valuation](https://github.com/leweizhangnomad-ship-it/equity-research-skills/tree/main/skills/peer-valuation) 并排放入 `~/.codex/skills/`，按后者 README 导入分类表。行情程序使用 Python 3.12、exchange-calendars 和 truststore，可用 uv 管理依赖。

## 使用

在 Codex 中输入 `$industry-valuation-trend 分析新易盛所在行业的估值和经营趋势`。已知 A 股代码和申万三级分类代码时，也可从本目录运行：

```sh
uv run --python 3.12 --with exchange-calendars --with truststore python scripts/trend.py \
  --market A --ticker 300502.SZ --name 新易盛 --leaf 730204 --output report.html
```

使用 `--as-of YYYY-MM-DD` 指定观察日。美股需要有日期依据的 GICS 同行名册；可用已有权限的 Sharadar 或传入已核实的本地历史数据。`--roster`、`--quotes`、`--financials` 的格式见 [SKILL.md](SKILL.md)。

## 如何读报告

估值阶段比较最近三个月与此前三个月。正 PE、正 PS 分别统计；亏损公司仍可贡献有效的 PS 和财报数据。经营面按单季同比观察可比公司的营收增速、净利率变动、合计营收及同向改善的家数。阈值用于描述观察结果。报告注明数据截点、缺数与样本覆盖，使用当前成分回看时可能遗漏历史退出者。

[完整口径与数据源](SKILL.md) · [MIT 许可证](LICENSE)
