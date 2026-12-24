# Platform 开发

Airalogy Platform 是一个 monorepo，包含 FastAPI 后端、Vue Web 应用、共享包、部署资源、测试和本统一文档。修改代码前应阅读仓库 `AGENTS.md` 以及相关子系统文档。

## 仓库结构

| 路径                | 责任                                                             |
| ------------------- | ---------------------------------------------------------------- |
| `apps/api`          | FastAPI API、数据库模型与迁移、后台任务、存储和执行器集成。      |
| `apps/web`          | 登录后的 Vue 产品体验和部署感知导航。                            |
| `packages/*`        | 共享 UI、composable、类型、国际化和跨界面契约。                  |
| `deploy/single-lab` | 面向生产的单实验室镜像、代理配置、初始化、校验、备份与升级工具。 |
| `docs`              | Platform 公开站和镜像内本地站的唯一文档源码。                    |

## 本地开发流程

使用仓库指定的包管理器和运行时版本。按锁文件安装依赖，先运行最小相关测试，再运行受影响子系统要求的广泛检查。国际化生成类型应通过仓库脚本生成，不应手工修改。

文档开发命令：

```bash
pnpm docs:dev
DOCS_BASE=/platform/ pnpm docs:build
```

`DOCS_BASE` 是唯一的基础路径输入。GitHub Pages 公开镜像使用 `/platform/`，正式 Platform 部署使用同源 `/docs/`。根目录的 `pnpm dev` 和 `pnpm build` 会先在 Web 公共资源中生成与当前版本匹配的文档。

## 提交、推送与 CI 检查

- **pre-commit** 仅处理暂存文件的格式和快速 lint，不执行浏览器、数据库或镜像测试。
- **pre-push** 按实际待推送的提交差异选择快速检查：工作流校验、相关单元/契约测试、lint 和相关类型检查。耗时较长的数据库、容器、浏览器和生产构建会明确列为交由 CI 执行。手工调用只比较已提交内容与 upstream，不会把未提交编辑误称为已验证的推送。
- **GitHub CI** 使用同一注册检查入口，并保留 Linux/macOS 矩阵、托管运行时权限、SDK 打包、真实发布签名、镜像安装和备份恢复验收。本地通过不等于这些远端验收已经通过。

首次配置开发环境时，安装 GitHub CLI `gh`，按锁文件安装仓库依赖，然后显式安装固定版本的工作流检查器：

```bash
pnpm ci:tools:install
pnpm exec playwright install chromium
pnpm prepush:check --plan
pnpm prepush:affected --plan
pnpm prepush:full --plan
pnpm prepush:full
```

开发时可先运行 `node scripts/e2e-quick.mjs --plan` 查看本地测试范围，去掉 `--plan` 后执行。默认比较与 `origin/main` 的共同基线及本地未提交文件。也可指定单个文件，例如 `node scripts/e2e-quick.mjs tests/e2e/specs/project-navigation.spec.ts`。已知页面和测试文件只运行相关用例，按需要启动不同部署模式，遇到首个错误立即停止。共享代码或无法判断范围时回到完整浏览器测试。快速复测不替代合并或发布检查。

`ci:tools:install` 下载官方 actionlint 1.7.12，核对归档和可执行文件 SHA-256，存入被忽略的 `.cache/actionlint/`；后续每次执行重新核对字节。支持 Linux/macOS 的 x64 和 arm64。推送检查不会偷偷安装工具、联网升级或修改系统权限；缺少工具或缓存校验失败会明确阻止对应检查。actionlint 检查工作流结构和表达式，不等于 ShellCheck、全部 Shell 命令兼容性或远端权限验证。

`prepush:affected` 显式执行待推送差异涉及的扩展检查。`prepush:full` 不依赖文件差异，执行注册的完整本地检查：版本、公共服务镜像可获取性、Python 锁文件、lint、类型、API、Gateway、真实 `gh` 离线拒绝测试、Compute Runner、仪器契约、模拟浏览器与演练、发布清单及部署身份、科研数据库集成、文档、生产构建和完整浏览器 E2E。macOS 额外编译原生辅助程序；Linux 不宣称通过 macOS 编译。完整 E2E 已包含定向 AI 用例，不重复执行子集。

