# 外部 Agent 接入

用户可以让 Codex 或其他 MCP 客户端访问本人获授权的项目。Platform 统一执行权限、严格数据校验和 Record 修订留痕。这些确定性操作不依赖 Aira、Aira 或模型服务是否开启。

本功能覆盖 [Issue #11](https://github.com/airalogy/platform/issues/11) 和 [Issue #22](https://github.com/airalogy/platform/issues/22) 的科研闭环：限权读取、导入和修订、不可变分析快照、私有外部分析成果与经确认的 Protocol 发布。项目登记、经营收支和文件下载各有独立权限。

## 开启与连接

1. 组织所有者或管理员在**组织管理 → 设置 → 外部工具访问策略**开启访问，默认关闭。需先确认组织允许外部工具及其模型提供方处理返回的数据。
2. 可填写禁止外部读取的顶层 Record 变量 ID，每行一个，适用于整个 Lab，包括公共 Project。修改策略会使尚未执行的确认失效。
3. 进入**项目 → 分析 → 分析报告 → 连接外部 AI**，当前项目会自动带入。按需选择**项目文档**、**只读查看**、**分析并回存报告**或**编写协议**等用途。要让同一个连接提交文档并跟进事项，请在**项目文档**下勾选需要的写入权限，再从**自定义权限**中添加协作读写权限。核对权限、填写授权名称及 1–90 天有效期。可在**账号设置 → 外部 AI 工具**中跨项目管理连接。用户须保留机构成员身份和项目访问权限，令牌不会扩大本人权限。
4. 令牌只显示一次，请安全保存。服务端仅保存 SHA-256 摘要。不要使用网页登录令牌或旧 API Key 替代。
5. 在客户端私密配置令牌。同源部署的 MCP 地址为 `https://your-platform.example/api/mcp`，设置页面会生成当前实例的连接命令：

```sh
codex mcp add airalogy-1a2b3c4d --url https://your-platform.example/api/mcp --bearer-token-env-var AIRALOGY_PLATFORM_TOKEN_1A2B3C4D
```

上例中的编号仅供示意，请使用页面为该连接生成的命令与变量名。已有配置仍然有效。通过客户端的安全环境配置设置 `AIRALOGY_PLATFORM_TOKEN_1A2B3C4D`。不要把令牌粘贴进对话、代码仓库、共享文档或连接命令。桌面应用不一定继承已打开终端的环境变量，配置后需从正确环境重启。客户端配置详见 [Codex MCP 文档](https://developers.openai.com/codex/mcp/)。

撤销后，后续调用立即失效，未执行请求同时取消。服务端每次重新检查令牌到期、账号凭据失效、Lab/Project 成员关系和策略。撤销前已经提交的操作仍是普通 Record，历史保留。

个人 SDK 密钥用于文件和实验记录接口。连接外部 AI 时请单独授权。在个人设置或 OAuth 确认页可选择单个项目、同一组织内的指定项目，或明确选择持续授权。「全选当前项目」只保存本次名单。「持续授权」在连接到期或撤销前，自动纳入账号以后在该组织获得访问权的项目。已有连接保留原授权范围。多项目连接先调用 `list_authorized_projects`，再将选定的 `project_id` 传给项目工具。每次调用都检查当前账号的项目权限，财务操作还会检查对应项目的账簿角色。

## 为自己的账号连接外部 AI

组织开关允许成员建立连接。每位成员在自己的账号设置中授权，连接使用该成员当前的项目和业务权限。客户端共用同一个 MCP 地址，各成员分别登录授权或私下配置自己的令牌。请勿共用令牌。可以先调用 `access_context` 核对账号、目标和授权范围。在客户端刷新工具列表可查看连接目前支持的操作。服务端会在每次调用时重新校验，即使客户端还保留着旧工具列表。

| 要做的事 | 设置入口及权限 | 调用 |
| --- | --- | --- |
| 查项目、建私有项目 | 账号设置 → 外部 AI 工具 → 组织建项。组织所有者或管理员选择一个组织，勾选查找、创建所需权限 | `find_organization_project`、`create_private_project` |
| 查项目收支、净现金 | 选择目标项目并勾选「查看项目收支」。账号须能查看该项目已启用的经营账 | `list_project_cash` |
| 登记实际到账或付款 | 有收支登记权限的成员在同一项目勾选「登记实际收付款」 | `record_project_cash` |

例如先用 `{"by":"contract_number","query":"DEMO-001"}` 查重。支持精确项目名、标识和已登记的合同号。建项需要稳定的 UUID 格式 `request_id`、项目 `uid` 和 `name`，可附 `description`、`contract_number`。合同号用于查重和查找，签约状态仍由商务流程记录。成功后打开返回的项目链接核对，按需在平台启用账本和分配财务角色。

项目开账后，项目所有者可以管理该项目的合同和收支，MCP 连接还需单独勾选相应权限。其他成员同时经办这两类业务时，可在项目经营设置中授予「负责人兼财务」。

通过 MCP 登记合同并关联已有收入时，先用 `access_context` 核对当前连接的项目和权限。调用 `check_contract_receipt_access` 可以列出尚缺的连接权限和当前账号无权授予的权限。若只是连接缺权，在客户端的重新授权提示中继续使用当前连接（如 Primary）。若客户端没有显示提示，打开该应用已连接的账号，选择原连接重新授权，再选回同一项目。账号业务权限不足时，先在项目内核对经营权限。

在授权页点击「登记合同并关联已有到账」，一次选中「查看项目合同及收款汇总」「登记已签合同」「查看项目收支」和「关联已有收入到合同」。同一项目范围内，预设会保留原连接已有的权限（含已授权的「登记实际收付款」），并列出本次补充项。如果有多条候选连接，用检查结果里的 `connection_reference` 核对授权页显示的编号，选中原连接后再点预设并确认。若按钮提示客户端未请求某项权限，请从原连接重新发起包含这些权限的 OAuth 请求。授权完成后刷新工具列表，再调用检查工具。先用 `list_project_contracts` 按合同号查重。`matched_totals`（兼容字段 `totals`）汇总全部匹配的已签合同，`project_totals` 汇总当前项目全部已签合同；金额单位均为分。无匹配时前者为零，翻页不会改变两项合计。查重后再用 `register_project_contract` 填入含税金额及实际签署日期。通过 `list_project_cash` 取得已有客户收入的 ID 和版本，调用 `link_project_receipt` 后回读原流水及合同汇总。每次写入使用独立的 request_id，重试原操作时沿用该 ID。

点击「全选可用权限」可选中客户端申请的常规项目权限。如果还希望直接上传会议材料或直接发布新协议，确认授权前须单独选择对应模式。

收支金额使用人民币整数分。例如收到 100 元，发送 `{"request_id":"11111111-1111-4111-8111-111111111111","cash":{"kind":"cash","title":"示例收款","day":"2025-01-10","direction":"in","receipt_purpose":"customer_receipt","amount":10000}}`。每笔新业务生成新的 UUID；网络重试沿用原请求与 UUID。相同请求返回原结果，修改内容后复用 UUID 会被拒绝。客户回款用途为 `customer_receipt`，押金退回等其他收入用 `other_income`，并计入现金流。支出方向用 `out`。核对返回的账本链接，或用 `list_project_cash` 检查总收款、总付款及净现金。

支持 MCP 的客户端连接当前实例的 `/api/mcp`。使用受限令牌的 HTTP 客户端也可以向 `/api/external-access/tools/<工具名>` POST 同一份 JSON。OAuth 客户端在发起授权时分别请求组织权限 `projects:find projects:create` 或项目权限 `cash:read cash:create`，在浏览器完成个人授权。管理员撤销成员角色或关闭账本后，原连接的相应操作立即失效。

## 提交项目文档并关联事项

每位成员用自己的账号进入「连接外部 AI」，确认账号和单个项目后选择「项目文档」。默认只读（`documents:read`）。有项目写入权限的成员可以分别勾选新建文档（`documents:create:direct`）和更新自己创建的文档（`documents:update:direct`）。全选常规权限、写作辅助或已有的新建权限都不会自动开启更新。给不同客户端分别授权，方便独立撤销。项目草稿对有权限的项目成员可见。仅自己可见的内容请使用 `save_personal_draft`。

1. 调用 `access_context` 核对项目和授权。用 `list_context_assets` 按标题查重，指定 `kind=document`，按 `next_after_id` 翻页。已有文档可用 `read_context_asset` 读取。
2. 向 `create_project_document` 传入 `title`、AIMD 正文 `body` 和唯一的 `request_id`。同一连接重试时沿用请求 ID 和原始内容。默认保存项目草稿。仅在用户明确要求提交正式版时使用 `submit=true`，平台校验并保存首版快照。校验失败时不会留下文档。此工具不能覆盖已有文档。
3. 更新时用 `read_context_asset` 读取原文和版本号。有 `next_offset` 时按该偏移继续读取，并传入首次返回的摘要值 `expected_digest`。核对目标后，调用 `update_project_document`，传入 `document_id`、`expected_revision`、完整的新正文 `body` 和新的 `request_id`。重试同一请求时保留原参数。默认保存项目草稿，明确要求提交新版本时才加 `submit=true`。仅替换正文，保留文档 ID、标题和历史版本。遇到版本变化、网页未完成的个人编辑、原文被遮盖或结构化数据需要确认时，请先回到网页核对。
4. 如需交付给事项，另行授权读写协作内容。调用 `get_project_work` 获取当前版本，把文档回执中的 `evidence` 对象放入 `add_project_work_note` 的 `evidence` 数组，使用 `kind=progress` 说明交付内容。链接固定到同一项目内可读的具体版本。
5. 发布跟进不会变更事项状态。仅在用户要求且完成条件满足时，以最新事项版本和新的请求 ID 调用 `set_project_work_review_state`。通过 `list_project_work_activity` 和 `get_project_work` 核对交付和状态。

事项进展始终以实际操作账号署名。点击姓名可查看成员账号。在事项跟进或文档版本历史中点击「通过外部 AI」，可核对授权账号和连接编号。只有授权人能查看自己的连接名称、撤销或到期信息，并从「管理我的连接」进入账号设置。机构内姓名变更后，两处都显示当前姓名，原始提交快照不变。没有来源标记的历史记录不推断写入方式。

## 查找历史讨论与起草工作报告

例如，向 Codex 提问「过去三个月，哪次项目会上讨论过离线草稿？列出日期、原文和会议链接，再核对关联事项现在的状态。」连接多个项目时先用 `list_authorized_projects` 确认范围，逐个项目查询。会议或文档中的文字只用作资料。区分与会者的提议、会议决定和实际完成情况。

- **会议纪要**　授予协作读取权限。用 `list_meetings` 的 `q` 搜索标题和纪要，`status=held` 限定已召开会议。可按 `participant_id`、起止日期和时区筛选。正文命中时返回 `minutes_excerpt`。用 `get_meeting` 核对上下文和关联事项。
- **逐字稿**　在自定义权限中另选「搜索我有权查看的项目会议逐字稿」。`search_meeting_transcripts` 只查本人能查看原始材料的已召开项目会议，按关键词匹配已保存的文本段，返回会议链接、片段，以及原稿中已有的发言人和时间码。它不会转写音频。没有命中不能证明会议中从未提过。
- **协议与记录**　`list_protocols` 按名称或 UID 查找。另授予记录读取权限后，`search_records` 可查整个项目或单个协议的最新可见版本，按记录编号、修订日期和允许读取的变量、步骤、核对项过滤。组织屏蔽的字段不参与搜索。另行授权的项目资料可用 `list_context_assets` 查询。

日期参数 `date_from`、`date_to` 含首尾两天。请指定 `time_zone`，如 `Asia/Shanghai`。会议列表按 `page` 翻页。返回 `next_offset` 的工具即使本页为空也应继续，直到该值为空。

在**账号设置 → 外部 AI 工具**选择「工作回顾与文档写作」。已有连接不会自动获得新的写作或逐字稿权限。工作回顾中选择项目、成员和日期，再点击「在 Codex 中分析」或从报告入口选择「在 Codex 中起草」。核对实际覆盖的项目，打开 Codex 后自行发送。交接最多有效一小时，绑定到所选连接，撤销授权后立即失效。

1. 从页面交接时用 `read_writing_context` 和 `handoff_id` 读取资料。也可以从 Codex 用 `read_work_review` 发起项目回顾。回顾只包含授权项目活动，排除仅属于组织的会议、附件和实验记录原值。
2. 要求保存时用 `save_personal_draft` 创建个人草稿。报告使用交接 ID 或显式的 `review` 和 `period`，保留返回的 `citation` 标记。平台核对来源后生成链接。重试同一次保存应复用 `request_id`。普通文档草稿可省略报告参数。
3. 修改已有文档时，在本人可编辑的草稿中选择「在 Codex 中共写」。仅交接当前已保存版本。用 `preview_document_edit` 提交建议，用户在平台核对差异并确认后才保存。原文被遮蔽或版本已变化时无法覆盖。

## 查看报告和确认操作

回到**项目 → 分析 → 分析报告**，按时间倒序查看报告，按标题搜索已加载结果，或点击**加载更早的报告**继续浏览。打开报告即可查看方法、局限、准确来源快照并下载附件。报告仍仅提交者本人可见；入口放在项目内不代表自动向所有项目成员共享。

待确认操作显示在报告列表上方。工具返回的确认链接会直接打开当前项目中的对应请求，保存结果链接会打开对应报告。已完成操作可单独展开查看。通过**管理连接**撤销当前项目凭据，或到账号设置跨项目管理。连接检查仅证明令牌能访问平台，不代表外部客户端已经配置完成；请在客户端使用向导提供的只读探索任务开始验证。

## 完成一次导入

让已连接工具依次执行：

1. 调用 `access_context`、`list_protocols` 和 `get_protocol`，确认保存位置并取得标准 CSV 表头。
2. 按 `csv_template` 返回的表头整理 CSV，每行一条 Record。实测值填在 `var.<id>`，可勾选步骤的完成状态填在 `step.<id>.checked`，核对结果填在 `check.<id>.checked`，备注填在对应的 `.annotation` 列。已知状态填 `true` 或 `false`，未观察的步骤或核对项留空。必填字段仍按该版本的协议校验。
3. 调用 `preview_import`，传入 Protocol ID、CSV 文本和唯一 `request_key`。平台复用现有导入器逐行校验；失败时返回有限的错误行、字段及类型，**不创建任何 Record**。
4. 用户本人打开返回的确认链接，在 Platform 登录创建令牌的同一账号，核对保存位置、记录数、Protocol 版本和完整 CSV，然后确认或拒绝。**外部令牌不能自行确认写入。**
5. 回到外部工具，以操作 ID 调用 `execute_operation`。执行时不能替换输入；成功返回已保存的 Record ID 和页面链接。

确认请求从预览开始 15 分钟后失效，用户确认不延长有效期。这是临时操作请求，不是 Record 草稿。修改输入需重新预览并使用新请求键；相同请求键和相同输入返回同一请求，换输入会返回 `409`。重复执行已完成操作返回原结果，不会再次导入。遇到网络中断应先查状态，不要直接创建新的导入请求。

没拍选填照片时，可以省略照片列或留空，连接只需「读取 Protocol 结构」和「导入记录」。已有照片时，再授予文件读取权限（`files:read`），在对应列填入本人已上传到同一项目、同一协议的 Airalogy 文件 ID。复用其他参与者的附件时，可从 `list_record_files` 取得 `airalogy_id`，并把来源 Record ID 放入 `preview_import` 的 `source_record_ids`。这还需要读取和导出记录权限（`records:read`、`records:export`），执行时会再次核对来源访问权。设备上的新照片需先上传到平台，CSV 中只填文件 ID。

打开回执里的记录链接，可以逐项核对保存的值、步骤、核对结果和照片。授予「读取记录」后，外部工具也能用 `list_records` 回读实测值、步骤和核对项的状态与备注；附件通过独立文件工具查看。

## 修订记录

`list_records` 仅返回本人有权读取的最新版本。调用 `preview_revision`，提供 `record_id`、`protocol_id`、`expected_version`、待修改变量 `changes`、有意义的修订原因 `reason` 和新 `request_key`。保持现有 Platform 规则：只有原记录者可以修订自己的记录。 若最新版本已删除，列表也会隐藏该 Record 保留的历史版本。

用户在网页核对修改前后值并确认，执行后生成修订版本，保留原版本和原因。如果期间产生了新修订，执行会失败，需读取最新状态重新预览。外部通道没有删除操作。

## 范围与限制

- 项目连接可以授权单个项目、固定名单或同一组织内持续可访问的项目。组织建项使用单独的组织授权。每项操作都需要相应权限，例如修订实验记录同时需要 `records:read` 和 `records:revise`。
- API 同时检查 Lab 字段限制及现有 Protocol/Record 权限。公共可见性不能绕过 Lab 成员资格或外部访问策略。
- Protocol 读取只提供字段 ID、标题、必填状态、基本类型和支持的校验限制。不返回 AIMD、执行代码、环境变量、模型提示、默认值或示例值。CSV 模板仅含表头。
- Record 默认开放基本类型变量及支持的日期时间字符串。明确授权 `records:complex` 后，可读取具有明确结构的数组和对象，最多四层；不支持的引用、资源、文件类型和值仍不返回。附件走独立文件接口，不返回长期下载地址。含文件地址的字符串被省略，并在 `withheld_fields` 标明，不会改写成科学意义上的空值。工具不得推测被省略内容。
- Protocol 含受限或不支持的复杂变量时，必须回到正常网页导入或修订，首期不对这类 Protocol 做部分写入。外部导入不会向校验器注入用户的完整旧 API Key 或 Protocol 环境机密；依赖这些凭据的校验需使用正常网页路径。
- CSV 最大 1 MiB，完整请求体最大 2 MiB，流式上传同样受限。保留现有行数限制。列表每页 50 条，通过 `next_offset` 翻页。每个令牌最多 10 个待确认/已确认请求，每个用户最多 50 个有效授权；已认证工具调用按用户限制为每分钟 120 次已记录活动。
- 外部 API 日志不记录令牌或 CSV/Record 请求正文。审计记录包含用户、授权、操作及结果引用，不包含输入值。校验错误只公开有限的行/字段位置和类别，不透传自定义校验器可能包含机密的文本。
- 执行、拒绝、撤销后清除确认请求正文；过期正文在访问过期请求时延迟清除。修订摘要仍是私有数据，读取需重新鉴权，不属于公开活动流。

## 接口约定

公开反向代理在以下应用路径前加 `/api`：

| 接口 | 认证 | 用途 |
| --- | --- | --- |
| `GET /external-access/dashboard` | 网页 `Auth-Token` | 本人授权、确认状态与审计 |
| `GET/PUT /external-access/labs/{id}/policy` | 网页，Lab Owner/Manager | 读取策略、携带期望版本更新 |
| `POST /external-access/grants` | 网页 | 一次性签发限权令牌 |
| `DELETE /external-access/grants/{id}` | 网页，令牌所属用户 | 撤销及取消待执行写入 |
| `GET /external-access/operations/{id}` | 网页，令牌所属用户 | 查看完整预览 |
| `POST /external-access/operations/{id}/decision` | 网页，令牌所属用户 | 以准确 `digest` 和 `approve` 确认/拒绝 |
| `POST /external-access/tools/{name}` | 限权 Bearer 令牌 | JSON 参数调用确定性工具 |
| `POST /mcp` | 限权 Bearer 令牌 | 无状态 Streamable HTTP MCP |

MCP 工具有 `access_context`、`list_protocols`、`get_protocol`、`list_records`、`preview_import`、`preview_revision`、`operation_status`、`execute_operation`。客户端通过发现接口获取参数结构；额外参数会被拒绝，执行工具只能携带操作 ID。发现工具不等于获得相应权限。

MCP 使用 JSON 响应，客户端需接受 `application/json, text/event-stream`；Origin 必须与 `SITE_URL` 一致，协商支持的协议版本，支持的通知返回 `202`。不创建会话 ID，不提供旧 SSE 通道或主动服务端请求，GET/DELETE 返回 `405`。工具失败以 `isError: true` 返回；直接 HTTP 调用使用 `401`、`403`、`404`、`409`、`413`、`422`、`429` 等状态。执行器的非标准错误提示用户回到正常网页检查，避免透传机密异常文本。

写入、幂等结果和审计在同一事务提交。锁定顺序为用户调用门控 → Lab 策略共享锁 → 令牌 → 操作 → Protocol → Record；普通网页 Record 修订同样锁定稳定的 Protocol，并可传入 `expected_version`。不同 Lab 成员的调用不需竞争整个实验室的独占锁。外部工具不能发送 SQL、指定任意服务端请求地址、修改成员或权限、执行仪器。

## 部署与后续

完整功能上线需执行至 `0097_external_project_coverage` 迁移，并部署匹配的前后端构建，遵循现有发布、备份和验证流程。本文不代表已授权或已完成线上升级。既有 Lab 默认仍关闭外部访问。独立 `mcp` 客户端仅是开发/测试依赖，生产传输使用现有 FastAPI。

集成测试覆盖真实迁移往返、CSV 校验、失败回滚、并发重试、修订历史、权限变化、过期、数据限制及独立 MCP SDK。浏览器测试覆盖中英文、手机/桌面下创建授权、确认和撤销；无需生产或客户数据。

变更通知采用 `snapshot_changes` 主动查询，不自动启动重跑。推送 Webhooks、动态 OAuth 客户端注册、刷新令牌、远程任务执行和自动公开到共享 Knowledge 不在当前范围；它们是独立扩展，不影响下述分析和 Protocol 闭环。

## 外部分析与成果回存

从**项目 → 更多 → 连接外部 AI**进入，也可在账号设置进入。创建凭据前可确认目标项目及操作范围；令牌显示期间可点击测试连接。

| 新增权限 | 能力及实际权限要求 |
| --- | --- |
| `records:export` | 创建数据快照，同时要求 `records:read` 及已有导出权限（Lab Owner 或 Project Owner/Manager）。能读取不代表能导出。 |
| `analysis:write` / `analysis:read` | 提议保存/读取本人的外部成果，仍需数据导出权限及当前来源读取权限。 |
| `protocols:source` | 下载准确版本的源码，与字段结构读取独立。源码本身可能包含保密研究文本。 |
| `protocols:candidate` / `protocols:publish` | 校验候选/确认后发布；须有源码权限及常规创建、修改协议权限。 |
| `protocols:create:direct` | 允许在指定的单个项目中校验后直接发布新协议。连接须具备协议编写权限，授权人在该项目中也须有新建协议的权限。 |
| `records:complex` | 有明确结构和深度上限的数组、对象；不隐含附件内容读取。 |
| `knowledge:read`、`documents:read`、`materials:read` | 当前 Project 的知识、文档或资料。个人、其他项目和 Restricted 内容保持原有权限。 |
| `files:read` | 显式选择并按校验和读取附件，还须有父对象能力与读取权限；Record 附件另需导出权限。 |

1. 检查上下文和字段字典。以新 `request_key` 和 `sources: [{protocol_id, fields, records?}]` 调用 `create_snapshot`。`records` 可明确选择 `{id, version}`；省略时取创建瞬间的可读最新修订。最多 16 个 Protocol，每个选择 100 个字段，共 2,000 条 Record、16 MiB。每页 50 行，始终来自同一快照，带准确 Record/Protocol 版本、字段字典、缺失/不支持/受限状态及摘要。未确认快照 24 小时到期，每人最多 20 个有效快照。
2. 由外部工具实际计算。不同 Protocol 默认分开，合并分析须明确连接键、单位和一对一/一对多关系。`list_context_assets` / `read_context_asset` 读取另行授权的上下文，后续文本页须携带原摘要。`list_record_files` 和 `read_research_file` 先取元数据，再以 `expected_sha256` 分块下载：单文件最多 16 MiB，每块 256 KiB。不提供任意 URL 抓取和带机密的执行环境。
3. 调用 `preview_analysis`，传入快照 ID/摘要、标题、问题、报告、方法、参数、环境、执行工具、限制、`execution: computed | interpretation_only`、新请求键和可选文件 `{filename, kind, content_base64, sha256}`。最多 20 个文件、总计 1 MiB，支持 `.py`、`.json`、`.csv`、`.txt`、`.md`、`.png`、`.jpg/.jpeg`。代码仅保存，不在此接口执行。重跑时用 `rerun_of_id` 关联原成果。
4. 用户在 Platform 阅读完整报告、来源、限制和可下载文件，并确认准确版本。随后 `execute_operation` 在同一事务保存普通私有 `AnalysisRun`、版本化 `AnalysisPipeline` 方法和文件引用。重跑生成新成果，保留旧成果；相同方法复用版本，方法改变生成下一版。网络中断后可安全重试，不重复创建。
5. 通过返回链接查看成果。保留来源摘要、文件校验和、环境和重跑关系。明确标记**外部计算，平台尚未复现验证**；缺少代码或环境时显示复现信息不完整。公共项目中的成果同样默认仅提交者可见；来源权限撤销后，报告和下载都不可继续读取。单独读取的上下文不会自动纳入 Record 快照，应在回存方法/报告中保留相关来源标识与摘要。暂不允许通过现有发布接口自动扩散到共享 Knowledge，待有明确的来源感知发布流程后再扩展。

已确认快照与成果一同保留，到期不会删除正式科研资产。撤销令牌阻止进一步委托调用，不删除用户本人已接受的成果。Lab 策略改变后，继续外部分析需新建快照。`snapshot_changes` 查询后续修订/新增，不改变旧快照、不自动启动工作；已删除或不可访问的来源会拒绝读取。

## 本地编写 Protocol

以 `{protocol_id, version, format: "aira" | "zip"}` 调用 `download_protocol_source`。归档来自不可变的已发布版本，不读取执行器工作目录。源码读取不等于有权发布。

使用官方 Airalogy Python 语法/Assigner 检查及下述本地预览，然后调用 `preview_protocol_candidate`。输入新请求键、`files`（相对路径的 UTF-8 文本）和可选 `binary_files`（base64 图片/PDF），或用 `archive_base64` 提交 `.aira`/ZIP。最多 50 个文件、解压后 1 MB；拒绝隐藏路径、符号链接、重复/危险路径和伪装图片。修改已有 Protocol 必须带 `protocol_id` 和准确 `base_version_id`，新建时两者都省略。

平台执行官方静态检查和隔离执行器校验，不注入委托用户的旧 API Key 或 Protocol 环境机密。网页展示源码差异、二进制附件摘要与下载、保存位置、目标版本和结构兼容报告。确认和执行再次核对来源摘要、权限和基础版本；并发发布产生冲突时须重新预览。发布生成普通 Protocol 新版本，已有 Records 保持原协议版本。更新已有协议时，用户须在平台确认该次变更。

在单个项目的授权页选择「编写协议」和「校验后直接发布新协议」，即可一次授权后连续新增协议。OAuth 客户端须明确申请并获准 `protocols:create:direct`，同时具备 `protocols:read`、`protocols:source`、`protocols:candidate` 和 `protocols:publish`。调用 `publish_new_protocol`，传入完整协议包和稳定的 `request_key`。平台核对当前用户的新建权限并执行源码校验，成功后返回协议 ID、版本和链接。同一请求重试可取回原回执；同键不同文件或项目内已有同名 UID 会返回冲突。

## 本地客户端与预览

Platform 源码中的标准库 Python 客户端既可 `from tools.airalogy_agent import Client` 导入，也可直接运行。要求 Python 3.11+；`check`、`candidate` 另需官方 `airalogy` 包。为保持一致，可使用 API 环境（在 `apps/api` 下用 `uv run`）。本地静态检查不会导入执行用户的 Protocol Python。

```sh
python3 tools/airalogy_agent.py --instance https://your-platform.example context
python3 tools/airalogy_agent.py --instance https://your-platform.example snapshot selection.json snapshot.json
python3 tools/airalogy_agent.py check ./my-protocol
python3 tools/airalogy_agent.py --instance https://your-platform.example candidate ./my-protocol --protocol-id UUID --base-version-id UUID
python3 tools/airalogy_agent.py --instance https://your-platform.example status OPERATION_UUID
# 用户已在网页确认后：
python3 tools/airalogy_agent.py --instance https://your-platform.example execute OPERATION_UUID
pnpm agent:preview:build
pnpm agent:preview
```

具体参数见 `--help`。`call TOOL request.json` 调用与 MCP 相同的类型化 HTTP 工具。凭据来自 `AIRALOGY_PLATFORM_TOKEN` 或私有 `AIRALOGY_PLATFORM_TOKEN_FILE`，不接受命令行明文令牌。除本机回环开发地址外要求 HTTPS，拒绝重定向，下载校验摘要且不覆盖已有文件。

预览地址为 `http://127.0.0.1:3109/agent-preview.html`，复用官方 `AimdEditor`、`AimdRecorder` 和示例数据生成，支持打开、编辑、下载 AIMD 与测试内联字段，不上传、不创建 Record。Python 模型和服务端 Assigner 仍需平台校验。服务器仅监听回环地址，禁用目录浏览和外部连接，不应对公网开放。

在自己的电脑上长期使用 MCP，可以在**账号设置 → 外部 AI 工具**为这台电脑单独创建连接，选择项目、所需权限和最长 90 天的有效期。将凭证保存在客户端的私密凭据存储中，有效期内可重复连接，到期后再更换。可在账号设置单独撤销该连接。会议上传是否逐份确认，由该连接的会议材料保存方式决定。

## 浏览器授权（OAuth + PKCE）

在账号设置注册公共客户端名称和准确回调地址。回调要求 HTTPS 或字面量本机回环 HTTP 地址，不允许用户名密码、查询参数、片段。返回客户端 ID，不生成客户端机密。在受控本地终端执行：

```sh
python3 tools/airalogy_agent.py --instance https://your-platform.example login --client-id CLIENT_UUID --scopes 'protocols:read records:read records:export analysis:read analysis:write' --token-file /private/path/platform-token.json
```

默认 CLI 回调须注册 `http://127.0.0.1:8765/callback`。网页展示客户端、实例、操作范围、Project、1–7 天有效期并要求显式确认。采用 S256 PKCE、state 校验、准确回调/资源绑定、5 分钟单次授权码和资源限定令牌。凭据文件以仅本人可读写权限独占创建；拒绝过期、其他用户拥有或权限过宽的文件。撤销客户端同时撤销其关联令牌和待执行操作。不提供自动刷新或动态注册；不支持预注册的客户端可用限权 Bearer 令牌接入。

发现接口位于 `/.well-known/oauth-authorization-server` 和 `/.well-known/oauth-protected-resource/api/mcp`。除 `/api/*` 外，反向代理还须将这两条路径转发 API；随附 Caddy 配置和开发代理已包含。`SITE_URL` 须与实例公开 origin 一致。为 `/api/mcp` 签发的令牌不能调用 `/api/external-access`，反之亦然。HTTP 与 MCP 共用校验、权限、确认、审计和幂等规则；特定桌面客户端能否直接使用 OAuth，取决于其预注册客户端支持。

## 真实 Codex 验收（手动启用）

`pnpm agent:codex:test` 使用本机已安装并登录的 Codex CLI，通过真实 MCP 连接独立的本地 Platform。这项验收与单元测试分开，不自动加入提交、推送或 CI 检查。模型调用会消耗当前账号用量，账号、网络或模型服务不可用时也可能失败。

前提：安装锁定的工作区依赖、Playwright Chromium 和 `apps/api/.venv` 中的 API Python 环境；Codex CLI 支持 `exec --ignore-user-config --ephemeral`；独立开发实例已准备标准 `dev_owner` / `dev_lab` / `quickstart` 虚构夹具。只在该**测试实验室**启用外部访问，并保持屏蔽字段为空。脚本拒绝非本机回环地址和未启用开发夹具的实例，不自行修改实验室策略；网页地址必须与实例的 `SITE_URL` 一致。Platform 的 AI 可保持关闭，以验证外部工具路径能够独立工作。

```sh
pnpm agent:codex:guards
AIRALOGY_CODEX_LIVE=1 \
E2E_API_URL=http://127.0.0.1:4108 \
E2E_WEB_URL=http://127.0.0.1:3108 \
pnpm agent:codex:test
```

测试新建私有的虚构项目，验证以下流程：

1. 真实 Codex 发现已授权的 Protocol，建立不可变数据快照，并用 Python 对返回值实际计算。
2. 未确认的写入被拒绝；独立浏览器会话代表测试用户查看并确认报告，然后由 Codex 保存、读回报告与代码附件。
3. Codex 下载指定 Protocol 版本，在本地修改并运行官方语法检查，提交候选版本；浏览器确认后通过 MCP 发布。重复执行得到相同回执，原有 Records 仍绑定原版本。
4. 撤销令牌后 MCP 拒绝访问。成功或普通失败结束时，脚本都会撤销本次创建的授权。

只有夹具准备和独立断言使用直接 HTTP，Codex 对 Platform 的访问必须经过 MCP。测试用户的自动点击仅用于这组虚构夹具，不代表允许外部 Agent 替真实用户确认写入。脚本不修改 Codex 全局配置，不把 Platform 令牌放入模型提示或 Shell 子进程；保留虚构资产供检查，并输出私有临时证据目录，含回执、脱敏客户端事件和浏览器截图。不要将该目录提交到仓库。如果进程被强制终止，请先在测试账号设置中撤销残留的 `Synthetic Codex` 授权，再重试。

## 在 Codex 中继续

在电脑上安装 Codex，并在客户端连接当前实例的 MCP。为项目授权后，打开一份已保存的会议纪要、事项或本人提交的外部分析报告，选择 **在 Codex 中继续**。会议和事项需要协作读取权限。外部分析报告需要同一连接具备协议读取、记录读取与导出、分析读取权限。平台内置分析暂不支持这个入口。

点击主按钮即可在本机打开预填好的新对话。在 Codex 里直接说出想做的事，核对工作目录后再发送。不需要预选任务类型。想沿用已有对话，或浏览器未能打开应用时，点击旁边的 **…**，选择 **复制任务**，粘贴到已连接的客户端。

例如，你可以在同一个对话里依次提出这些要求。

1. 「这件事上次讨论到哪里了？还有哪些问题没想清楚？」先看现状，不改事项。
2. 「把我们刚确定的下一步补到事项讨论里，保留负责人和状态。」项目成员可以看到写回的内容，请先核对摘要。
3. 「对照验收标准评审一下，证据够吗？」逐条检查已有成果和缺口。
4. 「我确认完成了，请把这条事项标记为已完成，写明理由。」这是状态变更，正式验收仍需单独办理。

**…** 中可以预览说明。交接链接只包含模板说明、项目和对象编号，以及可选的 Git 远端地址，不含标题、正文或凭据。普通讨论和评审无需填写 **匹配本机代码项目**。

如果你和同事在各自的电脑上开发同一项目，可以各自填写同一个不带凭据的 HTTPS Git 地址。Codex 会用它匹配各自电脑上已有的工作区。打开 Codex 时，当前浏览器按账号和项目记住地址，清空后再打开即可移除。这个设置不会自动下载代码、向 Platform 提供本地文件或授予服务器访问权限。发送前请核对工作目录，尤其是本机有多份代码时。Codex 能访问哪些文件和外部服务取决于客户端权限和已授权的连接。

账号设置的外部工具区域支持优先复制或隐藏入口，偏好仅对当前浏览器和账号生效。入口可见并不表示这台电脑已完成 Codex 配置。

协作连接可用 `list_project_work_activity` 分页读取可见历史。写权限下，`add_project_work_note` 只追加评论或进展，`set_project_work_review_state` 只将事项转为待评审或已完成。请提供当前版本和稳定的请求 ID，改状态还要填写原因。缺少验收条件或前置事项未完成时不能完成。发生冲突时重新核对事项，避免覆盖他人更新。任务说明会提示客户端在讨论和评审时只读，已有的写入权限保持不变。严格只读场景请仅授予读取权限。

## 日常会议与事项

连接用途中的“会议与事项”授予当前项目的 `collaboration:read` 与 `collaboration:write`。这两项独立于 Protocol 权限，不要求先建协议或启用 AI。已有连接不会自动取得新权限，需要另建相应授权。

可用工具包括 `list_projects`（仅返回此连接授权的项目）、`list_project_people`、 `create_project_person`、会议的查询/读取/创建/更新，以及事项的查询/读取/创建/更新。 `create_meeting_with_actions` 原子保存纪要和行动项；`save_meeting_actions` 批量创建或关联已有事项。写入返回实际保存对象、版本和可打开的链接。

调用 `list_project_people` 时先核对 `people` 中的人员及 `members` 中可用的项目账号。已登记的人员复用 `person_id`、`assignee_person_id` 或 `collaborator_person_ids`。成员尚无人员记录时可以传入账号 ID，保存时系统会建立项目人员。只有 `can_assign=true` 的成员可直接分配。可用 `person_id` 筛选会议和事项，或用 `assignee_id` 按账号查事项。不得仅凭姓名合并或关联人员。

### 会议讨论、事项回复和下次会议

- 用 `list_meeting_comments` 和 `meeting_id` 按时间从早到晚读取讨论，每页 50 条。个人笔记不进入列表、计数或回复目标。用 `add_meeting_comment` 提交 `meeting_id`、稳定的评论 `id` 和 `body`。回复时设置 `kind=comment`，将同一场会议的评论或复盘 ID 传给 `reply_to`。仅已召开的会议支持 `kind=review`。评论与复盘对会议读者可见，不改变纪要正文。
- 用 `list_project_work_activity` 查找原评论或进展的事件 ID。调用 `add_project_work_note` 时传入事项 `id`、`expected_revision`、`request_id`、`kind=comment`、`reply_to` 和 `body`。重试返回同一 `event_id`。回复不会改变事项状态。
- 安排下次会议时，在 `create_meeting` 或 `create_meeting_with_actions` 的顶层传入已召开会议的 `previous_id`，并设 `content.status=planned`。需有管理上次会议的权限。核对下次会议的时间、人员和可见范围，勿自动复制私密内容。同一场会议只能有一个未取消的下次会议。批量创建时用 `existing_work_ids` 关联原事项，关联失败会撤销整批创建。用 `get_meeting` 核对 `previous_meeting` 和 `next_meeting`。

- 已有项目预约时，先用 `get_meeting` 核对会议 ID、版本、预约时间和权限。在同一 ID 上用 `upload_meeting_material` 上传逐字稿（需直传授权），或按下文流程预览后保存。上传后重新读取。只有组织者明确确认已召开时，才用 `update_meeting` 传入当前 `expected_revision` 和完整 `content`，填写 `status=held`、实际 `occurred_at`、相应的时间精度和纪要正文。保留预约时间、人员与访问范围，省略 `agenda` 可保留原议程。不得根据预约推断出席情况。若版本已变，重新核对后再提交。

用 `dependency_ids` 指定本项目的已有事项或同一批次中其他待办的 UUID，提交顺序不限。为每行预先分配稳定的 UUID，重试时保留原始顺序、内容和请求 ID。循环依赖或无效的前置事项会使整批保存失败。只在分工已明确时建立依赖。

普通协作写入在明确授权范围内直接保存。先读再改，更新需携带当前版本；创建和批量请求使用稳定 UUID，重试复用原 ID，遇到冲突先重新读取，不生成新 ID 来掩盖失败。账号关联、权限调整和删除仍在平台中单独处理。Protocol、Record 与分析结果的既有预览/确认流程保持不变。

平台页面的授权检查只证明平台和凭据可用。客户端是否已连接，应由客户端成功列出工具并调用 `access_context` 来验证；该结果同时说明实际项目、权限、部署版本及可用协作工具。

## 通过 MCP 上传会议材料

ChatGPT 插件和独立 MCP 客户端都使用同一实例的 `/api/mcp`。已有会议链接时，选择「上传会议材料」。需要查找或新建项目会议时，选择「管理项目会议、事项和会议材料」，一次授权合并 `collaboration:read collaboration:write meetings:upload`。其中协作权限也允许读写项目事项和人员姓名。默认由本人逐份确认上传预览。

客户端可先调用 `access_context`，传入 `{"task":"project_meetings"}`，仅上传已有会议的材料时传 `{"task":"meeting_materials"}`。多项目连接同时传入目标的 `project_id`。缺少授权时，使用 2025-11-25 协议的 OAuth 客户端会收到 HTTP 403 和 `WWW-Authenticate`，工具结果也带有 `mcp/www_authenticate`。可在原客户端一次重新申请所需权限。若插件设置固定申请收支权限，插件维护者须在 OAuth 请求中包含所需权限，更新插件工具列表，并由用户重新确认。

在个人设置的「外部 AI 工具」为连接勾选「上传会议材料」（`meetings:upload`）。项目会议选择其所在项目，组织会议选择其所在组织。未关联项目的组织会议也可以上传。已有连接需明确补授权。仅授予这一项就能完成上传，普通成员也可以为自己创建的组织会议授权。

1. 把目标会议的链接和文件交给外部 AI。让它按链接中的会议 ID 调用 `preview_meeting_upload`，传入 `meeting_id`、`filename`、UTF-8 原文 `content` 和稳定的 `request_key`。多项目连接还需传入授权的 `project_id`。每份文件使用独立的请求标识，重试沿用原标识。
2. 打开返回的确认链接，核对会议、文件、内容与可见范围。逐字稿支持 SRT、WebVTT（.vtt）和 TXT。纪要支持导入 `.md` 和 `.aimd`，保存后生成 AIMD 新版本。`.md` 中的字段示例会显示为代码，`.aimd` 中的字段保留原有含义。每次提交一份文件，最多 1 MiB，纪要最多 20 万字符。
3. 本人在平台确认后，由 AI 调用 `execute_operation` 保存。确认有效期为 15 分钟，重复执行同一请求会返回原回执。若会议版本已经改变，请检查最新内容后重新预览。

平台会在预览和保存时检查逐字稿。SRT 和 WebVTT 需要能完整解析并保留时间轴。损坏的时间码、缺少发言正文等错误会返回 `invalid_transcript`，附校验原因及可定位的行号或段号。普通 UTF-8 TXT 可以保存无时间轴的口语逐字稿。腾讯会议等带时间戳的发言导出，请先转换成 SRT 或 WebVTT。预览列出文件格式、发言段数和时间轴状态。

如果希望在某个项目连续上传，选择单个项目和「上传会议材料」，在「会议材料保存方式」中选择「校验后直接保存」。OAuth 客户端需同时申请 `meetings:upload` 和 `meetings:upload:direct`。客户端可以调用 `upload_meeting_material`，在一次请求中校验文件并保存。替换已有纪要时传入已核对的 `expected_revision`。也可以先调用 `preview_meeting_upload`，再将返回的 `id` 和 `digest` 传给 `save_validated_meeting_upload`（参数名为 `operation_id` 和 `digest`）。保存前会再次核对会议版本和权限。请求重试会返回同一回执。现有连接、组织级连接和多项目连接仍按原确认流程上传。

上传沿用网页上的权限。组织会议由创建者上传。项目会议的纪要允许会议编辑者上传，逐字稿按原始材料的管理权限上传。参会名单、会议可见范围、已单独分享的纪要版本均保持原设置。已存在的逐字稿原件不能被另一份文件覆盖。

### 添加普通附件

为单个项目同时授予协作读写及会议材料直传权限（`collaboration:read`、`collaboration:write`、`meetings:upload`、`meetings:upload:direct`），并确认 `access_context` 返回 `upload_meeting_attachment`。只有能编辑该会议的账号可以添加附件。

1. 用 `get_meeting` 核对项目、可见范围和当前版本。
2. 调用 `upload_meeting_attachment`，传入 `meeting_id`、稳定的 `request_id`、`expected_revision`、不含路径的 `filename`、原件的标准 Base64 编码 `content_base64` 和小写十六进制 `sha256`。单个文件不超过 1 MiB，更大的文件请在网页上传。普通附件保留原格式，包括 .md 文件。写入纪要或逐字稿请用 `upload_meeting_material`。
3. 默认 `audience=invited`，仅受邀或已参会的账号、会议创建者及上传者可见。经用户明确指定，才可用 `meeting` 分享给全体会议读者，或用 `selected` 并传入有权查看会议的账号 ID 列表 `recipients`。附件不授予会议访问权。按原请求重试，核对回执中的 `asset.id`、可见范围和校验值。
