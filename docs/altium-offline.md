# 离线处理 Altium 库与已保存的工程

在 Codex 里用 `$component-sourcing` 发起任务即可。先指定要看的是哪份磁盘文件，库要写入时注明目标副本。

- 「用 $component-sourcing 核对这份 PcbLib 里指定封装的焊盘，并和另一份库比较。」
- 「用 $component-sourcing 读这份 PrjPcb，列出工程文档，然后检查指定 SchDoc 的器件和封装引用。」

## 一键下载、转换并核对

明确给出国内立创 C 号并要求「一键生成 AD 库」或「下载封装」时，Skill 调用 `szlcsc_altium_build`。Python 3.12+、`[altium]` 扩展和 `altium-cruncher` 就绪后，即可下载 EasyEDA 源数据和可用的 Datasheet、转换两种库、嵌入 STEP 并离线读回。它为每个 C 号生成一个独立目录，库文件、独立 STEP 和 PDF 使用 `完整型号_C号` 命名。文件名中的斜杠等非法字符转为下划线，报告保留原型号。同名目录已有产物时，核对现有产物或指定新的输出目录。

有目标工程时，从 `.PrjPcb` 确认对应的已保存 `.PcbDoc`，把其路径传给 `target_board`。流程只读取该板文件，报告列出解析到的物理层叠和已保存规则。若工程有多块板，先确定板文件。

核验使用产物里的 `verification.json`。Agent 实际阅读原厂 PDF，对照同一订购型号和封装的引脚表、机械尺寸及推荐焊盘图。再将带页码的独立期望值提交给 `szlcsc_altium_verify_bundle`，工具与读回值比较并更新报告。必要时按库规范、板厂规范或工程规范核对缺少原厂规定的项目。

| 核验项 | 依据与边界 |
| --- | --- |
| 引脚、焊盘 | 核对编号、名称、尺寸、位置、所在层和孔径。坐标比较须统一毫米、原点和朝向。符号引脚的电气类型差异（如默认 Passive）单独提示。 |
| 阻焊、锡膏 | 记录跟随规则或手动设置，并核对读到的手动扩展。跟随规则时，实际开窗属于具体器件实例的有效规则，缺证据保持待核实。 |
| 机械层、3D | 对照库规范核对层用途，从保存的库中验证 3D Body 引用及嵌入模型，记录旋转与悬高。Pin 1、方向和贴板位置需要根据实际 3D 几何与原厂图取证。 |
| 工程层叠和规则 | 可比较保存的层序、厚度、材料、规则定义与规范。原生 DRC、项目级规则解析及实际间隙验证保留待核实。 |

查型号或做选型时无需调用该流程。该流程的下载需要网络，后续转换与读回无需启动 AD。结果的 `generated` 表示产物生成，`review_status` 表示证据核验进度，两者分别报告。

## 模型为什么可能显示成白色

先确认看到的是商城预览、下载件、封装库预览、板上的某个位号，还是整板导出的 STEP。即使几何相同，各处使用的模型版本和颜色来源也可能不同。先查发生变化的第一处。

| 顺序 | 取证位置 | 先检查什么 | 有差异时怎么处理 |
| --- | --- | --- | --- |
| 1 | 立创商品页与源文件 | 准确 C 号、完整型号、封装、模型标识、下载清单与文件摘要 | 如果一键转换没有取得模型，定向补取原始 STEP。区分下载失败、没有 STEP、转换过程丢件 |
| 2 | 源 STEP | 让支持装配及逐面样式的 CAD 重新打开，分别看外壳、端子等表面 | 只找到颜色声明不能证明颜色作用到了面。解析不到样式时保留待验，不能仅凭一次统计重画 |
| 3 | 保存的 PcbLib | 重新读取 3D Body，核外链或嵌入、模型引用、载荷摘要、旋转和悬高 | 独立件有色而嵌件不符时，先查转换、重命名与引用。明确要求原样嵌入时比较实际字节 |
| 4 | 板上位号 | 确认已放置实例使用的封装版本、模型及覆盖色 | 库正确而板上不同，核是否仍引用旧实例、显示设置是否覆盖原材质 |
| 5 | 最终交付 | 在接收端重新打开实际导出文件，对照关键位号和原生视口 | 只有导出件失色时检查导出与接收软件。未取得视口或导出件时只报已核层级 |

需要补取 STEP 时，在已配置的 MCP 客户端传入下面的参数。将 `identifier` 改为准确 C 号，`output_root` 换成**已经确认未使用的新目录**，相对路径从服务进程的工作目录算起。

```json
{
  "identifier": "Cxxxxxx",
  "output_root": "staging/model-check/new-run-01",
  "include_step": true,
  "include_svgs": false,
  "include_obj": false,
  "force": false
}
```

工具名为 `szlcsc_eda_assets`。默认 `force=true`，可能替换已有源文件。即便设为 `false`，同一目录中的 `eda_manifest.json` 也会重写。再次获取时换一个全新目录，确保前一次的模型与清单都可以回溯。

网页可能展示的是带材质的网格，不能据网页预览断言 STEP 已带色。确认源 STEP 缺少分色后，优先找同型号有色原件，或用已核 OBJ 及材质作分色依据。核对 Pin 1、尺寸、原点、朝向和贴板面后再用派生件。没有合适来源才按承认图自建，标出近似处。

