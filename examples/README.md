# 在本地试跑三个选型步骤

[首页](../README.md) · [流程图](../docs/architecture/README.md) · [在线提问示例](prompts.md) · [服务验证](../docs/local-validation.md)

在 **主分支根目录**打开 PowerShell，使用 Python 3.11 或更新版本。三个例子可以分别运行，只需要本地文件和 Python 标准库。前两步不写文件，第三步生成 HTML 和 XLSX。全过程无需连接供应商或 Altium。

## 1. 有了准确料号，先看要查几次

[lookup-demo.json](lookup-demo.json) 有三项输入，其中第一个 C 号出现了两次。

```powershell
python -X utf8 skills/component-sourcing/scripts/batch_lookup.py examples/lookup-demo.json --plan
```

| 字段 | 预期 | 如何解读 |
| --- | ---: | --- |
| `input_count` | 3 | 输入记录数 |
| `unique_count` | 2 | 去重后的查询键 |
| `reused` | 0 | 本次未提供可以复用的报告 |
| `to_query` | 2 | 真正执行时仍要查的数量 |

`planned` 表示只生成查询计划。示例中的编号仅用于去重，不作选型推荐。联网查询另按[批量查料](../skills/component-sourcing/references/batch-lookup.md)运行。需要当前库存时核查实时渠道，不沿用旧报告的存量。

## 2. 未确定型号，哪些行可以共用一次选型

[parts-demo.csv](parts-demo.csv) 有四颗 0603 电阻。它们同为 10 kΩ、100 mW，公差条件不同。下面把所有影响选料的列作为分组依据。

```powershell
python -X utf8 skills/component-sourcing/scripts/plan_selection_groups.py examples/parts-demo.csv --key 品类 --key 阻值 --key 封装 --key 公差 --key 功率 --reference 位号
```

| 位号 | 预计去向 | 原因 |
| --- | --- | --- |
| R1 和 R2 | 第 1 组 | 相同的 ±1% 条件 |
| R3 | 第 2 组 | 需要 ±0.1%，不能跟随第一组 |
| R4 | `ungrouped` | 公差待核实，应回查原设计或需求 |

这个例子**预期返回 `partial` 和退出码 1**。两组共三行可继续，第四行不能被静默放宽。实际工程有耐压、温漂或其他限制时，应把这些列也加为 `--key`。要看完整通过的例子，在新副本中把 R4 的公差补为 `±1%`，重新运行。此时分组数仍为 2，未分组行数应为 0。

## 3. 有已核数据，生成可复制的 AD 字段

[ad-rows-demo.json](ad-rows-demo.json) 是另一颗虚构的 0402 电阻，与上面的分组无关。`TEST-0402`、示例品牌和 `example.org` 仅用于检查格式。`reviewed: true` 用来演示已核底稿的导出分支，没有商品、库存或采购意义。

```powershell
python -X utf8 skills/component-sourcing/scripts/render_ad_selection.py examples/ad-rows-demo.json --output ad-demo --no-clobber
python -X utf8 skills/component-sourcing/scripts/render_ad_selection.py examples/ad-rows-demo.json --output ad-demo --xlsx-only --no-clobber
```

先打开 `ad-demo.html`，点击“通用描述”单元格，把结果粘贴到纯文本编辑器，应得到下列一行。

```text
贴片电阻/10kΩ/100mW/±1%/待核实/0402
```

第二条命令复用输入，只补 `ad-demo.xlsx`。检查封装代码仍为四位文本 `0402`，具体描述保留 `TEST-0402`、C 号和中文品牌。再次执行同一个写入命令时，`--no-clobber` 会阻止覆盖。可换一个输出名前缀重跑。

有真实数据时按[字段规范](../skills/component-sourcing/references/ad-field-rules.md)核原厂和商品页，再按[导出流程](../skills/component-sourcing/references/ad-selection-export.md)生成文件。尚未核对的输入用 `--draft`，不可为了出表手改审核状态。

## 若还要复核货源

在已安装开发依赖的环境可以另跑下面两组离线测试，查看同一库存池的用量累加、品牌软偏好、过期记录和步长缺失等反例。夹具里的数量与报价都是模拟数据。

```powershell
python -X utf8 -m pytest -q tests/test_compare_supply.py tests/test_fit_parts.py
```

真实业务先准备[品牌、渠道与工况证据](../skills/component-sourcing/references/domestic-alternatives.md)，再决定是否可替换、是否够量和是否需要回到原设计重验。
