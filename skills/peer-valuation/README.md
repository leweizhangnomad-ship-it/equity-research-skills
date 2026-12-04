# 个股同行评分 · peer-valuation

输入 A 股或美股的股票名称/代码及可选日期，输出两页中文 HTML。第一页展示股票在本地子行业及更宽行业的 PE、PS、单季营收同比与规模排名，第二页可以浏览行业树。盈利公司的 PE 和有效 PS 越低越靠前，增长与规模越高越靠前；确认 TTM 亏损的公司在 PE 一项并列末位。

## 安装与分类数据

把本目录放入 `~/.codex/skills/peer-valuation/`。两项 Skill 共用此处的 `references/industries.json`。已有相同格式的授权版本可直接放入此路径。首次配置也可以把有权使用的申万 2021 与 GICS 2023 结构整理为 UTF-8 CSV，然后从本目录运行：

```sh
python3 scripts/import_industries.py classification.csv
```

CSV 每个分类层级各占一行。表头为 `market,code,name,parent,idx,scope`。market 填 A 或 US；code 为该节点的行业代码；parent 为上一级代码，根节点留空。A 股三级叶的 idx 填申万指数代码（带 .SI 后缀）。scope 为可选业务定义。美股共四层，中文名称可直接写入 name。导入器校验父子层级和索引，默认写入新文件。已有表时可用 `--output` 指定新路径进行核对。分类原始资料分别见[申万](https://www.swsresearch.com/institute_sw/allIndex/downloadCenter/industryType)和 [MSCI](https://www.msci.com/indexes/index-resources/gics)。

## 使用

在 Codex 中输入 `$peer-valuation 给新易盛评分`。默认取最近可查的收盘；历史查询可写 `$peer-valuation 按 2025-05-09 给贵州茅台评分`。A 股可使用 BaoStock，美股可接已有 Sharadar 权限，来源和替代路径见[取数说明](references/sources.md)。凭证通过环境变量传入。

如已有具备日期与来源的[同行快照](references/snapshot.md)，从本目录运行：

```sh
python3 scripts/report.py snapshot.json report.html
```

[完整工作流程](SKILL.md) · [指标口径](references/methodology.tsv) · [MIT 许可证](LICENSE)