本仓库负责获取和核对器件包。板级清点、嵌件和导出验收可交给另装的 [Hardware Design Skills](https://github.com/zhr1008/hardware-design-skills/blob/main/skills/altium-library/references/board-step-release-record.md)。这些程序不是当前 MCP 自动执行的步骤。[原始模型的定向获取方法](../skills/component-sourcing/references/altium-assets.md)

## 已有库怎样安全更新

1. **先区分操作。** 查符号、补属性、合并新件和更新工程实例是四件事。先列库文件、目标对象、需要修改的字段和必须保持不变的内容。检查目标版本，留可恢复的原件与摘要。
2. **在独立目录试写。** 参数补全先用 `szlcsc_ad_library_property_plan`，再确认 `szlcsc_ad_library_property_apply` 的预演结果。合并时先记录原来每个符号、封装和模型的身份。发现同名不同内容时先解决冲突。
3. **从磁盘重新打开。** 比对旧件、新件、全部封装选项、默认选择、引脚到焊盘的映射和模型。核中文 Description、品牌、独立参数、Unicode 原文、兼容表示与索引。遇到问号、错码、断链或消失的旧件时，保留原库并停止替换。
4. **查实际消费入口。** 针座的配套规格及独立参数都按胶壳满配量核对，实接数量写入项目资料。发布 IntLib 时应核真实内嵌的符号、参数与封装，不能只看外部源库。工程已有实例时再读实例的 UID 和选中封装。库文件写入成功不等于工程已经更新。

[维护现有库](../skills/component-sourcing/references/altium-existing-library.md) · [配套与中文导出](../skills/component-sourcing/references/ad-selection-export.md) · [独立的合库验收](https://github.com/zhr1008/hardware-design-skills/blob/main/skills/altium-library/references/library-update-guard.md)

## 库文件 MCP

按上游说明安装已验证的 **v1.4.0** 二进制。Windows 可下载发布页的 x86_64 ZIP，核对上游 SHA-256，并用 `gh attestation verify <ZIP 文件> --repo embedded-society/altium-designer-mcp` 验证构建证明。解压后在同目录新建配置文件，只填你希望 MCP 可访问的库目录。下面的目录是示例，建议先用拷贝出来的库验证。 [上游发布页](https://github.com/embedded-society/altium-designer-mcp/releases/tag/v1.4.0)

```json
{
  "allowed_paths": ["D:/AltiumLibraryWork"]
}
```

在 Codex 配置中加入独立服务，改成实际路径。

```toml
[mcp_servers.altium-offline-library]
command = 'D:/Tools/altium-designer-mcp/altium-designer-mcp.exe'
args = ['D:/Tools/altium-designer-mcp/library-config.json']
```

重连后用 `list_components` 和 `validate_library` 检查一个库。服务直接处理库文件，可读取符号引脚、封装链接和焊盘，支持库差异比较和离线写库。它也提供会改文件的工具，因此 `allowed_paths` 应只包含用户允许访问和改写的目录。 [上游工具与参数](https://github.com/embedded-society/altium-designer-mcp/blob/v1.4.0/docs/TOOLS.md)

## 工程、原理图和 PCB

使用已安装 `altium-monkey` 的 Python 3.12 环境，例如本项目安装 `.[altium]` 的环境。运行 [inspect_saved.py](../skills/component-sourcing/scripts/inspect_saved.py)，或运行安装后的 `component-sourcing` Skill 目录下的同一脚本。

| 文件 | 离线结果 |
| --- | --- |
| `.PrjPcb` | 已登记的成员文档清单，以此选定要进一步检查的文件。 |
| `.SchDoc` | 位号、Comment、引脚数量、封装引用等。 |
| `.PcbDoc` | 位号、封装、层面、位置以及焊盘、走线和网络数量。 |
| `.IntLib` | 读内嵌的实际库件，按符号核对中文描述、参数和封装链接。 |

从本仓库根目录执行，下列文件名、符号名和位号换成获准只读的副本。

```powershell
python -X utf8 skills/component-sourcing/scripts/inspect_saved.py Design.PrjPcb
python -X utf8 skills/component-sourcing/scripts/inspect_saved.py Sheet.SchDoc --placement --designator U1
python -X utf8 skills/component-sourcing/scripts/inspect_saved.py Board.PcbDoc --designator U1
python -X utf8 skills/component-sourcing/scripts/inspect_saved.py Standard.IntLib --component LIBRARY-PART-NAME
```

如果全局已装 ScottJeong 的 `altium-library` 与 `altium-schematic-review`，前者补充库制作和核对方法，后者的 `audit_footprints.py` 与 `net_erc.py` 可检查封装引用及网络问题候选。本项目复用了这些离线流程的思想和脚本入口，核对的上游提交为 `586ca3db7a9ee3dc5935c38a0a89c7704b6b6b1f`。 [上游 Skills](https://github.com/scottjeong/altium-claude-skills/tree/586ca3db7a9ee3dc5935c38a0a89c7704b6b6b1f)

离线报告的输入是磁盘上的已保存文件。原理图网络初筛依赖解析器覆盖范围，判定缺陷时还需核对分件、层级连接与厂家资料。需要查看未保存变更、运行 AD 原生 ERC/DRC 或做 ECO 时，按现场任务使用 AD。
