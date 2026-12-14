# AD 选型表本地导出

适用于需要落表的 AD 选型和明确要求文件的请求。精确料号、参数、库存或报价查询按请求回复。未指定文件的单条查料、资料核对和选型中途续筛可直接在对话交付。

## 从工具结果准备底稿

把本轮取得的 JSON 保存到本地。导出器支持 `szlcsc_select` 的 `results`、标准 MCP `structuredContent`、工具库的 `structured_content`，以及只有一个 JSON 文本块的 MCP `content`。也可以传入包裹工具结果的 JSON-RPC 响应。输入用 UTF-8，允许 BOM。

```powershell
python -X utf8 scripts/render_ad_selection.py candidates.json --draft --write-rows reviewed-selection.json
```

这一步生成待核对的 JSON。每行的 `source` 保留工具原始型号、品牌、规格、描述和证据，便于按 C 编号复查。导出读取并列的表格字段。底稿优先使用工具单独提供的 `generic_description` 和 `specific_description`，旧响应仍按 `ad_description` 兼容，未取得的描述保留「待核实」。可沿用本地索引中同一 C 号、已核对且仍适用的字段。按精确 C 编号补核商品页原字段，再核对原厂规格的电气适用性和封装。字段核对完成后，把 `reviewed` 改为 `true`。也可在数据核对阶段直接写下面的结构。

任务明确需要 AD 底稿时，同一命令也可直接读 `batch_lookup.py --output` 生成的完整报告。命中项填入 C 号、封装和链接，并保留原始记录与行号。Comment、Description 和工程字段留作待核对，未查或失败项从原报告跟进。

定稿常规贴片阻容时，在 `source` 保存逐项已核的身份、商品页和 `specs`。程序据同一组规格生成 Comment、通用和具体 Description。配置了标准库时，将最终阻容行按[回查流程](sourcing-queries.md#定稿前回查标准阻容库)复核后再定稿。选用另一 C 号时更新对应身份、商品页和规格。

## 已核对的输入规格

```json
{
  "reviewed": true,
  "rows": [
    {
      "designator": "R1",
      "purpose": "上拉",
      "component_type": "贴片电阻",
      "source": {
        "mpn": "TEST-0402",
        "brand": "FH(风华)",
        "lcsc_code": "C900000001",
        "package": "0402",
        "product_url": "https://example.org/product/C900000001",
        "specs": {"name": "贴片电阻", "value": "10kΩ", "power": "100mW", "tolerance": "±1%", "grade": "待核实"}
      }
    }
  ]
}
```

示例仅说明字段格式。常规电容将 `power` 换为 `voltage`，介质填 `grade`。附加已核参数可填 `specs.extra` 文本数组，允许内部斜杠。未知字段写「待核实」。常规阻容可省略并列规格文本，若提供将按含义对照。程序保留已核原单位、品牌和标点，并按规则生成阻容 Comment。旧六段通用和七段具体输入继续对照，旧记录没有 `source` 时，从已审核的具体描述保留完整型号和品牌并核行内一致性。新定稿应提供 `source`，有该对象时校验与来源一致。国内商品页的纯数字编号与 C 号分属不同标识，URL 明示 C 号时核查冲突。商品页和原厂的真实证据仍需实际核对。位号、用途可留空。全表无实际位号时自动省略位号列。通用描述只适用于阻容感，其他行留空，全表无阻容感时自动省略该列。商品页链接可用 HTTP/HTTPS 独立打开，点击链接单元格的字段值复制原始链接。

## 生成文件

定稿可在行内使用具名的 `specific_fields`，键依次表示 `name`、`specification`、`mpn`、`important_parameters`、`package`、`lcsc_code`、`brand`。程序以正式顺序拼接，保留字段内部合法的斜杠。单独提交具体描述字符串时执行七段校验。电容允许用 `generic_fields` 提供 `name`、`capacitance`、`voltage`、`tolerance`、`grade`、`package`，同时对照其 Comment。字段内容以已核商品页和原厂证据为准。

从技能目录运行以下命令，或使用脚本的绝对路径。程序和固定模板只用 Python 标准库。

```powershell
python -X utf8 scripts/render_ad_selection.py reviewed-selection.json --output export/ad-selection
python -X utf8 scripts/render_ad_selection.py reviewed-selection.json --output export/ad-selection --xlsx
python -X utf8 scripts/render_ad_selection.py reviewed-selection.json --output export/ad-selection --xlsx-only
```

第一条只生成 HTML。明确要两种文件时使用第二条。只要 Excel 或后续补 Excel 时用第三条，沿用同一份已核对 JSON 和输出名。Excel 的文本单元格和 HTML 字段使用同一列结构，按原值保留料号、封装和符号。输入也可用 `-` 读取 UTF-8 标准输入。确实需要待核对的文件预览时可显式加 `--draft`，HTML 标题和 Excel 工作表都会标为待核对。

用户只要链接时直接给已核链接。若还指定链接文本文件，用 `--link-only --output STEM` 读取只有 `product_url` 的 JSON，生成单行文本。

专项脚本可用 `--no-clobber` 保护已有交付物。它先检查所有目标，再逐个以仅创建新文件的方式提交。通过 `hardware_tool.py selection-export` 调用时，默认开启此保护。

## 中文与 Unicode 回读

以原商品页、已核标准库和用户指定格式生成的 JSON 字段为预期，严格用 UTF-8 解码。核导出后的实际文本和逐格复制内容与其相等，不附空格、制表符、换行、富文本或 HTML 转义残留。使用 Excel 时读回文本单元格，保持 C 号、前导零、中文品牌和特殊符号。新导出或复制链先试含中文路径、`FH(风华)`、`Ω`、`±` 和 `℃` 的标准样本。出现非预期问号、替代符、错码或字段不一致时先修复并复验。

写库或同步原理图时，从同一已核底稿取得期望字段，核 SchLib、PcbLib、SchDoc 和相关 IntLib 的实际文本。使用已安装 `altium-library` 的 `references/library-update-guard.md`，按目标版本同时校验 Unicode、兼容字段、独立参数和索引。仅凭导出表或逻辑解析正常无法确认 Components 界面和封装预览卡片。

## 线对板配套数据

已核对的板端记录可在现有行中增加 `mating`。基础 `specific_description` 填可复用的板端规格，配套尾部由程序拼接。满配端子数来自胶壳可装端子位，旧输入中的 `unused_pins` 不参与生成。项目用途及信号分配在用途列或项目针表记录。

```json
{
  "housing": {"mpn": "EXAMPLE-HOUSING", "lcsc_code": "待核实"},
  "terminal": {"mpn": "EXAMPLE-TERMINAL", "lcsc_code": "待核实"},
  "full_terminal_qty": 10
}
```

可用 `--mating-parameters FILE.json` 同时或单独输出各行的完整 Description 及 AD 独立参数。参数包括板座数量、胶壳和端子各自的 MPN/C 号/每套数量。端子两项数量字段 `Mating Terminal Qty` 和 `Mating Terminal Full Qty` 均写胶壳满配量。用 `--no-clobber` 保留既有输出。脚本不改库；写库后按实际字段从保存库读回。普通查料或无配套数据的既有选型无需增加字段。
