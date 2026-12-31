# 单实验室部署

`single_lab` profile 将 Airalogy Platform 配置为一个实验室内部使用的私有工作空间。它与 Community Edition 共用领域模型和代码库，不另建一套 Lab Edition 分叉。

该 profile 提供唯一 Lab、默认私有 Project、首位 owner 初始化、邀请制成员准入、管理员签发的密码恢复链接和精简导航。生产 stack 包含 Web、API、PostgreSQL、Redis、MinIO、Caddy 反向代理、自动 TLS、配置校验以及完整运维脚本。

正式商业或长期运行的实例应使用 GitHub Release 中的完整发布包，而不是服务器上的 Git 工作区。版本、镜像摘要、数据库 revision、部署 ID 和私有客户台账的边界见 [发布与部署身份](./release-and-deployment-identity.md)。

频繁内部更新可使用独立的[内部应用部署流程](./internal-deployment.md)，无需 GitHub Release；也可明确选择公开预发布包。两条路径均要求产物核验和恢复证据。

## 日常工作入口

登录后的首页显示最近项目、可继续的工作、待处理事项和个人文档，不再跳转到实验室项目列表。顶栏展示 Airalogy 产品标识和本机构的身份信息。组织创建者可以在「组织管理 → 设置」更改机构显示名称和标志，组织 ID 保持不变。公司自用实例沿用 Airalogy 名称时，默认只显示一次品牌字标，上传的机构标志仍会显示。项目和协议页面省去重复的实验室面包屑。原有链接和资产标识保持有效。

- **项目**是日常项目入口。新建项目、选择协议时自动继承当前实验室；有多个项目时再选择项目。
- 首页快捷入口和**更多**可直接进入共享知识（含文献库）、资源/库存/设备和实验室日志。
- Owner/Manager 的**更多 → 实验室管理**集中提供成员、组织、权限和设置。普通成员通过**成员与权限**进入可查看的页面；原有授权管理仅在获授权的范围内生效。所有写入继续由 API 校验权限。
- **文档**默认进入个人文档。个人内容仍为私有，项目、实验室文档分别遵循所属范围的可见权限；单实验室部署不会让全体成员自动看到所有文档。
- 省去实验室选择、创建和公开发现入口，保留共享能力；关闭 AI 后仍可正常使用。

## 适用边界

它适合能够维护一台 Linux 服务器、可以接受短时维护窗口的实验室。运行环境建议从 4 核 CPU 和 8 GB 内存起步；如果在部署主机上从源码构建 Web 镜像，建议主机配置 16 GB 内存，并为 Docker 保留至少 8 GB。SSD 需同时容纳实验记录、文件、镜像、构建缓存和备份；备份应保存到异机或独立存储中。

它不是高可用集群，也不是企业身份系统。SSO/LDAP、多节点故障切换、离线安装包和特定合规控制不属于这个 profile 的范围。

正式发布包从 GitHub Container Registry（GHCR）按摘要拉取 API、Web、Protocol Executor、PostgreSQL、Redis 和对象存储。下载发布包并验证校验和后，在解压目录运行下方的配置与安装命令。客户机需要能匿名访问 GHCR。自行从源码构建还会访问上游镜像仓库。

Intel 64 位 Windows 服务器可用 Hyper-V 运行 Ubuntu Server 24.04 LTS 虚拟机，在虚拟机内按本文安装 Linux AMD64 镜像。起步可给虚拟机分配 4 核、8 GB 内存，并为业务数据及独立备份预留空间。

## 前置条件

