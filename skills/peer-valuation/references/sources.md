# 按任务取数

先确认询问日期对应的本地交易所交易日和收盘时间，考虑市场假期、半日市、夏令时及个股停牌。公开时间采用交易所当地时区。文档链接描述接口能力，报告应另附实际记录的股票、日期、字段、数值或财报链接。保存可重算输入，切勿保存 API 密钥。

## 先锁定估值日

常规调用先走 latest 模式。两份命令中的证券代码可替换为本次目标及同行。

```sh
uv run --with exchange-calendars --with baostock python scripts/quotes.py A latest 600519.SH 000568.SZ
uv run --with exchange-calendars python scripts/quotes.py US latest AAPL
```

脚本按交易所日历识别最近已完成的收盘（含半日市），再查供应商日线覆盖的最近日期，按该日期查询全部证券。若该来源滞后，先找有交易日标记且口径一致的更新日线，或用最新可核实收盘价、市值及收盘前已披露的 TTM 数据计算。选定日后，PE 与 PS 分别在全组统一口径。若该日缺报价或个股停牌，脚本按公司、按字段独立向前查询可用历史，返回 pe_date、ps_date。使用等价来源时也要比较可核实的实际交易日，优先最近日。行情缺数可继续回溯。先用已披露的 TTM 归母盈利或 EPS 检查供应商留空的 PE；若已确认亏损，保留日期与证据，按亏损末位规则入组。记录调用时点、最近收盘日和实际采用的估值日。报价源日期较早时说明原因。财报日收盘价、缓存抓取时间和季末估值都不能替代这一步。显式指定历史估值日时才使用下面的日期参数。

## A 股

- 查询 [申万分类下载中心](https://www.swsresearch.com/institute_sw/allIndex/downloadCenter/industryType) 的分类历史文件，或用已有权限的 [Tushare 分级成分接口](https://tushare.pro/document/2?doc_id=335)。按目标证券反查叶，再查该叶及上层行业全部子行业的历史成分。Tushare 的 l3_code 是指数代码，冻结目录中的 idx 提供对应关系；节点键是六位行业代码。联合历史与现行名册，用纳入和剔除日期过滤，核对跨版本生效日、上市和退市日期及分页。2021 版以前的日期用时点披露研究映射，注明采用后出的分类框架。
- 日线可用 BaoStock。安装了 baostock 的解释器执行 `python3 scripts/quotes.py A 2025-05-09 600519.SH 000568.SZ`，返回截至该日交易状态检查后的两个倍数及各自取值日。可用隔离环境 `uv run --with baostock python scripts/quotes.py ...`。数据源不覆盖某股票（包括某些北交所记录）时，可使用已有授权的 [Tushare daily_basic](https://tushare.pro/document/2?doc_id=32) 或同花顺。注明实际字段、历史修订状态和估值口径。历史回算时，若发现服务商使用了后来公布的重述，改按当时数据重建或排除此值。
- [巨潮资讯网](https://www.cninfo.com.cn/new/commonUrl/pageOfSearch?url=disclosure/list/search) 或发行人所属交易所查合并季度财务报告。优先记录本季与去年同季收入；累计口径转换成单季要保留两份财报来源。识别同期更正的生效时间。银保证券分开解释相应收入项目。

## 美股

- 使用估值日发行人所属市场及历史 GICS 代码。获授权的同日成分文件、交易所基金或指数提供方带日期且明确列出 GICS 子行业的持仓/成分，可作为名册证据；指数或 ETF 样本需注明范围。同一行业指数也可能含补充子行业，逐股核对叶代码。上层行业取各子行业的成员并集，分别记录两个范围的选取依据。SEC SIC 与 GICS 不可直接当作同一个编码。缺少名册时查估值日前的 10-K/10-Q、20-F/6-K 和分部说明，按固定定义映射，明确“研究主业/分部”和样本内排名。
- 已授权的 [Sharadar DAILY](https://sharadar.com/docs/daily) 可执行 `python3 scripts/quotes.py US 2024-12-31 AAPL`；AAPL 有公开测试权限。其他标的可使用已配置的 SHARADAR_API_KEY。无需为执行技能购买订阅。免费替代是可验证的同日历史倍数或原始收盘与当时公开的 TTM 每股收益、股本和营业收入。只给季末或当前快照的平台无法替代任意历史日。复用本地数据要逐字段核对交易日、财报披露时间与计算方式。
- [SEC EDGAR](https://www.sec.gov/edgar/search/) 查原文。可用 [Company Facts 和 submissions](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) 定位对应的 10-Q / 10-K / 6-K / 20-F，按 accession 核对披露时间、币种和报告期间；财年末季度可能要用全年减前三季。业绩公告如已更早公开且披露了合并单季收入，应使用当时已公开的最新季度，并保留原文。外国公司仅提供半年数时不能把半年切成两个估算季度。

## 比较组的边界

默认主归属遵循标准提供方；分部补充是本 Skill 的研究归类。报告期和归属必须有当时可查的一手依据。市场分类可以是宽于细分产品的统计组，例如美股 GICS 将多种芯片设计、制造活动合并在半导体子行业，A 股申万则有更细分的设计和制造节点。日常查询不能为单个目标另造一棵树。若两套披露使用的分母含义不同，保留各自产品内的口径，在同一个分数内严格统一。
