---
name: component-sourcing
description: 根据功能和电气约束选器件或替代料，按精确 C 号和 MPN 查参数、库存与数量价，核对立创/JLCPCB 或跨供应商证据，交付 AD 选型表，或按需下载 Datasheet、EasyEDA/STEP 和处理 Altium 库。
---

# 器件选型与采购

端口综合的候选须先锁定原厂型号、品牌、封装、脚位和证据工况。逻辑门保留门数、输入数和附带工况的传播时间。商品卡单点或区间不可替代保证值。仅单独部署本专项时，以上字段直接核对。

接到工作态物理位号清单时，用 `scripts/fit_parts.py` 的 `fit` 对现有商品及库存快照做全板选料。先核完整订购号、实际封装、精度与额定量纲，同池按板数累加，再比较已核国产品牌及供货。缺货反推电路参数或组合，禁止借同系列供应商模型顶替。按 `render_selection` 从同一身份生成 AD 字段，特殊端子仍按配套件专项核实。单件精确查料保持直查。

**国产优先有前提。** 进入工程替代、产品选型或批量采购前，按[品牌与在售渠道](references/domestic-alternatives.md)核制造商、完整型号、保证工况、封装引脚、资格和生命周期。同等合格时优先可信国产品牌。按实际数量刷新渠道现货、时间、MOQ 与步长，区分国内零售和贴片池。证据可用 [compare_supply.py](scripts/compare_supply.py) 复核，精确单查不强制建表。

总线上拉替代按原始单位保留阻值、精度和温度系数，回交电路专项按最差温区、外部上拉和总电容逐颗复算。`card_parameters` 仅供初筛，`lot_unverified` 仍缺起订量或步长。商品编号、品牌主体、同一库存池或关键参数相互矛盾时排除冲突项，不以国内渠道推断产地。

精确查料维持短入口。替代、降本与 ECO 交完整料号、替换维度、保证值及适用条件。库存与报价独立于可替代结论，正式工程结论回流重验。已安装 `hardware` 时按其工程决策入口交接。

按用户需要的证据和交付物选择最短流程。各层可直接进入，达到该层停点后按原任务核取料顺序、所问字段和交付格式。在线查询采用当前实际暴露的 `components` 签名。工具缺失或有证据缺口时按范围查国内商品页和原厂资料。 [独立 MCP](https://github.com/zhr1008/component-sourcing-mcp)

查询电阻、电容时，优先用 `scripts/query_passive_index.py` 查询已配置的标准阻容 JSON 索引。按规格选型且适用风华优先时，传 `--preferred-brand 'FH(风华)'`。索引缺失或证据不足时按需查询国内立创和原厂。已有配套 `.IntLib` 时，用索引中的 `symbol` 和 `footprint` 定位库件。 [标准库查询与外部检索](references/sourcing-queries.md#标准库优先与外部检索)

| 执行深度 | 用法和停点 |
| --- | --- |
| 定向查询 | 已知 C 号或完整 MPN 时先检查可用索引与手头证据，只补所问的缺项。技术详情用 `szlcsc_get_part(include_procurement=false)`，库存、数量价和装配库分别用 `szlcsc_get_stock`、`szlcsc_get_pricing`、`szlcsc_jlcpcb_search`。给所问字段和来源即可。 |
| 批量核对 | 已有料号清单时用 [批量精确查料](references/batch-lookup.md)，按原行去重，续跑用 `--reuse` 只补新增、失败和未查项。只转物料档案或补既定料号时按 `bom-material-archive` 的 CSV 终点。 |
| 候选筛选与工程选型 | 按规格筛选可用的标准阻容索引。需要外查时用 `szlcsc_select` 或按证据缺口查对应商品页与原厂，MCP 续调传 `previous=selection`。批量同规格先将同条件归为一次查询。候选初筛给匹配与缺口，确定工程选用或替代时核对最终候选并按需要出表。 [选型条件分组](references/selection-depth.md#批量同条件分组) |
| 专项核验 | 器件或 BOM 资格交 `qualify-pcba-sourcing`。要求封装下载、新建库或原厂资料时读 [资料与 AD 资产](references/altium-assets.md)，实际需核的项目另选 [现有库整理](references/altium-existing-library.md) 或 [长期归档与发布](references/archive-and-release.md)。 |

工程选型有可用标准阻容索引时，先查规格，定稿前对外查候选用 `query_passive_index.py --reconcile` 批量回查。区分同 C 号、同完整型号另一 C 号、身份冲突和未命中。链接或表格的格式变化沿用此前约定的字段；精确事实查询仍只交所问字段。 [批量复核方法](references/sourcing-queries.md#定稿前回查标准阻容库)

采购阶梯、跨供应商、扩展搜索与错误处理见 [采购与检索细则](references/sourcing-queries.md)。选择边界和重复选型的命令见 [分级流程](references/selection-depth.md)。

## 先取得必要证据

按规格选型先筛齐全部硬条件，再排序并注明结果范围。查已知料、选新料、复用已入库封装各有停点。准备新建标准件而索引未命中，或同库不同入口给出不同结果时，先按[标准库与实库对账](references/sourcing-queries.md#索引与实库不一致时)核同版实库。涉及焊接螺母、定位柱及嵌件替代，先核成品孔、台阶和安装高度，见[安装配合](references/altium-assets.md#机械件的安装配合)。

- 完整订购 MPN、渠道料号和封装独立核对。多条精确匹配时按品牌、封装和渠道身份消歧。缺失或冲突字段保留待核实，继续按证据范围交付。
- 国内库存与数量价使用立创国内来源。展示价、数量价、零售/装配库存分别处理。电气适用性和脚位/封装最终判定依原厂资料。商城和 EasyEDA 资产供核对；采购有货或库存未知均不决定电气等效。
- 只读当前任务所需的参考小节。证据仍符合本轮的身份、版本和字段需求时复用。出现具体缺口、条件或版本变化、或需要实时采购数据时补查。
- 只有候选评分时继续核对原厂脚位、封装和电气证据，再判断是否可直接替换。明确要求现货但没有数量时，查最终候选库存，等用户给出实际数量再查数量价。
- 复用已有公司/参考工程时保留源版本和身份依据。涉及系统接口变化时交给 `hardware-solution`。AD 活动文档、编译、写入、前台和外发按当前项目及宿主的具体授权处理。

## 器件字段与文件

把建议采用的器件和可复制的 AD 字段交给用户。大多数短名单默认最多五行，保留关键参数、证据链接和仍待核实的条件。依 [AD 字段规范](references/ad-field-rules.md) 核对精确 C 号商品页，复用已取得的同版证据。线对板胶壳和端子匹配明确后，用[配套数据](references/ad-selection-export.md#线对板配套数据)生成 Description 和独立参数。端子按胶壳满配，项目针脚用途写项目资料。

实际形成可用于设计的 AD 选型或替代清单时默认提供逐格复制的 HTML。找现有器件、资料、比对既定型号、查价、只补 BOM 料号等按任务停点交付。明确请求的格式优先，Excel 按需。需文件时由 [本地固定导出程序](references/ad-selection-export.md) 从已核对 JSON 出表。后补 Excel 复用该 JSON，保留已有 HTML。

中文品牌、Unicode 单位、标点和路径以核对后的具体字段为原文。使用 UTF-8 底稿，逐格对比 HTML 显示及纯文本复制值，Excel 按文本读回。同步到 AD 时将核对后的事实交给 `altium-library`，按最终库的 Unicode、兼容表示、索引和使用入口核验。 [文本保真验收](references/ad-selection-export.md#中文与-unicode-回读)
