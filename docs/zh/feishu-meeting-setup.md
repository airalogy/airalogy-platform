# 启用飞书会议预约

机构未配置飞书时，仍可正常预约线下会议或粘贴已有参会链接。

1. 在飞书开放平台创建目标租户可使用的应用，为用户身份开通日历权限 `calendar:calendar` 和 `offline_access`。确认应用能读取当前用户、取得主日历、创建和修改日程、添加参会人。面向不同客户分发时需按飞书要求完成相应审核和租户启用。
2. 将 **Platform 网页所在 HTTPS 域名**下的 `/feishu-meeting-callback.html` 注册为重定向地址。它必须与预约页面同源。反向代理和分析工具不要记录此路径的查询字符串。
3. 在 API 部署的环境变量中填入 `FEISHU_MEETING_APP_ID`、`FEISHU_MEETING_APP_SECRET`、`FEISHU_MEETING_REDIRECT_URI` 和 `FEISHU_MEETING_ORGANIZATIONS`。最后一项填允许启用的机构 UID，多个用逗号分隔，留空则关闭。部署需使用非示例的 32 字节十六进制 `AES_KEY` 加密用户凭据并独立保管备份。密钥不可写入前端、截图或 Git。服务器需能通过 HTTPS 访问 accounts.feishu.cn 和 open.feishu.cn。
4. 准备可恢复的数据备份，演练 0111 和 0112 迁移，重启 API。使用测试发起人完成授权、创建、重试、邀请、改期及取消，核对飞书侧只有一场会议，且纪要接收人看不到入会链接。模拟服务验收不能替代目标租户的真实联调。

首版按需刷新飞书侧变更，不读取用户的整个日历。未包含周期会议、自动录音、腾讯会议或 Zoom 自动建会。

接口与权限可参考飞书开放平台的[用户授权指南](https://open.feishu.cn/document/server-docs/api-call-guide/calling-process/get-access-token)和[创建日程说明](https://open.feishu.cn/document/server-docs/calendar-v4/calendar-event/create)。开发者可运行 `E2E_FEISHU_FIXTURE=1 E2E_DEPLOYMENT_MODE=single_organization pnpm e2e tests/e2e/specs/meeting-booking.spec.ts`，在本地测试账号上复测完整预约流程。
