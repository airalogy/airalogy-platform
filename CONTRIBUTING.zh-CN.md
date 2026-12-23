# 贡献指南

[English](CONTRIBUTING.md)

感谢你为 Airalogy Platform 做贡献。

## 开发原则

- 保持 Community Edition 作为自托管产品可用。
- 不要把特定部署环境假设加入公开默认配置。
- Enterprise-only 能力应通过明确扩展点接入，而不是形成 fork。
- 优先集成成熟基础设施，例如 PostgreSQL、Redis、MinIO、OIDC 和 S3-compatible storage。
- 前端用户可见文案应通过现有 i18n 系统维护。

## 单机构本地预览

安装依赖后运行 `pnpm dev:local`，在 http://127.0.0.1:3172 使用开发账号快速登录。用 `pnpm dev:stop` 停止预览。默认使用本机独立数据。

如需模拟实际组织结构，在可信环境中从获授权的单机构备份运行[只读导出](scripts/local-preview/structure.sql)。只将审核过的结构文件放在开发机仓库外的 `~/.local/share/airalogy/preview/airalogy-preview.json`（如已设置 XDG_DATA_HOME，则以该目录代替 ~/.local/share）。目录权限设为 700，文件权限设为 600。停止预览后执行 `pnpm dev:sync --offline` 导入该文件，再启动预览。请勿上传快照或原始备份。

`pnpm dev:sync` 在未配置的工作目录中默认离线导入。只有通过本机私有配置指定的工作目录才会调用取数脚本。实际目录、脚本、服务器地址和凭据由运维人员在仓库外保管。取数失败时同步停止，旧快照不会自动替代本次结果。

常规快照只保留结构。私有预览需单独授权，允许保留组织和成员名称、项目与事项正文、跟进历史。私有副本会关闭快捷登录和注册。登录信息只保存在本机私有数据目录内。即使启用了私有预览，也可以通过 `pnpm dev:sync --structure` 只刷新脱敏结构。

已有私有副本时，可用 `pnpm dev:local --aira` 启动并在「组织 AI」配置开发密钥。提问和随附的上下文会发送给模型服务商，建议用示例内容测试。普通启动仍会关闭 Aira。

刷新会新建数据库并保留旧副本，日常启动不会重置测试进度。组织关系和时间仍可能识别团队。仅在可信分支使用，勿将连接地址或凭证写入前端变量。详见[预览和恢复说明](scripts/local-preview/README.md)。

## 本地检查

后端：

```bash
pnpm api:check
```

前端：

```bash
corepack enable
pnpm install
pnpm lint
pnpm --filter @airalogy/web type-check
```

## 公开安全要求

不要提交：

- `.env` 文件
- 私钥或证书
- 生产环境凭证
- 部署环境专用 endpoint
- 生成的缓存、日志或构建产物
- 个人或 AI Agent 的执行流水账、工作站专属排障记录、逐次测试报告

可复用的测试场景、验收标准和已知限制应维护在相应测试目录的 README 中。产品变化写入更新日志；临时执行细节保留在经检查的 CI 产物或私有工作记录中，不作为长期公开文档。测试只使用模拟数据，向公开 issue 或 pull request 附加诊断材料前应先检查其内容。

提交 pull request 前运行：

```bash
rg -n "PRIVATE KEY|your-private-domain.example" .
find . -name ".env" -o -name "*.pem" -o -name "*.key"
```
