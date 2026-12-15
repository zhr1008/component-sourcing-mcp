# 53 个 MCP 工具，按任务查

[首页](../../README.md) · [工作流程](README.md) · [离线试跑](../../examples/README.md) · [连接与验证](../codex-setup-and-validation.md)

这里列的是服务进程通过 MCP 注册的接口。本地脚本、可选的库文件 MCP 和硬件技能包各自独立，不计入 53 项。`tools/list` 可查询本机签名。表里的必填项只列接口的 `required`，选项、业务约束和实际权限还要按当前会话核对。“无”表示接口允许不传必填参数，不表示没有默认动作或副作用。

- [按已知型号或功能找料](#按已知型号或功能找料) · 8 项
- [库存、装配和多供应商](#库存装配和多供应商) · 8 项
- [资料与转换](#资料与转换) · 12 项
- [长期器件库](#长期器件库) · 12 项
- [已有 Altium 库的目录](#已有-altium-库的目录) · 11 项
- [服务状态与缓存](#服务状态与缓存) · 2 项

## 按已知型号或功能找料

| 工具 | 接口必填项 | 何时用、看什么 |
| --- | --- | --- |
| `szlcsc_get_part` | `identifier` | 按准确 C 号或完整型号取详情。只看技术字段时设 `include_procurement=false` |
| `szlcsc_select` | `request` | 用中文需求选型。通过 `previous` 保留前轮条件，一次最多 5 个候选 |
| `szlcsc_search` | `query` | 对国内商品目录做关键词和分页检索 |
| `szlcsc_parametric_search` | `query`、`constraints` | 用结构化参数筛选，检查未知值和过滤依据 |
| `szlcsc_discover` | `query` | 找同系列、不同封装或引脚数的候选，并核搜索覆盖 |
| `szlcsc_compare_parts` | `identifiers` | 并排比较指定器件的同名字段 |
| `szlcsc_find_alternatives` | `identifier` | 按商城线索找备选。仍需原厂手册、焊盘及工况复核 |
| `szlcsc_parse_barcode` | `raw` | 解析包装码中的料号和数量。默认 `lookup=true`，识别到 C 号会尝试补查。只解码须传 `lookup=false` |

## 库存、装配和多供应商

| 工具 | 接口必填项 | 何时用、看什么 |
| --- | --- | --- |
| `szlcsc_get_stock` | `identifier` | 查国内零售库存、分仓和起订量，保留查询时刻 |
| `szlcsc_get_pricing` | `identifier` | 给定数量时按起订量、订购倍数和价格档核实际数量及总价 |
| `szlcsc_jlcpcb_search` | `query` | 查嘉立创装配分类及贴片库存，不能与零售池相加 |
| `szlcsc_jlcpcb_categories` | 无 | 取装配侧分类、子类和数量，可刷新缓存 |
| `component_providers` | 无 | 查看供应商配置、接入范围和本进程请求状态，不返回密钥 |
| `component_search` | `query` | 按关键词、封装和制造商等条件跨渠道找候选 |
| `component_get` | `provider`、`identifier` | 按渠道及 SKU 或完整型号核身份。多个包装变体需继续消歧 |
| `component_offers` | `mpn` | 分市场、币种和包装列出报价，不替用户合并库存或换汇 |

## 资料与转换

| 工具 | 接口必填项 | 何时用、看什么 |
| --- | --- | --- |
| `szlcsc_download_part` | `identifier` | 下载单颗的商品记录、可得手册及图片到约定目录 |
| `szlcsc_download_parts` | `identifiers` | 批量保存多个器件的资料目录，逐项检查结果 |
| `szlcsc_sync_datasheets` | `identifiers` | 增量同步手册和清单，核对实际取得的文件 |
| `szlcsc_eda_assets` | `identifier` | 下载可用的原始 EDA 数据、符号与封装预览、OBJ 或 STEP。每次指定全新目录，`force=false` 仍会写清单 |
| `szlcsc_altium_status` | 无 | 检查本机转换器和导入子命令的可用性 |
| `szlcsc_altium_setup` | 无 | 返回诊断与安装建议，本身不安装 |
| `szlcsc_altium_build` | `c_code` | 用户明确要下载封装或建库时，按 C 号生成独立器件包 |
| `szlcsc_altium_verify_bundle` | `bundle_dir`、`expected` | 用带页码的独立期望值复核器件包，写入核验记录 |
| `szlcsc_altium_review` | `identifier` | 只读已生成的导入报告，汇总引脚、焊盘和放置警告 |
| `szlcsc_altium_import` | `identifier` | 调用已配置的转换器做单件导入，检查产物与警告 |
| `szlcsc_altium_import_batch` | `identifiers` | 逐项批量转换，保留失败项。一次最多 50 项 |
| `szlcsc_altium_smoke_test` | `identifiers` | 针对最多 5 个料号试运行转换，可选合并。需要受控输出目录 |

## 长期器件库

| 工具 | 接口必填项 | 何时用、看什么 |
| --- | --- | --- |
| `szlcsc_library_status` | 无 | 查看已登记物料、分类与重复 CAD 组 |
| `szlcsc_library_search` | 无 | 按型号、品牌、库存记录和归档状态离线搜索 |
| `szlcsc_library_add` | `identifiers` | 登记器件，保留采购身份，按需生成 CAD |
| `szlcsc_library_sync_preview` | 无 | 联网预览元数据变化，不写器件库索引 |
| `szlcsc_library_sync` | 无 | 分批刷新采购字段。型号或封装变化需复核，不会自动重建 CAD |
| `szlcsc_library_merge` | 无 | 按分类合并已登记的独立库。执行前后另核旧件与新增件 |
| `szlcsc_library_export` | 无 | 将长期库清单写为 JSON 或带 UTF-8 BOM 的 CSV |
| `szlcsc_library_audit` | 无 | 核索引、镜像、文件和共享 CAD 的归属 |
| `szlcsc_library_orphans` | 无 | 列出没有索引引用的文件，保留原件 |
| `szlcsc_library_migration_plan` | 无 | 只读生成旧布局的迁移计划 |
| `szlcsc_library_migrate` | 无 | 默认预演迁移。批准真实执行后再备份并复制 |
| `szlcsc_library_repair` | 无 | 默认预演修复。只处理受支持的镜像和索引差异，不重建模型 |

## 已有 Altium 库的目录

| 工具 | 接口必填项 | 何时用、看什么 |
| --- | --- | --- |
| `szlcsc_ad_library_status` | 无 | 检查解析依赖、目录状态和手册核验策略 |
| `szlcsc_ad_library_scan` | `paths` | 从 SchLib、PcbLib 建立或更新可检索的目录 |
| `szlcsc_ad_library_search` | 无 | 按符号、库名、品牌、型号或 C 号查已有目录 |
| `szlcsc_ad_library_enrich` | 无 | 精确身份成立后补充渠道元数据，先核清歧义 |
| `szlcsc_ad_library_datasheets` | 无 | 为已确认的器件保存手册 |
| `szlcsc_ad_library_verification_queue` | 无 | 列出需要核实的引脚、封装、焊盘与几何证据 |
| `szlcsc_ad_library_verify` | `asset_id`、`datasheet_evidence` | 写入有手册定位的核验记录。商城封装图不能独立作证 |
| `szlcsc_ad_library_property_plan` | 无 | 预览属性写入计划，检查会保留、跳过和冲突的字段 |
| `szlcsc_ad_library_property_apply` | 无 | 默认预演和备份。明确写入时只改属性，保存后从文件重开核对 |
| `szlcsc_ad_library_export` | 无 | 导出 AD 目录、商品资料与核验状态 |
| `szlcsc_ad_library_refresh` | 无 | 增量扫描发生变化的库，并按时效刷新元数据 |

## 服务状态与缓存

| 工具 | 接口必填项 | 何时用、看什么 |
| --- | --- | --- |
| `szlcsc_healthcheck` | 无 | 检查上游搜索接口与缓存，需要联网，不能证明库存或报价可查 |
| `szlcsc_cache_status` | 无 | 不带参数时查看缓存。清空或按日清理会改动本地数据 |

## 资源和提示模板

| 入口 | 用法 |
| --- | --- |
| `szlcsc://sourcing-guide` | 读取立创选型指南 |
| `components://supplier-guide` | 读取供应商接入和比较说明 |
| `select_domestic_component` | 在 `requirements` 中给出国内选型需求 |
| `compare_supplier_offers` | 传入 `mpn` 和所需 `quantity`，组织多渠道比较 |

应用示例参见 [verify_mcp.py](../../scripts/verify_mcp.py)。脚本验证协议交互及异常后的服务可用性。测试通过不代表每个联网查询、生成器和文件写操作都已在当前机器上执行。
