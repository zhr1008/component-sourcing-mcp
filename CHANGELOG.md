# Changelog

## 未发布（main）

- **标准库和精确查料。** 规格筛选保留未确定字段与合格备选，支持按 C 号和完整订购型号批量回查。索引与同版 IntLib 对账，优先读实际保存的中文字段和封装引用。
- **国产替代和批量供货。** 技术适用性、品牌依据、渠道现货、起订量、步长和库存时效分别核实。按整板位号累加同一库存池用量，保留证据冲突和缺货原因。
- **AD 与资料交付。** 从同一份已核字段生成 HTML 和可选 XLSX，支持独立配套参数、胶壳满配数量和纯链接输出。把源 STEP、实际嵌件、板上实例和整板输出的检查分开。
- **索引保存。** 器件索引与 AD 目录共用临时文件替换流程。针对 Windows 短时文件占用有限重试，保存成功再更新内存版本。写失败时保留原有索引。
- **上手与验证。** 新版[总览与分图](docs/architecture/README.md)、[工具目录](docs/architecture/tools.md)、[离线样例](examples/README.md)和[验收说明](docs/local-validation.md)区分主分支与预发布包的范围。

## 0.8.0-rc.7

- 识别阻容选型中的紧凑阻值、公差和功率，包括毫欧、兆欧和分数瓦；候选同时提供通用和具体 AD 描述。
- 目录检索使用候选已有的详情标识，精确 C 号命中后提前结束翻页。
- 离线盘点 IntLib 内嵌符号参数和封装引用。器件包支持补充核验、保留既有证据及迁移目录后的输出定位。

## 0.8.0-rc.6

- 新增 C 号一键转换和离线核验。库名称使用 `完整型号_C号`，独立 STEP 与 PcbLib 嵌入数据逐字节核对。
- 报告分开记录引脚焊盘、阻焊锡膏、机械层、3D 朝向和可选的目标工程层叠与规则。缺少独立证据时标待核实。

## 0.8.0-rc.5

- 发布包内的 Skill 统一为 `$component-sourcing`。旧版提示词里的 `$szlcsc` 可按 README 迁移，原有 MCP 工具名和 CLI 入口继续兼容。
- 补充离线查库与已保存工程的使用路径。通过 `altium-offline-library` 读查 `.SchLib` 和 `.PcbLib`，通过 Skill 自带脚本检查已保存的 `.PrjPcb`、`.SchDoc` 和 `.PcbDoc`。
- 更新 README 架构图、下载入口和安装说明。

## 0.8.0-rc.4

- 新增中文选型入口 `szlcsc_select`。每次最多返回 5 个候选，包含立创料号、关键参数、证据和可复制的 AD Comment、Description。
- 支持沿用上一轮条件，再调整精度、封装或数量。提供采购数量后查询短名单的当前库存和数量报价。
- 参数证据参与候选排序与筛选。封装和常见介质代号可与型号区分，页面返回继续分页时保留后续候选。
- 精确查料和系列补搜支持仅查目录。取消采购数量后继续按已有技术条件筛选。
- 重排 `szlcsc` 技能的任务入口，明确目录证据、数量报价及 AD 桥接的使用边界。

## 0.8.0-rc.3

- Add bounded requirement discovery with multilingual functional queries, family expansion, deduplicated package/pin variants, partial error reporting and explicit search coverage. Preserve exact lookup identity; a missing listing never proves market absence.
- Inspect a stable 30-row upstream page independently of output limits and use upstream totals for pagination. Do not exclude candidates using stale stock/price before current detail verification; parametric discovery defaults to unspecified inventory.
- Treat AEC/ISO/ASIL requirements as evidence to verify rather than mandatory MPN text; retain actual ISO1042 model anchors and the RS485/PHY relevance guard.
- Replace legacy retail procurement with validated own-product public-page stock/MOQ and quantity-scoped prices. Separate unscoped advertised prices from quantity quotes; withhold legacy tiers when current evidence is unavailable.
- Select the product's Datasheet attachment rather than generic site compliance PDFs; exclude recommendations and session/tracking state from cached page snapshots, and share concurrent cache misses.
- Add usage-driven regressions, MCP schema validation and updated selection guidance.

