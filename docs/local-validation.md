# 本地验收与发布

本公开仓库的 CI 仅运行在 GitHub-hosted runner，不向维护者开发机派发 PR。
`examples/maintainer-private-validation.yml` 是给隔离私有自动化仓库使用的非活动模板。

## 本地先验证哪一层

| 环境 | 运行入口 | 能证明什么 |
| --- | --- | --- |
| Python 与源码 | [离线示例](../examples/README.md) | 批量去重、条件分组、中文复制与文本导出 |
| 已安装 MCP 依赖 | `scripts/verify_mcp.py --all-transports` | 启动独立进程，检查工具发现、资源、提示、成功与结构化失败，核错误后仍能调用 |
| 开发与 AD 可选依赖 | `python -X utf8 -m pytest -q` | 本地逻辑、合成工件及模拟供应商回包。按实际测试结果记录跳过项 |
| 联网和供应商凭据 | [接入指南](codex-setup-and-validation.md) 中的联网验证 | 当时的访问、页面和渠道可用性，受具体账户和时效约束 |
| 已授权的工程副本与工具链 | [库与工程回读](altium-offline.md) | 指定工件的引脚、封装、参数、嵌件与实际交付范围 |

运行位置为源码根目录。以下命令使用已装 `.[dev,altium]` 的环境。协议检查使用独立缓存和回环端口，不需要实际购买、登录商城或启动 AD。最后一条需要带 Git 历史的检出目录，在源码 ZIP 中跳过。

```powershell
python -X utf8 -m pytest -q
python -X utf8 scripts/verify_mcp.py --all-transports
python -X utf8 scripts/check_publication_privacy.py
```

[公开 CI](../.github/workflows/tests.yml) 的 `sourcing-core` 在 Windows / Python 3.11 确认没有 CAD 可选包时基础协议可用。`test` 在 Windows / Python 3.12 加载可选依赖，再运行测试、隐私检查和协议验收。两项通过仍不等于全部 53 个工具都曾对真实供应商或实库执行。

## 怎样检查一个改动是否真生效

- 服务更新后先核 `sys.executable`、`szlcsc_mcp.__file__` 和来源提交，再从实际客户端列工具。若只复制了技能目录，已经安装的服务程序没有改变。
- 索引保存测试应覆盖短时文件锁和持续拒绝。短时故障恢复后只增加一次修订。始终失败时旧文件、内存版本和临时文件状态都要核对。[相关测试](../tests/test_library_management.py)
- 验收 AD 字段时，分别从 HTML 可见文本、点击复制的纯文本和 Excel 文本单元格核对。对中文、前导零、`Ω` 和 `±` 做逐字比较。导出成功不代表已写入原生库。
- 重验替代料时，分别核技术条件、品牌和渠道证据。尝试过期库存、同一库存重复使用和缺订购步长，不能被合格的品牌偏好抵消。[比较测试](../tests/test_compare_supply.py) · [整板选料测试](../tests/test_fit_parts.py)

## 历史预发布验收流程

下方命令保留 `v0.7.0-rc.4` 的专用验收办法。复现时应使用对应历史版本及独立测试目录，不能把这份计划和结果当作当前主分支的验收。

```powershell
$candidate = (git rev-parse HEAD).Trim()
$env:SZLCSC_ANTIGRAVITY_TEST_ROOT = 'D:\ComponentTest\rc4'
$env:SZLCSC_ANTIGRAVITY_LEGACY_LIBRARY = 'D:\AltiumFixtures\legacy'
.\scripts\run-antigravity-validation.ps1 `
  -Version 'v0.7.0-rc.4' -Commit $candidate `
  -TestPlan 'docs/test-plans/v0.7.0-rc.4-ANTIGRAVITY.md' `
  -ReportPath 'docs/test-reports/v0.7.0-rc.4-antigravity.md'
```

仅在有只读源 fixture 时配置 legacy-library 变量；不设置时不自动探测私人目录。
脚本需要官方 Antigravity CLI 与对应权限/登录，不能虚构没有执行的人工步骤。
报告保留精确版本、提交、执行端与 PASS/FAIL/SKIP/NOT_RUN；公开前脱敏副本，原件私存。

稳定门槛见 [RELEASE_ACCEPTANCE.md](test-plans/RELEASE_ACCEPTANCE.md)。没有匹配当前
精确提交的正式报告时只允许 Pre-release。发布工作流从 main 手动 dispatch，禁止
移动既有标签或覆盖附件；有代码变化时使用新版本。
