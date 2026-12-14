# Datasheet、保存工程与新建 Altium 库

## Datasheet

批量同步：

```text
szlcsc_sync_datasheets(identifiers=[...], output_dir="...")
```

要求：

- 非空批次检查 `ok / processed / manifest_items`。
- `manifest.json.total_items=0` 不得当成功。
- 有失败必须报告每个器件的 C 编号/MPN/host/stage/type/message。
- 官方厂商 HTTPS PDF 允许按受控白名单下载；普通资产仍受 SZLCSC/LCSC host 约束。
- 下载结果需通过 PDF 内容检查。

## 离线操作 Altium 库与已保存工程

磁盘文件任务使用以下入口。只读核对只调用读工具。库写入在用户指定的副本进行，写后重新读取，检查步骤始终以磁盘文件为准。

本机未配置离线服务时，可参考独立 MCP 的安装说明。离线服务的目录权限由 `allowed_paths` 管理。 [离线 Altium 工具配置](https://github.com/zhr1008/component-sourcing-mcp/blob/v0.8.0-rc.7/docs/altium-offline.md)

| 输入或任务 | 使用方式 |
| --- | --- |
| `.SchLib` / `.PcbLib` 的引脚、焊盘、封装链接和几何检查 | 优先用 `altium-offline-library` MCP。用 `list_components` 查名称、`read_schlib` / `read_pcblib` 查图元、`validate_library` 查结构、`diff_libraries` 查差异。需要查看静态外观时用 `render_symbol` / `render_footprint`。 |
| 生成、复制或更新库条目 | 用 `altium-offline-library` 操作已授权的库副本。EasyEDA 转换、采购身份与 AD 属性补全仍用 `szlcsc_altium_*` / `szlcsc_ad_library_*`。可参考已装的 `altium-library` Skill 核对 Datasheet、焊盘和引脚。 |
| `.PrjPcb`、`.SchDoc`、`.PcbDoc` | 用本技能的 [inspect_saved.py](../scripts/inspect_saved.py) 读文件。先用工程清单识别目标，再把具体图纸或板文件传给脚本。 |
| `.IntLib` | 用同一脚本查看内嵌器件，按 `--component` 筛选准确库件名，取得已保存的参数和封装引用。 |
| 原理图封装链接、单针网络和驱动冲突初筛 | 如已装 `altium-schematic-review`，用它自带的 `audit_footprints.py <SchDoc> --libs <库目录>`、`net_erc.py <SchDoc>`。结合层级连接、器件分件和厂家资料复核候选问题。 |

用已安装 `altium-monkey` 的 Python 3.12 执行，例如复用 `components` 的 Altium 扩展环境。以下为在本技能目录运行的例子，也可用脚本绝对路径。

```text
python -X utf8 scripts/inspect_saved.py path/to/Design.PrjPcb
python -X utf8 scripts/inspect_saved.py path/to/Sheet.SchDoc --designator U1
python -X utf8 scripts/inspect_saved.py path/to/Board.PcbDoc --designator U1
python -X utf8 scripts/inspect_saved.py path/to/Standard.IntLib --component LIBRARY-PART-NAME
```

`PrjPcb` 列出工程登记的文档路径，`SchDoc` 给出位号、Comment、引脚数量及封装引用，`PcbDoc` 给出器件及焊盘、走线、网络数量。`IntLib` 需要支持 `AltiumIntLib` 的 `altium-monkey` 版本，输出库件名、已保存的符号参数和引脚数量，以及封装引用。输出标注 `source=saved_file`，列表默认前 30 项，可用 `--limit` 调整。仅当当前任务明确要求活动文档、未保存内容、原生编译/ERC/DRC 或 ECO 时，才走 AD 桥接。遇到离线工具缺失、解析失败或证据不足时，报告具体缺口。

## EasyEDA / 新器件 Altium 生成

### 机械件的安装配合

采购规格按图纸含义拆成列比较。螺纹、公称外径、本体高度、定位台阶直径和长度、成品安装孔及安装侧空间分开记录。商品页有多个尺寸时，保留实际 SKU 和所选尺寸行。用户要求另建一条物料时只建立该档案；替换旧 BOM 须重新证明匹配。不能用同螺纹、同品牌或泛称代替尺寸匹配。

对于单个圆形定位台阶的间隙配合，直径间隙范围为 `[孔下限−台阶上限, 孔上限−台阶下限]`，单位 mm。若只有标称值，报告名义差值和待补公差。配套 `hardware` 的 `engineering_checks.py evaluate --check mount-fit` 可复算。过盈、压铆、孔位组合、板厚与高度限制另查图纸和工艺。明确冲突时回查受影响的料号、型号、品牌、链接与使用位置，连同配套档案及选型表逐项核对。

### 复用本地库、实际放置与白模回流

用户要求放置器件时，按准确 C 号、完整 MPN 及封装先查获准的本地库。保留库内全部封装选项及当前选择；同名但料号冲突时先消歧。未命中才用同 C 号商城资产生成独立候选。已安装的 AD 面板可作为放置入口，按实际生效的版本和现场授权使用。普通查料直接交所问字段。

放置后从保存的 `.SchDoc` 运行 `scripts/inspect_saved.py Sheet.SchDoc --placement --designator U1`。按实例 UID 核来源库、符号名、全部封装选项、当前选项及目标封装引用。取消放置时核实例数与 UID 集合。中文来源优先读实际保存的 Unicode 字段；仅有未确定编码的兼容表示时报告具体字段，回原库核验。封装尺寸仍待核时列实值、原厂推荐焊盘页和差异。原厂仅给本体尺寸则保留缺项，修订候选读回实际改动和保持项后再交建库专项。

白模投诉携带查看入口、位号或库件、版本和准确 C 号。网页缩略图、下载 STEP、内嵌 STEP、板上实例与整板导出件分别留证。原件有分色时先保留原件；需转换时核样式能沿引用到达几何，并查 AD 覆盖色。在配套 `altium-library` 的 `check_pin_pad_links.py` 中按已知源件和要求设置 `--min-step-colors N`。目标为整板时须对账受影响位号与导出版次，再回相应视口或查看器复验。

### 明确要求时一键生成并核对 AD 库

只有用户明确说「一键生成／转换并核对 AD 库」或「下载封装」才走本节。只写 C 号、查询型号或做普通选型时使用查询工具。只要原始 EasyEDA 资产时调用 `szlcsc_eda_assets`。

1. 按准确的立创 C 号调用 `szlcsc_altium_build`，指定可写的新输出目录。使用 `完整订购型号_C号` 命名目录、SchLib、PcbLib 和 STEP。产物中应有嵌入的 STEP，且改名后的 PcbLib 引用须从保存的 SchLib 中读回。需用 3D 但已有转换结果未取得 STEP 时，走下节的定向原始下载，再判断是否需要自建。
2. 用户给出目标工程时，先用 `inspect_saved.py` 从已保存的 `.PrjPcb` 确认对应板文件，再将其 `.PcbDoc` 路径传给 `target_board`。多板工程按用户指定的板核对。产物与目标板分开保存。
3. 实际阅读原厂 Datasheet，确认覆盖完全一致的订购型号和封装。对照 `report_path` 中的 `observations`，把独立取得的期望值用 `szlcsc_altium_verify_bundle` 的 `expected` 提交。每项填 `group`、`field`、`value`、`source`、`reference`，Datasheet 必填实际页码 `page`。数值按报告单位和原点对齐，容差来自引用的资料。先完成有证据的字段，缺项保留待核实。
4. 核对引脚编号与定义、焊盘编号和几何、孔径、阻焊／锡膏模式及机械层用途。符号电气类型（例如默认 Passive）仅作提示。同一板的实际开窗按适用规则确定。只有看过实际 STEP 几何并与原厂图对照 Pin 1、贴板方向后才填写 `orientation`。转换器的 placement 告警也需保留。提供了目标板时，按板厂或工程规范对照已保存的物理层叠和规则。
5. 交付库文件和 `verification.json`。将 `generated` 与核验结论分开报告，分别列出已通过、不符合、待核实和提示。默认全程用离线 CAD 工具，生成资产时联网下载。任务缺少证据时继续保留待核实。只有用户另行明确要求 AD 原生 ERC／DRC、活动文档或 ECO 时才进入 AD 桥接。

`v0.8.0-rc.7` 支持 `szlcsc_altium_verify_bundle(bundle_dir=…, expected=[…], orientation=…, retain_existing=true)`。补充证据时，同一 `group` 和 `field` 的新证据覆盖旧证据。省略 `orientation` 会沿用已保存的 Pin 1 方向证据。默认 `retain_existing=false`，按本次提交的整组证据重新核验。产物或目标板的哈希已变化时，服务返回 `BUNDLE_CHANGED`。

### 单独下载、转换或诊断

#### 独立取得立创 STEP

```text
szlcsc_eda_assets(identifier="Cxxxxxx", output_root="staging/eda",
                  include_svgs=false, include_obj=false, include_step=true)
```

核 manifest 中精确 C 号、实际下载文件、STEP 内容与来源。缺转换产物、服务请求失败和源条目无 STEP 分别记录。不能以符号、封装转换结果或模型 UUID 代替文件成功。保存原文件，核制造商、MPN、Pin 1/脚位、机械定位、PCB 顶面、单位和空间包络。模型虽有来源但几何不同则按同型号原厂 STEP 或承认图修正；确无适用模型才按图自建并标近似。提取嵌件核采用的文件与放置。

下载并保留原始 STEP，交接时记录 C 号、模型标识、文件指纹和外壳、端子等表面的实际着色。网页预览和下载件分开记录。预览有色、脚本报零色或重导出后颜色减少时，先用能读逐面样式的 CAD 重开同一文件。若 STEP 确实无分色，可补取同型号有色模型或 OBJ/材质作分色依据，先核几何和方向。原始件与派生件分开留存，禁止用预览图证明 STEP 有色或因一次计数失败直接重画。建库专项再从保存库、板上实例和适用的整板导出逐级验收。

需要 EasyEDA 资产：

```text
szlcsc_eda_assets(...)
```

需要新建 Altium 库：

```text
szlcsc_altium_setup()
szlcsc_altium_status()
szlcsc_altium_import(...)
```

批量和 smoke：

```text
szlcsc_altium_import_batch(...)
szlcsc_altium_smoke_test(...)
szlcsc_altium_review(...)
```

规则：

- Altium 解析/写回需 Python 3.12+ 和显式 `[altium]` extra；默认查料安装不含解析器。启用前核对独立 MCP 固定的 lxml/Pillow 版本及已知漏洞。 [依赖安全说明](https://github.com/zhr1008/component-sourcing-mcp/blob/v0.8.0-rc.7/docs/dependency-security.md)
- `ready=true` 且 `status="ready"` 才算转换环境就绪。
- Windows 默认安装器创建 `%LOCALAPPDATA%\szlcsc-mcp\altium-cruncher` 独立环境；失效的 uv launcher 可用 `scripts/install-altium-cruncher.ps1` 修复。
- 新转换结果必须检查 `quality.symbol_footprint_links.ok` 和保存后重读证据；smoke 包含真实 Footprint implementation 检查。
- 3D 要检查实际 STEP 文件、嵌件及 placement。OBJ 仅在需要网格证据时额外下载。
- 自动生成 PASS 不代替 Altium Designer 人工核对。
- 必查 Symbol pins、Pin 1、pad number/size/pitch、推荐 land pattern、3D 原点/Z/旋转。