## 0.8.0-rc.2

- Invalidate stale CAD verification after changed symbol, footprint or source evidence; retry failed scans and respect explicit footprint-library identities.
- Apply domestic MPN manufacturer/package filters before resolving ambiguity, preserve unknown stock, and constrain library repair to selected/shared groups with complete action reporting.
- Block migrations that cannot prove each missing asset has a matching mirror. Strengthen Datasheet identity/package evidence and validate existing PDF files before reuse.
- Expose bounded synchronization pagination and request fresh stock/price metadata. Escape formula-like CSV text across inventory and catalog exports while retaining raw JSON values.
- Make both installers target their own project, stop on native-command failures, and require successful exact-commit push CI before publication.
- Add regression tests and record the comprehensive audit, including remaining optional upstream dependency limitations.

## 0.8.0-rc.1

- Add supplier-neutral component identities, original-currency decimal price breaks, packaging offers and quantity quotes. Keep manufacturer/MPN/package ambiguity, missing inventory, retail/assembly pools and currencies explicit.
- Add `component_providers`, `component_search`, `component_get` and `component_offers`, a supplier guide Resource and comparison Prompt. Existing 45 tools retain their contracts.
- Implement official Mouser Search API v1 and DigiKey Product Information v4 with two-legged OAuth, bounded read retries, per-account persistent budgets and short TTL caches. Keys/tokens are excluded from cache URLs, public errors and normal transport logs.
- Add a private JSON credential-file option, environment overrides, blank configuration template and official application instructions. Huaqiu exposes its application channel and unsupported status pending an approved adapter contract.
- Validate new adapters through official-contract mocks; authenticated Mouser/DigiKey live validation requires each user's own approved credentials.

- Reject private email addresses across domains, UTF-16 sensitive content, registry tokens and credential filenames in the publication guard. Check every commit tree to catch sensitive filenames sharing a blob with harmless files; provide a local pre-push hook and run the guard before release publication.
- Correct package and electrical constraint matching: package pin counts stay textual, engineering decimals/scientific notation and micro symbols are recognized, and tiny capacitance values no longer compare equal through an oversized absolute tolerance.
- Preserve SI prefixes in shorthand voltage ranges and prefer explicit minimum/maximum limits over a generic range. Ambiguous multi-value strings and nonfinite scalars are not treated as numeric evidence.
- Reapply stock, price, package and brand filters after parametric detail enrichment; expose enrichment failures in candidate warnings. JLCPCB results are also checked against the requested package.
- Check optional Altium parser imports in status and before full imports. Missing parsers return `DEPENDENCY_MISSING` before network lookups, output writes or converter launch.

## 0.7.0-rc.4

Initial public snapshot of Component Sourcing MCP, with a fresh Git history.

- 45 SZLCSC/JLCPCB sourcing, datasheet/CAD, existing Altium-library and managed-library tools.
- stdio, Streamable HTTP and legacy SSE; structured errors, TTL caching and bounded upstream requests.
- Read-only multi-supplier feasibility and architecture notes for Mouser, Huaqiu and DigiKey; those adapters are not implemented in this release.
- GitHub-hosted CI, full-history privacy checks, immutable normal release publishing and an inactive private-maintainer validation template.
- Third-party AGPL dependency disclosure; Python module and legacy CLI/tool names retained for compatibility.
- Altium parsing/writing moved to an explicit `[altium]` extra; known vulnerable upstream lxml/Pillow pins disclosed and excluded from default sourcing installations. Missing parsers provide an installation hint.

This is a pre-release. Full manual Altium/Datasheet manufacturing acceptance is not complete.
