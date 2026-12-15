# Component Sourcing MCP

**从一颗器件的准确型号，到一块板的选料和供货复核。** 在 Codex 里用 `$component-sourcing` 查参数、找替代、比数量价，或把核对过的结果交给 Altium Designer。已知料号时只查你问的字段。做工程选型时，再比较原厂保证值、封装、实装条件和现货。

[怎么用](#在-codex-里怎么用) · [离线试跑](examples/README.md) · [安装](#windows-安装与接入-codex) · [架构与分工](docs/architecture/README.md) · [53 个 MCP 工具](docs/architecture/tools.md) · [变更记录](CHANGELOG.md)

[![已知型号可以直接查。工程选型先筛硬条件，再核身份、适用工况和供货，按需交付 AD 字段或库副本。](docs/architecture/component-sourcing-mcp.png)](docs/architecture/README.md)

> 本页按 **`main` 主分支** 编写。[下载当前源码](https://github.com/zhr1008/component-sourcing-mcp/archive/refs/heads/main.zip)可使用下文的标准库对账、供货复核和导出示例。[v0.8.0-rc.7 预发布包](https://github.com/zhr1008/component-sourcing-mcp/releases/tag/v0.8.0-rc.7)保留打包时的程序和技能。主分支仍沿用相同的包版本号，核对具体行为时还要看来源提交。

## 在 Codex 里怎么用

| 你可以这样问 | 应该拿到什么 |
| --- | --- |
| “查 C2040 的完整型号和封装，不询价。” | 精确详情、来源和待确认字段。无需生成文件 |
| “找 3.3 V 电压基准，SOT-23，初始精度 ≤0.2%。给我三个候选。” | 满足硬条件的短名单、完整订购后缀、封装差异和原厂依据。证据不足的规格单列 |
| “只把精度放宽到 0.5%，其他不变。” | 保留前一轮 3.3 V 和封装要求，重新比较受影响的候选 |
| “这一版要装 80 块，每块用两颗。看看能否买齐。” | 先汇总 160 颗需求，再查对应库存池、起订量、购买步长和实际数量档的报价 |
| “给这批阻容找国产备选，板子和焊盘不能改。” | 同工况、同封装和可替代性核对，品牌与渠道依据、合格二供及待复验项 |
| “选定后给我可以逐格复制到 AD 的表。” | 已核 JSON 生成的 HTML，按要求追加 XLSX。两种格式使用同一份数据 |
| “给这个 C 号下载封装，做一份 AD 库副本。” | 来源资料、转换结果和逐项回读。缺少模型、页码或实物方向证据时明确标记 |

**先试一个不用联网的例子。** 在解压后的主分支根目录，运行下面的查询预检。有三个输入，其中一个重复。命令只计算查料计划，不会联系商城。

```powershell
python -X utf8 skills/component-sourcing/scripts/batch_lookup.py examples/lookup-demo.json --plan
```

预期 `input_count=3`、`unique_count=2`、`to_query=2`。继续看[四行阻容如何分组、如何生成 AD 选型表](examples/README.md)。另有[常用提问](examples/prompts.md)。

## 选型时怎么判断

**先核对能不能用，再看能不能买。** 候选来自同一系列、标称值相同，或者库存很多，都不足以证明可以直接替换。按需要逐步打开以下资料。

| 问题 | 怎么查 | 关键判断 |
| --- | --- | --- |
| 已经入库了吗 | [标准阻容库](skills/component-sourcing/references/sourcing-queries.md#标准库优先与外部检索) | 有标准索引就先读 JSON，按规格或准确料号定位。缺库时可直接外查 |
| 是同一颗吗 | [标准库回查](skills/component-sourcing/references/sourcing-queries.md#定稿前回查标准阻容库) | 区分同 C 号、同完整型号不同 C 号、字段冲突、未命中。索引与实库不符时查同版 IntLib |
| 能换吗 | [国产替代与可购性](skills/component-sourcing/references/domestic-alternatives.md) | 核制造商、后缀、保证工况、引脚、焊盘、热和资格。技术与供货条件可比时优先有依据的国产品牌 |
| 能按本批数量买到吗 | [采购与检索](skills/component-sourcing/references/sourcing-queries.md) | 同一库存池合计用量，匹配库存时点、地区、起订量、步长和数量价。缺阶梯时保留未知 |
| 会影响哪几张图或哪些测试 | [工程交接](docs/architecture/README.md#替换怎样回到原设计) | 换料若影响引脚、有效参数、封装、模型或固件，通知对应专项重验，保留原方案与回退条件 |

若要求现货但未给数量，可先查当前可售数。给定数量后才能判断能否凑齐和哪个价格档适用。国内零售和贴片库存分开看。渠道上架、品牌归属与制造地点也是不同事实。

## 能查哪些渠道

| 渠道 | 支持范围 | 启用条件 |
| --- | --- | --- |
| 立创商城 SZLCSC | 国内商品详情、参数、零售库存、人民币数量价 | 公开数据和实际可访问范围。阶梯缺失或访问受限时保留缺项 |
| 嘉立创 JLCPCB | 基础库、优选库、扩展库、贴片库存及分类 | 用装配入口查，不能用零售库存替代 |
| Mouser、DigiKey | 关键词、料号、库存和原币报价 | 分别配置 API 凭据。模拟测试覆盖接口，具体账户连通性需另验 |
| 华秋 Huaqiu | 供应商申请信息 | 适配器尚未接入，查询会报告不支持 |

[供应商申请与配置](docs/supplier-setup.md) · [完整 MCP 目录](docs/architecture/tools.md) · [查料失败时如何降级](skills/component-sourcing/references/sourcing-queries.md#失败降级)

## Windows 安装与接入 Codex

**只试离线示例**时可跳过 MCP 安装。需要实时查料时，准备 Python 3.12，下载[主分支源码](https://github.com/zhr1008/component-sourcing-mcp/archive/refs/heads/main.zip)并解压。要复现旧版可选 [rc.7 安装包](https://github.com/zhr1008/component-sourcing-mcp/releases/download/v0.8.0-rc.7/component-sourcing-mcp-v0.8.0-rc.7.zip)。从含 `pyproject.toml` 的目录打开 PowerShell。基础服务也支持 Python 3.11。

```powershell
py -3.12 -m venv .venv
& '.\.venv\Scripts\python.exe' -m pip install .
& '.\.venv\Scripts\python.exe' -m pip check
```

1. 在 Codex 的配置文件中按[配置示例](docs/codex-setup-and-validation.md)添加 `components`。把 `command` 和 `cwd` 换为刚才的虚拟环境解释器和工程目录。其他客户端可参考 [mcp.example.json](mcp.example.json)。
2. 如需使用技能，把整个 [skills/component-sourcing/](skills/component-sourcing/) 目录放入个人 `~/.agents/skills/` 或当前工程的 `.agents/skills/`。如果已经装有[硬件技能包](https://github.com/zhr1008/hardware-design-skills)，先确认现有同名技能的来源，保留一份生效副本。
3. 新开会话，先列工具，再调用不带清理参数的 `szlcsc_cache_status`。这一步只验证本机服务。需要联网时再问“用 components 查 C2040 的目录信息，不询价”。

更新前备份自己维护的 `assets/standard-passives/`。标准 JSON、配套 IntLib、供应商凭据和企业工程都由使用者自行提供。旧版使用 `$szlcsc` 的用户可迁移到 `$component-sourcing`，确认新入口生效后再处理旧副本。MCP 的 `szlcsc_*` 工具名保持兼容。

## Agent 与 Skill

`$component-sourcing` 决定该查什么、如何复用已有条件、什么时候要给出缺项。MCP 提供查询和文件工具。本地脚本完成分组、核对与导出。**只装技能不会启动服务，单独安装 MCP 也不会自动套用选型规则。**

| 常见任务 | 入口 |
| --- | --- |
| 按需求选型 | `szlcsc_select(request=…)`，硬条件放入 `conditions`。续调将返回的 `selection` 传给 `previous`。每次最多 5 个候选 |
| 已知料号或系列补查 | `szlcsc_get_part(identifier=…, include_procurement=false)` 只取技术详情。`szlcsc_discover` 扩展系列，核查覆盖范围 |
| 精确清单与重复项 | [batch_lookup.py](skills/component-sourcing/references/batch-lookup.md) 按料号去重和续跑。需求相同的行用[条件分组](skills/component-sourcing/references/selection-depth.md#批量同条件分组) |
| 复核供货 | `szlcsc_get_stock`、`szlcsc_get_pricing`、`szlcsc_jlcpcb_search`。已有快照时用 [compare_supply.py](skills/component-sourcing/scripts/compare_supply.py) 核对单个功能位 |
| 跨渠道比较 | `component_providers` 核配置，`component_search` 和 `component_get` 定身份，`component_offers` 分币种和市场列报价 |
| 需要原始资料 | `szlcsc_download_part` 取资料，`szlcsc_eda_assets` 取可用的符号、封装及模型。只下载明确需要的资产 |

同一块板的多个位号可能共用一种器件。集成方可用 [fit_parts.py](skills/component-sourcing/scripts/fit_parts.py) 的 `fit` 函数检查整板物料与共享库存。它是供程序调用的函数，运行脚本文件本身不会执行选型。[各层职责与数据流](docs/architecture/README.md)

## Altium 库与投板核对

**只要字段时**，无需安装 CAD 软件。工程选型表保留准确的订购型号、C 号、封装、来源、Comment 和中文 Description。HTML 逐格复制，Excel 按需从同一 JSON 生成。线对板针座还应记录配套胶壳、端子和每套满配量。[字段规范](skills/component-sourcing/references/ad-field-rules.md) · [导出与配套字段](skills/component-sourcing/references/ad-selection-export.md)

**需要库文件时**，用 Python 3.12+ 在同一环境安装可选扩展。转换或合并库另需 `altium-cruncher`。先检查[依赖安全记录](docs/dependency-security.md)及[转换器说明](scripts/install-altium-cruncher.ps1)。

```powershell
& '.\.venv\Scripts\python.exe' -m pip install '.[altium]'
```

- **新器件**。明确指定 C 号和新目录，再用 `szlcsc_altium_build`。以原厂页码和图号建立独立期望值，用 `szlcsc_altium_verify_bundle` 核对。缺件、方向、Pin 1、实际着色和安装几何分别记录。
- **已有库**。先扫目录、核身份和参数差异。写入前预览、备份、确认授权，保存后从目标库重新读取。只读核对可另配库文件 MCP。
- **已保存工程**。用技能内的 `inspect_saved.py` 检查 `.PrjPcb`、`.SchDoc`、`.PcbDoc` 及适用的 `.IntLib`。现场编辑状态、原生编译和 DRC 另行核验。

[一键流程与模型外观排查](docs/altium-offline.md) · [独立硬件包的建库专项](https://github.com/zhr1008/hardware-design-skills/tree/main/skills/altium-library) · [离线和现场验收边界](docs/local-validation.md)

## 开发与贡献

目前服务注册 **53 个工具、2 份资源和 2 个提示模板**。Python 模块为 `szlcsc_mcp`，CLI 为 `component-sourcing-mcp`，兼容 `szlcsc-mcp`。本地开发先看[工具目录](docs/architecture/tools.md)、[代码依赖与写入约定](docs/architecture/CODE_MAINTENANCE.md)、[协议与回归](docs/local-validation.md)、[贡献指南](CONTRIBUTING.md)和[漏洞报告](SECURITY.md)。

本项目为独立社区实现，自有代码采用 [MIT 许可证](LICENSE)。可选的 `altium-monkey` 和 `altium-cruncher` 采用 AGPL-3.0-or-later。Datasheet、图标与 CAD 资产保留上游权利。[第三方许可](THIRD_PARTY_NOTICES.md)