完整检查需要 Docker 和隔离测试基础设施，耗时明显长于普通推送，不应移到每次提交。它不执行真实仪器动作、不申请桌面权限、不推送镜像、不创建发布，也不替代真实来源证明和跨平台 CI。不得与另一组使用同一 E2E 基础设施的测试同时运行。

外部镜像预检使用临时空 Docker 配置，向镜像仓库发起有超时限制的匿名清单请求，不将本地缓存视为可获取证明。它不下载镜像层、不修改凭证、不自动选择镜像源。失败会阻止对应检查及发布；本地缓存下测试成功不代表全新安装可用。

云端浏览器全量检查分为 12 组开启 AI 的测试和 2 组关闭 AI 的测试。每组使用独立的运行器、数据库、对象存储和账号，组内只运行一个 Playwright worker。分组参考 `scripts/e2e-timings.txt` 中每个文件的耗时，可根据成功的全量运行更新估值。新增测试文件会按默认耗时加入分组。本地全量测试使用固定端口，仍按顺序运行。

只改动已建立映射的页面或单个测试文件时，PR 会运行相应的用例和部署模式。涉及未知范围、无法可靠比对、主分支缺少完整通过记录或手动触发时，执行全量检查。可运行 `node --input-type=module -e 'import { planBrowsers } from "./scripts/e2e-ci.mjs"; console.table(planBrowsers(process.argv.slice(1)).matrix.include)' apps/web/src/views/project-work/work-editor.vue` 预览分组，省略文件路径查看全量计划。

合并到主分支后，只有同一仓库六小时内成功的全量浏览器检查才可复用。合并后的文件树、两个父提交、运行器镜像、Node 与 Docker 版本和镜像清单摘要须一致，最新一次运行的每个分组和最终检查都须通过。存储与恢复验证照常执行。Actions 摘要会注明复用的运行编号，证据缺失或不一致时自动全量重跑。定向测试和复用结果不能用作发版凭证。版本变更执行全量检查，正式发布时独立核对准确提交。

仅涉及已确认的 Linux 自动化配置变更时，可省去 macOS 预检。涉及共享逻辑、原生应用或手动验证时仍保留 macOS 检查。单机构版的构建输入变化时，主分支为五个镜像准备独立的 BuildKit 缓存。PR 和手动演练仍从空数据卷启动，执行备份、恢复、升级和回退。缓存不提供数据库内容、登录状态或发版产物。

仓库管理员须在分支保护/规则集中要求 `browser-gate` 及相关源码检查，必要时替换原来的单个 `chromium` 检查。工作流文件不会配置远端规则。发布流程会独立核验同一准确提交的全部必要源码工作流，本地 hook 成功从不等于允许发布。

快速单独检查或复现 CI 步骤：

```bash
pnpm ci:check
node scripts/pre-push.mjs --check gateway-cli
node scripts/pre-push.mjs --check interface-tests
```

`scripts/pre-push.mjs` 是检查命令、环境和选择规则的共同入口。新增工作流路径或检查时，同时更新其回归测试；CI 准备脚本的测试只使用临时文件，实际权限调整仍仅允许一次性的 GitHub 托管环境。所有图形会话与实机验收保持独立、显式授权。

## 架构与契约

- [前端开发](../development/frontend)：JavaScript workspace 和 Web 构建。
- [文件存储桥接](../architecture/file-storage-bridge)：稳定文件身份和存储解析。
- [自托管架构](../architecture/self-hosted-architecture)：服务与数据位置。
- [访问控制](../access-control)：角色、授权、继承和后端执行。

应优先维护单一共享契约，避免各界面重复实现。权限、校验和运维决定应由确定性代码负责；AI 生成的叙述不能暗中改变这些决定。

## 文档边界

产品行为、公开架构、部署步骤和更新日志属于本仓库。客户服务器细节、账号密钥、私有网络拓扑、SLA 和交付记录不得进入公开仓库。帮助中心按角色显示卡片只用于优化导航，不能作为公开文档文件的权限控制。

调整导航时应保持既有公开文档路径可用。旧的独立文档仓库只作为迁移参考保留到新站上线；是否归档应单独决定。
