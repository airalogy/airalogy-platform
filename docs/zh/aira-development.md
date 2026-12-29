# Aira 同仓开发

Aira 的维护源码位于 Platform 仓库。AI 核心、平台业务和前端可以在同一次修改中完成测试与交付，无需先发布 Python 或 npm 包。

## 目录与职责

| 目录                   | 职责                                                      |
| ---------------------- | --------------------------------------------------------- |
| `packages/aira-engine` | Python 模型适配、科研 AI 流程、提示词、服务端点与测试     |
| `packages/aira-client` | TypeScript 客户端和从 Python 生成的修改契约               |
| `packages/aira-vue`    | Vue 交互和修改审核组件                                    |
| `apps/api`、`apps/web` | Platform 身份、权限、业务工具、存储、审计和 Aira 产品界面 |

模型输出由 Platform 校验后执行。共用源码不改变模型、工具与平台权限之间的边界。外部 MCP 与内置 Aira 继续复用 Platform 业务服务。

## Aira 包与画布

Python 包为 `aira-engine`，导入名为 `aira_engine`。前端使用 `@airalogy/aira-client` 和 `@airalogy/aira-vue`。集成代码须使用新包名、`aira:*` 命令、`aira` 提示词标识和 `X-Aira-Operation-Id` 请求头。旧导入路径和别名已移除。

已有部署按[升级流程](single-lab-deployment.md#升级)迁移配置。开发环境如使用独立的 `apps/api/.env`，在仓库根目录运行 `python3 deploy/single-lab/scripts/aira_config.py apps/api/.env` 检查。确认后追加 `--apply /安全目录/迁移前.env`，指定一个全新的私有备份路径。若由进程管理器注入环境变量，请在配置源中同步更名。

画布位于 `apps/web/src/components/aira`。文档和协议分别提供草稿、存储和确认操作，协议还会检查当前 AIMD 源码。选区与渲染复用正式发布的 AIMD 编辑器，个人草稿、鉴权和发布流程由 Platform 管理。

## 安装与开发

在仓库根目录运行：

```sh
corepack pnpm install --frozen-lockfile
uv --directory apps/api sync --locked
corepack pnpm aira:build
```

API 的 `tool.uv.sources` 指向 `../../packages/aira-engine`，开发环境使用可编辑安装；前端消费者使用 `workspace:*`。`pnpm api:dev` 同时监听 API 和 AI Python 源码；修改前端 AI 组件后运行 `pnpm aira:build`。无需发布或升级独立 Aira 版本。Python 运行环境统一使用 `apps/api/uv.lock`。依赖变化仍需更新对应锁文件。

```sh
corepack pnpm aira:test
```

Studio 停止主动维护，源码作为历史快照保留在原 Masterbrain 仓库。本次不迁移其前端、桌面启动器、打包流程、本地工作区和资料库端点。Platform 的 Aira 使用平台自己的身份、权限与业务存储。

共享结构有变化时运行 `pnpm aira:contract:generate`，提交生成的 schema；`aira:contract:check` 检查两端一致。`aira:test` 默认排除标记为 `openai`、`qwen`、`e2e`、`integration` 的真实模型测试，并阻止未标记测试访问网络；通过离线测试不等于已验证某个模型服务在线可用。

## 构建、版本与部署

API Dockerfile 从仓库根目录构建：

```sh
docker build -f apps/api/Dockerfile -t platform-api-local .
```

生产安装使用锁定依赖和 `--no-editable`，将同仓 Python 源码构建成 wheel 安装进镜像；运行时只依赖镜像内的文件。Web 镜像先构建同仓客户端和 Vue 组件，再构建 Platform。

Platform 以 `VERSION` 和 Git SHA 标识交付版本。内部包版本无需随每次开发修改递增。两个 npm 包均为私有包，Python 包禁止公开上传。原有发布记录保留。

默认 `AIRA_CALL_MODE=package` 随 Platform 镜像更新。使用 `external` 的实例需要保留 `CHAT_API_ENDPOINT`，并在切换前核对远端服务使用相同的提示词标识、请求头与 API 契约。Platform 升级不会更新独立进程。

包名和配置迁移本身无需数据库变更，保留已有聊天、Protocol 和 Record。画布个人草稿另有数据库迁移 `0127_aira_drafts`。源码迁移、提交、部署与旧仓库归档是不同操作。生产交付继续执行现有检查、备份和恢复要求。

## 来源与后续维护

来源是 `airalogy/masterbrain` 的 `fda4d56` 提交及迁移时已存在的字段填写修复。准确提交、初始文件哈希与路径映射见 `packages/aira-engine/migration-source.json`；该清单记录迁入基线，后续修改由 Platform Git 历史管理。迁移时保留的原始说明与变更日志位于 `packages/aira-engine/history`，属于历史资料，不是当前发版指引。Apache-2.0 许可证随源码保留。

今后的 AI 开发统一在本仓库进行。原 Masterbrain 仓库在迁移提交、验证及交接说明完成后归档，停止独立发版；Studio 保留历史代码，不再主动开发或接收 Platform 更新。历史提交、标签和已发布包继续保留。本次源码迁移不会自动更新公司实例。