配套对象存储由锁定的官方 MinIO/mc 源码构建，并纳入 Platform 不可变发布集。已有 MinIO 实例切换引擎时须单独演练迁移；`platformctl upgrade` 与 `rollback` 会在接触数据前拒绝未验证的变更。参见[构建与恢复边界](https://github.com/airalogy/platform/blob/main/deploy/object-storage/README.md)。新版内嵌控制台不保留全部旧管理页面，管理操作使用 `mc`。

- 安装 Docker Engine、Docker Compose v2、Python 3.11+ 和 iproute2 的 Linux 主机
- 使用自动 HTTPS 时，需有指向该主机的公网域名
- 公网 TCP 80/443；如需 HTTP/3，再开放 UDP 443
- 足够容纳 PostgreSQL、MinIO、镜像、构建缓存和备份的磁盘空间

本地评估不需要域名，默认使用 `http://localhost:8080`。

## 部署前网段检查

生产部署必须在实际 Docker 主机上检查网络；开发机或 CI 的结果不能证明生产路由安全。部署入口在停止服务、创建网络之前检查显式容器网段、云内网、所有 IPv4 路由表、网卡、已有 Docker 网络及配置的外部服务 DNS。冲突、检查失败、同名网络被其他部署占用或现有网段与配置不一致时中止，不自动切换网段、改路由或删除网络/数据卷。

配置以下值后执行 `./platformctl network-check`：

```dotenv
# 仅为候选值，须由目标主机检查确认；已有部署保留实际安全网段。
AIRALOGY_DOCKER_SUBNET=192.168.248.0/24
# ECS 通过 IMDS 安全模式读取 VPC 主网段，失败时阻止部署。
NETWORK_PREFLIGHT_CLOUD=aliyun
# 补充对等 VPC、VPN、办公网等范围，逗号分隔。
NETWORK_PREFLIGHT_PROTECTED_CIDRS=
# 可选：同机其他应用的外部依赖域名或 URL，不要写入公共仓库。
NETWORK_PREFLIGHT_ENDPOINTS=
```

非 ECS 主机设置 `NETWORK_PREFLIGHT_CLOUD=none`，并填写全部受保护网段；管理员确认没有额外网段时才填写字面值 `NETWORK_PREFLIGHT_PROTECTED_CIDRS=none`。空值不代表确认。阿里云读取遵循 [IMDS 安全模式](https://www.alibabacloud.com/help/en/ecs/user-guide/view-instance-metadata/)，不读取 RAM 凭据。其余云平台和额外互联范围需明确配置，不假定主机直连网段就是完整 VPC。

同一部署的已有网络只有所有权和实际网段均相符才能复用，且仍需检查它是否覆盖云内网。旧实例升级前，先填入当前实际安全网段；若当前网络已有冲突，应另行安排网络迁移，不能只修改环境变量后强行升级。受支持的现场检查范围为宿主机上的常规 Linux Docker Engine 和 IPv4 bridge；远程 context、容器内执行、rootless、Docker Desktop 或其他网络驱动会中止并说明边界。

`preflight --config-only` / `network-check --config-only` 只做离线配置检查，明确不包含主机、云元数据或 DNS 验证。正常安装、升级、恢复、回退及内部 `compose up/run/create/start/restart` 仍强制执行现场门槛。直接运行原始 Docker 命令可以绕过入口，因此生产运维应统一使用 `platformctl`。检查不会打印解析后的环境变量、连接密码或完整外部服务 URL。

## 安装

在仓库根目录执行：

```bash
cd deploy/single-lab
./scripts/generate-env.sh \
  --site-url https://lab.example.org \
  --tls-email admin@example.org \
  --network-cloud aliyun \
  --lab-name "示例实验室"
./scripts/start.sh
```

`generate-env.sh` 会以 `600` 权限生成 `.env`，其中应用、数据库、对象存储、AES 加密和初始化口令均为随机值。已有 `.env` 时脚本默认拒绝覆盖，只有显式传入 `--force` 才会替换。

本地 HTTP 评估：

```bash
./scripts/generate-env.sh --site-url http://localhost:8080 --protected-cidrs none
./scripts/start.sh
```

首次构建需要编译 PostgreSQL 扩展和前端，耗时会明显长于后续启动；之后会复用已有镜像。

## 首次初始化

1. 打开 `<SITE_URL>/setup`，可在页面顶部切换中文或英文；切换语言不会清空已填写的内容。
2. 从私密的部署完成说明中获取首次设置码，或执行 `./scripts/show-setup-code.sh` 查看。该码用于验证部署管理员身份，不是登录密码。
3. 为首位所有者设置用户名和密码，邮箱选填。以后可使用用户名或已绑定的邮箱加密码登录。
4. 确认页面中出现配置好的唯一 Lab 和 `lab_protocols` 私有 Project。

后端通过数据库锁串行化初始化请求；只要数据库中已有 User 或 Lab，就拒绝再次初始化。生产环境还必须提交 `.env` 中的部署口令，避免公开服务上线后被首位访客抢占 owner。

## 成员与账号

所有者或管理员在「人员与团队 → 人员名单 → 邀请成员」填写对方的机构内姓名，再把一次性链接私发给对方。对方加入后，成员名册自动使用这个名字。邀请已登记姓名时，新用户只需设置用户名和密码，无须重复填写姓名。旧邀请未登记姓名时，注册页面会要求填写。邮箱选填。邀请限定了邮箱时，注册须使用该地址。已有账号登录后确认加入。普通成员邀请可以限定邮箱，授予组织或默认项目管理员角色时必须指定邮箱。对方没有邮箱时，点「改为无邮箱成员邀请」。对方用用户名加入后，组织所有者可在成员名册核对账号并授予组织管理员权限。默认项目的管理员权限由有权管理该项目的人在项目成员页授予。

如需补充背景，可展开选填的管理员备注。管理员可在「邀请记录」查看受邀人、状态、备注和实际领取账号，也可撤销权限范围内待领取的链接。仅打开链接不会消耗邀请。旧版没有显示名的邀请仍可按原条件领取，原备注继续仅供管理员查看。旧版只记录关闭时间的邀请显示为「已结束（历史记录）」。链接有有效期，数据库只存链接令牌的哈希。

在单机构版，同一套部署内的项目共用登录账号。独立部署分别注册并管理密码。在组织人员名单的「操作」中，组织所有者和管理员可以为本机构管理的外部协作者创建一次性密码重置链接。多组织版由用户本人管理登录密码。

外部协作者入职时，选择「转为组织成员」并确认继续参与的项目，或者明确不保留任何项目。转入后是普通成员，可访问组织内共享资料。勾选项目按原项目角色授予长期成员权限，其他外部协作结束。账号、机构内姓名和历史署名保留，旧会话失效。

owner 或 manager 也可以为符合权限范围的成员创建一次性密码重置链接。manager 只能管理普通 member，不能管理 owner 或其他 manager。用户修改密码或通过重置链接设定新密码后，之前签发的登录 token 会立即失效。

该部署不依赖 SMTP 或短信服务。邀请和恢复链接由实验室复制后，通过自行选择的安全渠道发送。

在**项目 → 团队 → 邀请外部协作者**填写机构内姓名，选择项目权限和可选的访问截止时间。已知对方邮箱时可填写邮箱，将邀请绑定到该账号。平台会沿用已有的机构内姓名。启用邮件服务后会发送邀请邮件。也可留空邮箱，复制一次性链接，通过微信等方式私发给对方。首位接受邀请的合作者获得所选项目权限。已有账号可登录，新用户可用用户名和密码注册。邀请限定邮箱时须填写对应地址。链接最多有效 7 天，项目管理者可以在领取前撤销。

点击「创建邀请」后，在弹窗内选择「复制邀请链接」，私发给受邀人。如果已经关窗或遗失链接，在项目「团队」找到对方的「待接受」邀请，选择「重新生成链接」并确认，再复制新链接。原链接立即失效，受邀人、权限和到期时间保持不变。

在项目团队中，通过协作者行末的「操作 → 调整项目权限」可修改角色和到期时间。协议编辑者可以提交记录，并将共享协议的正文修订发布为新版本。原字段定义、可执行逻辑和历史版本保留。组织管理员可从任一人员的「项目与权限」进入对应团队，直接定位到该人。

在**组织管理 → 人员与团队 → 人员名单**默认查看全部人员，或筛选「组织成员」「外部协作者」。管理员可以修改协作者在本组织的显示名，查看其当前参与的项目。员工转换时沿用原有机构内姓名。要把员工转为外部协作者，打开该成员行末的「操作」菜单，选择「转为外部协作者」，勾选保留阅读权限的项目，也可以明确移除全部项目访问。组织或项目所有者须先交接。转换后旧登录失效，原账号和历史署名保留。项目团队可以撤回待接受的邀请，也可以撤销已接受的项目访问。

如果 owner 和 manager 都无法登录，Docker 主机管理员可在不对外暴露恢复接口的情况下签发重置链接：

```bash
./scripts/operator-reset-link.sh owner_username
```

该命令只允许为当前唯一 Lab 的成员生成链接，且要求本地访问正在运行的 API 容器和部署 `.env`。新链接会使该账号之前未使用的重置链接失效。

### 所有者交接与离职恢复

每个单机构实例有一名组织所有者，可以有多名管理员。在「组织管理 → 设置 → 危险区域 → 组织所有权交接」选择一名已有管理员，以自己的密码发起交接。接任者登录自己的账号，在成员页底部「危险区域」输入本人的密码确认。交接请求有效期为 48 小时。确认之前，原所有者仍然在任，可撤回请求，接任者也可以拒绝。

确认后，接任者成为唯一所有者，原所有者转为普通成员，双方重新登录。所有者在设置页的危险区域查看近期交接记录。项目所有权、独立授权和历史署名各自保留。办理离职时应一并核对其项目和其他授权。

原所有者无法登录时，机构应先通过可信渠道核实接任者身份及授权。主机运维人员在部署目录运行以下命令，指定接任者已有的内部成员用户名及核验单号。请勿将证件、密码或其他敏感资料写入单号。接任者仍须亲自在成员页确认。

```bash
./scripts/recover-organization-owner.sh successor_username --reference CASE-123
```

## 组织与权限

单机构版默认启用 `LAB_STRUCTURE_MODE=structured`。机构下默认最多可设 10 级单位，可通过 `ORGANIZATION_MAX_UNIT_DEPTH` 调整为 3 至 32 级。机构本身不计入层级。单位可以叫学院、系、实验室或小组，也可自定义名称。成员可以加入多个单位，上级单位管理员可维护下级单位。项目和子项目独立分层，含顶层共支持三级。指定负责单位不会自动授予项目权限。

权限工作台提供固定角色、Lab / Project / Protocol 三种作用域、向下继承、资源继承断点、授权到期时间、撤销和有效权限解释。用户的最终能力是所有直接授权、所属组织单元及其上级单元授权、资源上级授权和兼容旧角色的并集。系统不提供任意策略表达式或显式拒绝规则，避免出现难以解释的冲突策略。

授权人只能下放自己在目标作用域内已经拥有的能力。Lab owner 和 administrator 是成员身份，只能在成员管理中设置，不能当作普通作用域授权发放。Project manager 可在自己管理的 Project 范围内下放较低角色；组织单元管理员只能维护本单元及下级单元成员，不能因此获得研究资源权限。所有授权创建、修改、撤销以及成员移出 Lab 导致的撤销都会写入追加式审计日志。

从简单成员表升级时无需一次性迁移：原有 `ProjectUser`、Lab Group、`ProtocolUser` 和 Project Group 角色仍会进入同一个有效权限解释器。升级前已有的 Group 会作为 `other` 类型的组织单元保留；新部署应优先使用“组织单元 + 作用域授权”。

完整的角色能力矩阵、继承规则、管理操作、API 和排错说明见 [Lab 权限管理](./access-control.md)。

## 网络与 TLS

Caddy 是唯一对外服务，同时提供 Vue 页面和同源代理：

- `/api/*` 转发到 FastAPI，转发前移除 `/api`
- `/minio/*` 转发到 MinIO，并保留签名 URL 所需的 upstream `Host`

PostgreSQL、Redis 和 MinIO API 不映射到公网；MinIO console 只绑定 `127.0.0.1`。使用公网域名时，Caddy 自动申请和续期 TLS 证书，主机的 80/443 端口必须可达。

## 配置

部署配置位于 `deploy/single-lab/.env`。只影响后端的配置重启相关容器即可；`VITE_` 开头的值会编译进 Web 镜像，修改后必须重新构建 Web。

启动前，`preflight.sh` 和后端会分别执行配置校验。生产环境会拒绝占位密钥、无效 AES key、弱 MinIO 凭据、远程 HTTP 地址、请求正文日志、错误 API prefix 和非单实验室 profile。即使绕过脚本直接启动，错误配置也不会静默进入运行状态。

组织所有者和管理员可以在组织设置的 **组织 AI** 中选择文本模型、测试连接并保存组织自己的 API Key。测试读取服务商的模型目录，实际调用费用计入 Key 对应的服务商账户。组织设置立即对新的调用生效。沿用实例设置时，继续使用下方部署配置。希望组织自行启用时，请将 `AI_ENABLED` 留空。部署端显式设置为 `false` 会同时禁止组织启用和测试连接。密钥加密保存在数据库中，恢复时需要保留原部署的 `AES_KEY`。

AI 功能是可选项。实例会根据可用的模型供应商配置自动判断 AI 能力；设置 `AI_ENABLED=false` 可明确隐藏全部 AI 入口并拒绝 AI 请求。关闭 AI 不影响 Protocol / Record 基础流程；设置 `AI_ENABLED=true` 时仍须配置至少一个可用供应商。GPT 默认关闭，不会出现在模型选择器中，后端也会拒绝 GPT 请求。启用时需同时设置 `OPENAI_API_KEY` 和 `ENABLE_GPT_MODEL=true`；使用旧的外部 Aira 服务时，可改为配置 `AIRA_CALL_MODE=external` 与 `CHAT_API_ENDPOINT`。修改后只需重启 API 容器，无需重新构建 Web 镜像。

Research 工作与审批请求始终进入产品内的私有待处理通知。邮件提醒默认关闭；如需启用，应配置 `SMTP_HOST`、`SMTP_PORT`、`SMTP_FROM_ADDRESS`、可选但必须成对设置的 `SMTP_USERNAME`/`SMTP_PASSWORD`，以及 `SMTP_SECURITY=starttls` 或 `ssl`，再设置 `RESEARCH_EMAIL_NOTIFICATIONS_ENABLED=true` 并重启 API。远程生产部署拒绝无加密 SMTP。邮件由持久化工作器最多尝试五次；失败会在站内显示，但绝不阻塞原 Research Task。邮件中的同源任务链接来自 `SITE_URL`。

Single-Lab 默认设置 `SMS_LOGIN_ENABLED=false` 和 `SMS_SIGNUP_REQUIRED=false`，因此短信登录与注册时强制验证手机号都关闭，不依赖短信服务。若需启用任一能力，应配置阿里云 access key 和非空的 `SMS_COUNTRY_CODE_ALLOWLIST`；allowlist 包含中国区 `86` 时，还须配置 `ALIBABA_CLOUD_SMS_SIGN_NAME` 与 `ALIBABA_CLOUD_SMS_VERIFY_CODE_TEMPLATE_CODE`，包含其他国家或地区代码时还须配置 `ALIBABA_CLOUD_SMS_SENDER_ID`。配置完整后启用相应开关并重启 API 容器。登录页和注册页都从 `/api/instance` 读取最终能力，因此本功能首次部署时需因页面代码变化重新构建 Web；之后只切换配置值无需重建 Web。两个开关相互独立，也不会禁用短信重置密码或修改手机号。

`LAB_STRUCTURE_MODE=structured` 是 single-Lab 生产部署的必需配置。Community profile 默认保持 `flat`，也可显式启用 `structured`，两种 profile 共用同一权限引擎和数据库模型。

`COMPONENT_BUILD_MEMORY_MB` 和 `WEB_BUILD_MEMORY_MB` 只用于控制 Web 镜像构建时的 Node.js heap 上限。除非主机的 Docker 内存配额有明确差异，应保留生成配置中的默认值。

### 历史研究活动的时区

迁移 `0090_activity_instants` 为 Record 和 Protocol 版本增加可为空的时间字段。API 在新提交或修订时记录准确时刻，供日志排序和日历使用。升级保留历史时间原值，旧行的新字段留空。

默认沿用 PostgreSQL 会话此前对旧时间的解释。如果能核实历史 API 写入进程使用的时区，可以在 API 环境中把 `LEGACY_ACTIVITY_TIME_ZONE` 设为其 IANA 名称（例如 `Asia/Shanghai`），然后重启 API。先在恢复副本中选择午夜前后的已知事件，与独立依据核对。调整设置会改变旧记录的显示时间。查看者仍按自己的时区选择日期。

若历史写入进程使用过不同时区，或夏令时回拨使同一时间出现两次，应先保留默认设置，按时段查明依据。需要回退应用时可继续使用兼容的新表结构。写入准确时刻后，数据库会阻止删除这些字段的降级操作。

## 日常运维

查看状态和日志：

```bash
./platformctl status
./platformctl logs

# 仍可直接使用 Docker Compose 查看底层状态
docker compose --env-file .env -f compose.yml ps
docker compose --env-file .env -f compose.yml logs -f api-server web
```

停止服务但保留数据：

```bash
./scripts/stop.sh
```

除非明确准备销毁 PostgreSQL、MinIO、Caddy 和应用持久卷，否则不要附加 `--volumes`。

### 备份

[配置数据盘、定时备份、保留策略和换机恢复](./single-instance-backups.md)。

```bash
backup_path="$(./scripts/backup.sh)"
echo "$backup_path"
```

脚本会短暂停止 API 写入，生成 PostgreSQL custom-format dump，镜像并归档 MinIO bucket，复制部署密钥，写入 manifest 和 SHA-256 校验值，随后恢复 API。备份包含明文凭据和加密 key，必须加密保存、限制访问并同步到异机。

### 恢复

```bash
./scripts/restore.sh ./backups/20260711T120000Z-manual
```

恢复前会校验 checksum 和 AES key，停止应用写入，替换数据库与 bucket，并等待 API/Web 恢复健康。在新服务器做灾难恢复时，先把备份中的 `secrets.env` 用作 `deploy/single-lab/.env`，再执行 restore；否则历史 Protocol secret 可能无法解密。

### 升级

**已有实例的 Aira 配置**。使用新版 `platformctl upgrade` 时，请保留原始 `.env`。计划和预取只检查配置。正式升级先备份旧配置，再用临时文件启动新版本，健康检查通过后一次写入版本信息和新键名。若新旧键的值冲突或存在重复键，升级会停止，请核对实际配置后再继续。回退时从已校验的升级前备份识别旧版本需要的键名，保留其他配置变更。

迁移范围是 `MASTERBRAIN_` 前缀下的 `CALL_MODE`、`OPENCODE_BIN`、`OPENCODE_DIR`、`OPENCODE_STARTUP_TIMEOUT_SECONDS`、`CODE_EDIT_IDLE_TIMEOUT_SECONDS`、`CODE_EDIT_MAX_MANAGED_RUNTIMES` 和 `CODE_EDIT_MAX_MANAGED_RUNTIMES_PER_NAMESPACE`。新前缀为 `AIRA_`。模型、密钥和 `CHAT_API_ENDPOINT` 保持不变。外部服务需[同步更新接口](aira-development.md)。

自管升级可用 `./platformctl migrate-aira` 只读检查。绕过标准升级流程时，在维护窗口内执行 `./platformctl migrate-aira --apply /安全目录/迁移前.env`，备份路径必须尚不存在，备份含密钥，请妥善保管。手动回退时配合旧版程序恢复该备份。标准升级请直接执行下述流程，以便升级前备份保留旧键名。

先阅读目标版本的发布说明，确认升级路径、数据库迁移和恢复方案。使用带镜像分层清单的正式部署包时，校验下载包后，在原安装目录更新部署文件。保留原来的 `.env`、状态目录、数据和备份，保留升级前的部署包。进入新版 `deploy/single-lab` 目录，按以下顺序操作。前三步可以在服务运行时完成，第四步再进入维护窗口。

```bash
./platformctl upgrade --plan
./platformctl upgrade --prefetch
./platformctl upgrade --plan --json
./platformctl upgrade --no-pull
./platformctl status
```

- `--plan` 只读取发布清单、当前部署快照和本机 Docker 镜像。它显示当前版本、目标版本、数据库迁移版本和按组件估算的下载量。未记录旧数据库版本时会显示未知。版本号不同只表示需要核对迁移，不能证明可以安全跨版升级。
- `--prefetch` 提前拉取并核验本机架构对应的镜像，不改配置、不暂停服务。网络中断后可重复执行，已完整下载的镜像会跳过。Docker 负责复用已缓存的文件层。
- 以 `--plan --json` 的 `ready` 判断目标镜像是否到齐。即使估算为 0 MB，仍可能缺少镜像元数据。估算按压缩层摘要去重，不含清单、网络开销或重试。跨过多个版本、清理过缓存或本机还有其他镜像时，实际下载量可能不同。
- `--no-pull` 再次核验本地镜像。缺少镜像时会在备份和停服前退出。切换时禁止拉取和构建镜像，仍需通过主机网络检查。不要在预下载后清理 Docker 缓存。若迁移到另一个部署目录，确保 `AIRALOGY_ENV_FILE`、`AIRALOGY_STATE_DIR`、数据和备份仍指向同一实例，尤其要核对相对路径。

也可直接运行 `./platformctl upgrade`。正式包会在维护前下载缺失的镜像。脚本执行预检、创建一致性备份、保留回滚镜像，启动 API 时运行 Alembic 迁移，并等待健康检查。确认新版本后才更新原配置中的发布信息。启动或健康检查失败时会尝试恢复原镜像和备份。恢复会替换切换后的新写入。

源码部署沿用 `./platformctl upgrade` 的构建流程，PostgreSQL 扩展镜像变更时加上 `--build-db`。预览和提前下载仅用于正式包。

### 回滚

```bash
./scripts/rollback.sh
```

回滚会使用上一个 API/Web/PostgreSQL 镜像和 Protocol Executor 配置，恢复升级前的数据库与对象存储备份，并持久恢复上一版的发布清单与镜像身份。由于升级后产生的新写入会被替换，脚本要求人工输入确认。

## 验收

在一次性、全新且尚未初始化的部署上执行：

```bash
./scripts/acceptance-test.sh
```

该脚本会创建 owner、校验默认 Project、邀请 member、检查成员权限、修改并重置 member 密码、验证旧 JWT 失效和一次性 token 不可重放。它会写入测试账号，因此检测到实例已初始化时会拒绝运行。

健康检查接口：

- `/api/health/live`：进程存活
- `/api/health/ready`：PostgreSQL、Redis 和对象存储可用
- `/api/system/version`：产品、源码、发布清单、数据库 revision 和不透明部署身份

需要向授权服务方提供诊断资料时，执行 `./platformctl support-bundle`。支持包不包含密钥、日志、科研数据、用户或客户名称。

## 安全检查表

- `.env` 和备份只能由部署管理员读取。
- 使用独立主机，及时安装操作系统安全更新并配置主机防火墙。
- 只暴露 Caddy 端口，不要向公网映射 PostgreSQL、Redis 或 MinIO API。
- 保持 `LOG_REQUEST_BODIES=false`；请求中可能包含账号凭据和尚未公开的实验数据。
- 保持 `LOG_MAX_BYTES` 和 `LOG_BACKUP_COUNT` 配置的文件日志轮转。
- 定期实际执行恢复演练。未经恢复验证的备份还不能视为可用。
- 对模型供应商 key 和部署密钥建立明确的维护窗口与轮换流程。

## 故障排查

先运行 `./scripts/preflight.sh`。启动失败时查看 `docker compose --env-file .env -f compose.yml logs api-server`。migration 或生产配置校验失败会有意阻止 API 进入 healthy。

如果签名对象 URL 失效，检查 `MINIO_PROXY_PATH=/minio`，并确认外层代理没有再次改写路径或 upstream `Host`。自动 TLS 失败时，检查 DNS 以及公网 80/443 是否确实到达该主机。
