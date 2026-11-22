# 多肽独立站矩阵广告数据大脑（Peptides Ad Brain）产品需求与技术规格书（V3.0 全动态解耦冻结终版）

* **工程目录约定**：默认建议 `D:\peptides-ad-brain`（所有路径、监听端口与外部库连接串均由 `.env` 环境变量注入，零路径硬编码；与容灾网关 `peptides-capi-suite` V3.2、资产总控库 `roxy-asset-vault` V2.3 同级协同）
* **文档版本**：V3.0 Final（四轮审计全解耦终版：完成“站点×投手 `M:N` 时效解耦 + 分国家运费与动态实单保本 CPA 表 + 合规词库与高毛利爆品动态注入 + 静态图/轮播/视频兼容 Schema + 测试号/分辨率/通道挽回话术/全局超参数全配置化 + 独立站探针 API 双向闭环”）
* **编制基准日期**：2026-11-20

## 1. 项目定位、核心诉求与“四死全活”架构总纲

### 1.1 系统定位与四大核心业务诉求

**Peptides Ad Brain V3.0** 是一套面向多站点跨境矩阵的 **“全配置化投流量化决策 + 多模态 AI 审图裂变 + 独立站探针生链协同 + 投手千人千面带教”** 中枢系统。系统采用 **“投资总监（超管 + Gemini API）+ 一线交易员（`1..M` 名动态编制投手）”** 的自营交易室（Prop-Trading Desk）运作架构，管理 `1..N` 个动态伸缩的独立站点与多国市场，一切功能死守四大实战诉求：

1. **压低全盘综合获客成本（CPA / CPS），跑通“一转保本放量、二转复购吃利”飞轮**：独立站前端承接首次转化流量，底线是首单账面保本即可持续放量；核心净利润来源于后期 WhatsApp 私域聊单二转复购，推动包含封禁/未导表死户在内的**全盘真实总消耗口径 ROI 从初始 `1:2` 稳步拉升至 `1:4` 以上**（行业成熟像素标杆为 `1:8`）。
2. **精准锁定赢家广告组、系列与“主图 + 外围文案 + 原生链接卡片”黄金组合**：剥离支付通道拒付噪音与低价市场混投干扰，在最小试错成本下筛选出全队共享的 **`Top K`（默认 `K=10`，后台可调）核心主力素材股票池**。
3. **以最快速度喂熟各站独立像素，跨越冷启动进入稳定出单期**：紧扣 [Meta 机器学习阶段（Learning Phase）官方规则](https://www.facebook.com/business/help/112167992830700?id=561906377587030)（单个广告组在最后一次重大编辑后的 **7 天内累积约 50 次优化事件**），通过集中主力 CBO 预算与 CAPI 热备槽位联动加速脱敏像素养成。
4. **系统化驯化投手商业盘感，杜绝人为低级损耗**：自动拦截“默认系列名盲狙复制”、“未绑定探针的野链接”、“跨投手重复烧已实锤废图”、“触碰平台封户红线”与“高点击率低转化标题党死扛”五大损耗源。

### 1.2 “四死全活”工程设计总纲（明确区分底层铁律与业务活参数）

为确保未来 **扩充至 15+ 站点、人员流动换岗、一人管多店、开拓加拿大/澳洲/欧洲/中东新市场、更换品牌名、切换收银通道、二期引入视频素材** 时无需修改一行底层代码，系统严格执行 **“仅焊死 4 条物理安全底线，其余全部表驱动动态配置”** 原则：

| 架构层级 | 包含的具体内容 | 控制方式 |
| :--- | :--- | :--- |
| **永久焊死层（仅 4 条物理安全铁律）** | ① **100% 严禁调用 Meta Marketing API**（防跨绿盾 BM 开发者 App 连坐，仅走 CSV 导入）；② **发号权 100% 归属独立站后台 + 全局复合主键 `{site_id}_{store_cr_code}`**（防探针脱钩与跨店重号）；③ **5.2 盘中快照与 5.1 审图权重物理隔离**（防日内短期噪音污染模型）；④ **预算硬上限强校验 `SUM(推荐预算) <= 站点当日上限`** + **历史订单入库即冻结当时汇率/货本/运费静态快照**（防改汇率篡改历史利润账） | 代码级硬约束，不可绕过 |
| **全动态业务配置层（零硬编码，网页端热更新）** | 站点与投手 `M:N` 排班关系、各国家运费与测图定额、动态实单保本 CPA、收款通道费率/压款与专属挽回话术、实时汇率与百盒货本、合规敏感词与废弃品牌词库、高毛利主推 SKU 池、版位策略开关（仅移动端 vs 允许桌面端）、素材类型（单图/轮播/视频预留）、内部测试账号名单、手机屏幕分辨率字典、以及全部统计与状态机超参数（本文档出现的所有具体数字均为 **Day 1 出厂初始种子值**，超管可在后台随时修改） | 全部落入数据库配置表与字典管理页 |

### 1.3 算法研究边界与官方机制权重锚定（2026年10月底最新版）

系统内所有诊断逻辑严格区分 **“优化整套投放系统端到端的素材商业产出（可验证业务目标）”** 与 **“证明优化发生在检索召回阶段内部（外部不可观测，严禁在归因报告中强行宣称）”**，并完全对齐 2026 年 10 月底最新发布的 Meta 核心推荐架构：

| 权重分级 | 核心平台机制与官方来源（含发布/更新日期） | 对 Ad Brain V3.0 的产品设计约束 |
| :--- | :--- | :--- |
| **P0 生死级** | [Meta Andromeda 下一代检索级混合专家（Retrieval MoE）与单 GPU 融合管线（2026-10-28）](https://engineering.fb.com/2026/10/28/ml-applications/meta-andromeda-next-gen-ads-retrieval-gpu-co-design/) | 新版 Andromeda 将单一用户塔升级为多组异构用户专家子网（融合 LLM 语义特征与跨端互动序列），并在单张 GH200 芯片上将定向索引匹配（超 1000 亿次/秒）、MoE 门控打分（超 100 亿次/秒）与 Top-K 截断完全融合，在检索第一毫秒即实现接近精排级的分流；宽泛受众冷启动期，**图片文字与外围文案是决定激活“高净值现货直购专家池”还是“B端询盘/泛减肥小白池”的唯一方向盘** |
| **P0 生死级** | [Meta GenRecs 多模态语义词元化框架（2026-10-19）](https://engineering.fb.com/2026/10/19/ml-applications/genrecs-tokenization-transforming-ads-recommendation-at-meta-with-stable-model-vocabulary/) 与 [Meta GEM 中心生成式广告大模型（2026-10-13）](https://engineering.fb.com/2026/10/13/ml-applications/generative-ads-model-gem-scaling-frontier-ads-ai/) | 多模态编码器将广告画面、外围文案、网站链接卡片（域名/标题/描述）、落地页与像素编码为离散语义词元（Semantic Tokens），同时服务于检索与排序；**单纯裁剪 3% 改文件 MD5 仍会映射到完全相同的语义词元簇**，跨站 `1 变 N` 克隆与测新图必须实现构图母题与文案槽位的实质差异化 |
| **P0 生死级** | [Meta Conversions API 最佳实践（v25.0, 2026）](https://developers.facebook.com/documentation/ads-commerce/conversions-api/best-practices.md)、[Server Event 参数规范](https://developers.facebook.com/documentation/ads-commerce/conversions-api/parameters/server-event.md) 与 [fbp/fbc 点击标识规范](https://developers.facebook.com/documentation/ads-commerce/conversions-api/parameters/fbp-and-fbc.md) | 仅成功匹配（Matched）的事件可用于归因与模型优化；`event_time` 必须为 7 天内的 GMT Unix 秒级时间戳（批次内混入任一超 7 天历史单会导致整批失败）；须实时监控独立站真实成单与 Meta 面板回传单量的断层差值 |
| **P1 架构级** | [Meta 版位定向规范（Placement Targeting v25.0, 2026-10-05）](https://developers.facebook.com/documentation/ads-commerce/marketing-api/audiences/reference/placement-targeting.md)、[Advantage+ 系列预算（CBO）机制](https://www.facebook.com/business/help/153514848493595?id=629338044106215) 与 [重大编辑重置规则](https://www.facebook.com/business/help/316478108955072?id=561906377587030) | 对启用斗篷且高拒付依赖 iPhone Apple Pay 的站点，站点策略默认锁死仅移动端（`device_platforms: ["mobile"]`）并关闭排除版位 5% 软分配（`placement_soft_opt_out`），同时在站点表保留桌面端开放开关供未来纯白规站启用；主力 CBO 单次调幅上限由超参数 `cbo_max_scale_step_pct` 控制（初始默认 `25%`） |
| **P2 实验级** | [Meta Split Testing 与素材测试规范（2026-08-14）](https://developers.facebook.com/documentation/ads-commerce/marketing-api/guides/split-testing.md)、[Total Value 竞价公式](https://developers.facebook.com/documentation/ads-commerce/marketing-api/bidding/overview/bid-strategy) 与 [Adaptive Ranking 模型（2026-03-31）](https://engineering.fb.com/2026/03/31/ml-applications/meta-adaptive-ranking-model-bending-the-inference-scaling-curve-to-serve-llm-scale-models-for-ads/) | 同广告组塞多张图仅代表系统择优分配而非公平对比；日常采用 **“同账户同日同受众独立 ABO 单组单图赛马”**（单组定额由分国家配置表读取）收集实战效率证据，在历史样本不足时严守“相关性先验参考”与“因果定论”边界 |
| **P3 对账级** | [Meta Ads Insights API 时区与归因回溯规范](https://developers.facebook.com/docs/marketing-api/insights/best-practices/v2.8?locale=pt_BR) 与 [Insights Breakdowns 细分规则](https://developers.facebook.com/docs/marketing-api/insights/breakdowns/v2.4/) | 导出的 CSV 按 **广告账户所在时区** 聚合且在 `7d_click / 1d_view` 窗口内存在延迟归因回填；对账时自动将独立站 GMT 订单时间转换至对应广告账户时区，并执行可配置的 **`T+N` 小时（初始默认 `72h`）归因落定后再触发特征权重更新** |

### 1.4 本地三大系统协同拓扑契约

1. **协同系统 1（独立站多站点客户总后台：数据同步 + 探针注册生链双向内部 API）**：
   * **只读拉取流**：动态拉取所有已激活站点（初始种子含 `s0001, s0006, s0007, s0008, s0009, s0010`，支持后台随时增删新站点与换绑新干净域名）的全状态订单、商品 SKU 明细、14 维访客探针日志、主像素状态及“未登记广告归位映射表”。
   * **受控生链写入流**：Ad Brain 绝不在本地私造 `cr` 编号，而是生成《预选链接创建包》经投手调整或确认后，调用独立站后台生链 API，由独立站数据库创建素材绑定记录、挂载画像探针并回传唯一 `Cxxxx` 及完整追踪 URL。
2. **协同系统 2（`peptides-capi-suite` V3.2 容灾网关只读接口/视图）**：动态读取各站点下挂的 `1..K` 个 BM 像素槽位（不写死槽位数）的 7 大标准事件计数、冷置解锁状态、熔断告警灯与 `capi_customer_origin_map` 客户首单来源映射。
3. **协同系统 3（`roxy-asset-vault` V2.3 资产台账只读挂载）**：同步在投广告户的 `号商代号`、`企业母主体名称`、`代充点位费率` 及死户待退余额，自动汇算全盘真实总广告消耗。

## 2. 动态多租户组织模型、分国度仓位结构与独立站生链闭环

### 2.1 站点与投手 `M:N` 时效解耦模型（支持换人接店与一人多店）

为解决“站点与投手 1:1 绑死导致无法一人管多店、投手离职换人接老店时历史盈亏张冠李戴”的问题，权限与排班完全解耦为三层：

1. **角色与视野隔离**：
   * **超管（`ADMIN`）**：掌控全局账本、分国家市场规则、收款通道与汇率配置、`Top K` 股票池审批、周度权重校准审批、`1 变 N` 跨站裂变派单及全员能力雷达。
   * **一线投手（`BUYER`）**：登录后仅加载 `site_buyer_assignments` 表中当前本人有效在任（`effective_to_gmt IS NULL`）的 **1 个或多个站点切换器**，彻底屏蔽未授权站点域名、热备 BM 与全网客户名单。
   * **专职私域客服/BD（`CS_BD`）**：仅访问授权站点的 60 秒大单拒付抢救台与 WhatsApp 二转聊单录入台，不接触广告账户与投流秘钥。
2. **换岗历史不断账机制**：当站点 `s0009` 从投手 A 交接给投手 B 时，系统仅将 A 的绑定记录填上 `effective_to_gmt` 并新增 B 的绑定记录；交接点之前的广告花费与订单盈亏永久归属投手 A 的历史病历档案，投手 B 从接手时刻起独立核算战绩。
3. **可配置作业时钟（`shift_schedule_json`）**：出厂默认匹配团队当前北京时间作息（`15:00` 超管整备、`16:10` 站会、`17:00` 过审生链上刊、`03:30` 导表收尾、周日 `14:30` 权重校准），所有定时任务触发钟点均支持在后台设置页按夏令时或团队排班调整热修改。

### 2.2 分国家隔离仓位结构（由 `country_market_rules` 表驱动，彻底告别混投内耗）

废弃“把高 CPM 市场（如美国）与低 CPM 市场（如波多黎各）混在同一系列或同户复制十几个碎预算组”的老手法，系统按目标市场的客单梯队与 CPM 层级自动生成分仓预算建议（以下数字为出厂默认初值，后台按站点与国家随时可调）：

| 仓位类型 | 预算机制与配额来源 | 目标国家与版位策略（从配置表读取） | 运作与扩量纪律 |
| :--- | :--- | :--- | :--- |
| **1. Tier-1 主力持仓池（吃肉仓）** | **100% CBO** · 配额 = `站点日上限 - 测图仓总额 - 副仓总额` | 初始为 **纯美国（US）**（未来新增 **CA / AU / 西欧** 等高客单国可各自建立独立 Tier-1 主力仓）；版位读取站点策略（挂斗篷站默认 `仅移动端 + FB/IG + 关5%软分配`） | 仅放入晋级 **`Top K`（默认 10）冠军池** 的本国胜出图文；盈利期单次调预算幅度不超过 `cbo_max_scale_step_pct`（默认 `25%`）防重置学习期 |
| **2. 新图赛马测试池（选股仓）** | **100% ABO** · 单组日预算读取该国 `single_test_abo_budget_usd`（US 初始默认 `$25/组 × 2组 = $50/天`） | 与对应 Tier-1 市场严格同国同版位（严禁混入低 CPM 地区稀释曝光） | **1 广告组只放 1 套全新概念异构素材**（严禁同图裁边改 MD5 冒充新图），跑满该国设定的 Stage 1 / Stage 2 消耗阈值后执行刚性止损或晋级 |
| **3. 低 CPM 引流副仓（苗子仓）** | **100% ABO** · 读取站点级副仓限额（初始 PR 默认 `$30-$50/天`） | 初始为 **纯波多黎各（PR）**（未来可扩展其他低 CPM 高复购潜力地区） | 复用已在主力市场验证跑通的冠军图文，物理锁死日限额收割一转保本单并沉淀高粘性 WhatsApp 复购老客 |

### 2.3 跨店复合主键命名与“Ad Brain 预选包 → 独立站 API 签发探针链接”闭环契约

#### 2.3.1 跨店铺防撞复合主键与动态命名模板

1. **解决多站点 `C0002` 重号冲突**：各独立站后台均各自从 `C0001、C0002...` 独立递增发号，Ad Brain 统一使用 **`global_cr_id = "{site_id}_{store_cr_code}"`（如 `s0010_C0002`）** 作为全局唯一主键，同时保存 `store_cr_code = "C0002"` 对齐单店探针。
2. **可配置三级命名模板**：独立站 API 回传真实 `store_cr_code` 后，按可配置模板（默认 `{buyer_code}_{country}_{bucket}_{cr_code}_{post_format}_{mmdd}`，如 `MG_US_ABO_C0003_LinkCard_1120`）自动生成标准名一键复制；CSV 入库时利用正则自动提取 `C\d{4,}` 编号或查归位表关联素材，遇到无编号野计划立即标红阻断并提示归位补绑。

#### 2.3.2 预选链接创建包生成、投手确认与独立站后台 API 交互全流程（严禁本地私造 `cr` 号）

1. **Step 1：动态同步独立站合法选项字典（`GET /api/v1/ad-brain/sites/{site_id}/link-options`）**
   * 实时拉取该站点【广告设置】当前配置的合法钩子枚举、形式枚举（`单图 / 轮播图 / 视频`）、卖点枚举、语言枚举，以及当前在售专辑页与商品页路由列表（绝不在 Ad Brain 写死固定枚举或固定 `'bestselling'` 字符串）。
2. **Step 2：AI 审图同时输出《投放建议策略 + 预选链接创建包》**
   * 投手上传素材与文案草稿后，系统在完成双轨安检的同时，从该站实时选项字典中智能匹配预填 `media_kind`、`hook_tag`、`format_tag`、`selling_point_tag`、`lang_tag`（按目标投放国语言自动适配英/西/法/德/阿语）、`landing_type`、`landing_value` 与 `remark`，展示在界面供投手下拉微调。
3. **Step 3：投手确认后幂等调用独立站注册生链 API（`POST /api/v1/ad-brain/sites/{site_id}/creatives/register-link`）**
   * 投手点击 **【确认策略并生成探针链接】**，Ad Brain 携带 `X-AdBrain-Signature`（HMAC-SHA256）与防连点幂等键 `idempotency_key` 请求独立站后台接口（支持单图、多图轮播数组或未来视频封面+文件标识）：
     ```json
     {
       "idempotency_key": "s0010_9f86d081884c7d659a2feaa0c55ad015_bestselling",
       "site_id": "s0010",
       "buyer_code": "MG",
       "media_kind": "IMAGE",
       "assets": [
         { "filename": "us_supply_kit_03.jpg", "content_base64": "<BASE64_CLEAN_IMAGE>" }
       ],
       "hook_tag": "发货速度",
       "format_tag": "单图",
       "selling_point_tag": "纯度",
       "lang_tag": "英文",
       "landing_type": "CATEGORY",
       "landing_value": "bestselling",
       "remark": "10支吸塑盒_LinkCard"
     }
     ```
   * 独立站后台落库并绑定 14 维画像探针后，同步回传正式签发的 `cr_code`（如 `"C0003"`）与完整带宏 `tracking_url`；Ad Brain 持久化 `s0010_C0003` 并弹出 **【一键复制探针追踪链接】+【一键复制标准广告名】**。
4. **Step 4：两级钥匙防混淆、换落地页同步与未登记归位兜底**
   * **两级钥匙防混淆**：`?cr=C0003` 锁死**素材母本层**，紧随其后的 Meta 动态宏 `utm_campaign={{campaign.id}}&utm_term={{adset.id}}&utm_content={{ad.id}}&placement={{placement}}&ad_name={{ad.name}}` 锁死**具体广告实例层**；独立站探针与订单表须将全套参数写入服务端 Session 与一方 Cookie（有效期可配，默认 30 天），并在点击站内 WhatsApp 按钮时自动拼入 `[Ref: {site_id}-{cr_code}]`。
   * **换落地页联动（`PATCH .../landing`）** 与 **未登记归位追认（`GET .../reclaimed-ads`）**：换落地页后强制标红提醒投手去 Meta 替换旧链接；严禁使用底部“通用链接”，并定时拉取独立站手动归位的 `ad_id -> cr_code` 映射自动修复历史漏绑数据。

## 3. 全动态财务精算引擎、分国家保本标尺与赛马状态机

### 3.1 动态汇率、百盒货盘、分国家运费与历史订单快照锁

1. **成本与汇率解耦 + 历史快照防篡改**：
   * 全局当前结汇汇率存放于 `system_hyperparams_and_dicts`（初始出厂值 `fx_usd_cny = 6.67`，后台随时可改）；后端货盘表 `sku_catalog_margins` 以工厂报价单 **`单品100盒单价(元/盒)`** 为主核算列（支持一键重新导入新版工厂 Excel 更新）。
   * **关键账务铁律**：每当一笔新订单进入 `unified_orders` 表时，系统立即将成单时刻的 **实时汇率 `snapshot_fx_rate`、单品百盒折算美元总货本 `cogs_100box_usd`、以及该订单收货国在 `country_market_rules` 中对应的实际专线运费 `shipping_cost_usd`（US/PR 初始默认 `$55.0`，CA/AU/EU/中东各自读取本国配置）** 作为静态数值冻结写入订单行——后续无论修改汇率、工厂调价或调整某国运费，永远不会篡改历史已发生订单的利润账本。
2. **多收款通道动态费率与压款公式（`payment_channels` 表驱动）**：
   * 独立站与 WhatsApp 聊单共享统一的通道配置表（初始预置 `repay.global` 下的 Credit Card / Apple Pay / Afterpay / Klarna / Cash App，以及费率待定的 **Zelle** 与恢复中的 **PayPal**；未来接入任何新收银台只需后台新增一行配置）：
     ```text
     订单账面毛利 (Acct_Profit) = 客户实付总额 × (1 - 通道手续费率 fee_rate) - 冻结百盒货本 cogs_100box_usd - 冻结本国实际运费 shipping_cost_usd
     订单当期现金毛利 (Cash_Profit) = Acct_Profit - 客户实付总额 × 通道滚动压款率 reserve_rate
     单笔对应面板保本 CPA = Acct_Profit ÷ (1 + 该广告户绑定的号商代充点位费率 topup_fee_rate)
     ```
   * **分国家动态实单保本 CPA 标尺（`Dynamic_Breakeven_CPA(country)`）**：
     * 彻底废除在公式中写死美区 `$117` 常数！系统每日按国家滚动统计该国近 30 天真实已付首单（剔除测试单）：若样本数 `>= 10 单`，直接取该国实单算出的平均面板保本 CPA 作为当前标尺；若新开国家样本不足 `10 单`，平滑回退使用 `country_market_rules.fallback_breakeven_cpa_usd`（初始出厂种子值：美国 `$117.05`、波多黎各 `$56.87`）。
3. **全盘总消耗双口径 ROI 强锁死与 SKU 定价巡检仪**：
   * 首页并列展示 **“活跃导表户局部 ROI”** 与 **“全盘真实总消耗 ROI =（独立站实收 + WhatsApp 聊单实收）÷ 同期全部广告户含死户未导表消耗及号商点位总支出”**。
   * SKU 巡检仪按可配置净毛利率警戒线（初始默认 `32%`）自动标黄低毛利款、同系列高规格低加价异常及规格价格倒挂。

### 3.2 防支付通道误杀的“有效真实提交单（VSO）”分国家自适应赛马引擎

1. **可配置内部测试单清洗器**：入库时读取 `system_hyperparams_and_dicts` 中的 `test_account_patterns` 列表（初始预置已发现的 9 组内部测试邮箱/手机与 `test` 规则，支持后台随时增删并一键重刷历史标记），命中者标记 `is_internal_test = 1` 全局剔除。
2. **有效真实提交单（VSO）去重定义**：同一真实客户（邮箱 / 10位电话 / 14维指纹去重）在 24h 内多次刷卡失败重试仅记 **`1 笔 VSO`**；付款成功或经 WhatsApp 挽回成单则升级记为 **`已兑现成交单（VPO = 1）`**。
3. **去常数化的分国家复合赛马评分公式（`Creative_Alpha_Score`，权重系数均可后台调参）**：
   ```text
   设 B_cpa = Dynamic_Breakeven_CPA(country)  [该国当前动态实单保本CPA]
   设 T_vso = B_cpa × vso_target_ratio        [该国目标单次VSO成本，默认系数 0.65]

   Creative_Alpha_Score(country) =
     w_paid(0.45) × clamp(100 × B_cpa ÷ 实测已付CPA, 0, 100) [若0已付单但有VSO拒付大单则按该国近30天实测挽回率折算]
   + w_vso(0.30)  × clamp(100 × T_vso ÷ 单次VSO真实提交成本, 0, 100)
   + w_wa(0.15)   × 私域高潜询盘效率分
   + w_lpv(0.10)  × 进站承接健康分 [对照该国基准 CTR 与 LPV 到达率区间]
   ```
4. **参数全表驱动的四阶段赛马状态机**（所有触发金额、CTR/CPC 阈值与拉黑次数均从 `country_market_rules` 与 `system_hyperparams_and_dicts` 读取，不再写死单一美区数字）：
   * **Stage 1 早盘止损**：消耗达该国 `stage1_spend_usd`（US 初值 `$22`）时，若 `CTR < stage1_min_ctr`（初值 `1.5%`）或 `CPC > stage1_max_cpc`（US 初值 `$4.50`）且 `0 加购 / 0 询盘`，或落地页到达率低于 `stage1_min_lpv_rate`（初值 `55%`）则止损（**严禁因高 CPM 关组**）。
   * **Stage 2 终审退役与双测拉黑保护**：消耗达 `stage2_spend_usd`（US 初值 `$45`）仍 `0 VSO + 0 询盘` 先归入 `RETIRED`；仅当累计独立测试次数 `>= blacklist_min_runs`（初值 `2 次`）或累计消耗 `>= blacklist_min_spend_usd`（初值 `$85`）仍全零时，才打入全局 `BLACKLISTED` 硬拦截库。
   * **Stage 3 拒付观察抢救**：`0 VPO` 但有 `>= 1 笔 VSO`（尤其金额高于该国 `whale_cart_threshold_usd`），保留观察并催办私域抢救。
   * **Stage 4 晋升 `Top K` 核心股票池**：已付 CPA `<= B_cpa` 或累计 `>= 2 笔 VSO` 且单次成本 `<= T_vso`，正式晋升该国 `Top K`（默认 `10`）主力池，触发跨活跃站点的 **`1 变 N` 脱敏克隆工单** 并联动 CAPI 热备槽位喂养。

### 3.3 通道模板驱动的拒付“黄金抢救哨兵”

轮询间隔与 Pending 超时阈值由配置项控制（默认 `Pending > 5 分钟`、`60 秒` 推送告警）。**抢救话术彻底与特定收银台解耦**：每家支付通道在 `payment_channels.rescue_templates_json` 中独立维护本通道的多语种引导话术与账单显示说明（例如当前 `repay.global` 通道模板自动带出 `Apple Pay / Afterpay / Klarna 分4期` 指引及 *“软件或数字内容授权属隐私保护”* 说明；未来切换新通道或引导 `Zelle` 时自动渲染对应通道模板，无需改代码）。

## 4. 字典驱动的 14 维一方访客画像榨取引擎

1. **动态可扩展的设备分辨率档次字典（`DEVICE_SCREEN_TIERS`）**：将 iOS/Android 屏幕逻辑宽高与系统版本映射表存入 `system_hyperparams_and_dicts`（预置现有旗舰/主流/低端分辨率规则，每年秋季新机型发布只需在管理页新增一行分辨率即可识别 `TIER_1_FLAGSHIP`）。
2. **超参数控制的三大画像策略**（最小样本保护门槛读取 `min_visitor_sample_n`，初值 `30`）：
   * **异常机房流量与误跑地区告警**：机房 IP 占比超 `datacenter_ip_alert_pct`（初值 `25%`）或出现非当前广告组目标国家的消耗/访客时自动告警。
   * **早盘人群含金量保组透视**：尚未出单但 `TIER_1_FLAGSHIP` 占比与深浏览率超设定分位时阻止误砍。
   * **跨会话断链归因缝合**：在可配置窗口（初值 `7 天`）内用 `城市 + ISP + 系统版本 + 屏幕尺寸 + 语言` 指纹将无 UTM 孤儿单缝合回原始 `global_cr_id`。

## 5. AI 核心介入架构：动态词库审图、多模态兼容与 T+3 自进化闭环

### 5.1 投前介入：动态词库驱动的第一轨硬红线 + 动态权重表驱动的第二轨软评分

#### 第一轨：保命与防呆死红线（Hard Gate —— 规则逻辑固定，但拦截词条与品牌黑名单 100% 从 `compliance_and_brand_lexicon` 表实时加载）

1. **动态合规红线词与高危视觉禁令库**：实时查询 `compliance_and_brand_lexicon` 表中激活的 `BANNED_MEDICAL_TERM`（初始预置减肥/增肌/胰岛素药理词与受控处方药名）、`BANNED_VISUAL_RULE`（初始预置软尺量腰、胖瘦剪影、赤裸肌肉蜕变、针头注射器）及 **`DEPRECATED_BRAND_WORD`（废弃旧品牌词库——未来更换品牌名时，只需在后台将旧品牌名如 `VialCove` 加入此表，全系统审图与裂变立即自动拦截旧品牌残留！）**。
2. **跨站同图哈希防关联锁 & 双测实锤废图锁**：相似度阈值读取超参数 `phash_cross_site_max_sim`（初值 `0.80`）与 `phash_blacklist_min_sim`（初值 `0.85`）；若未来上传视频素材则自动切换比对 `video_keyframe_phashes_json` 关键帧指纹。
3. **动态促销活动防穿帮与 SKU 规格防错锁**：实时比对目标站点当前生效的营销活动最高折算力度（拦截虚假折扣与不存在的赠品），并实时比对 `sku_catalog_margins` 校验画面 SKU 拼写与毫克规格是否一致，同时校验发帖公共主页名是否命中乱码/外文人名正则黑名单。

#### 第二轨：动态软评分（`scoring_rubric_weights` 表驱动）与三阶段渐进收权 + 免死探索配额

* 初始四大维度先验分值存入 `scoring_rubric_weights` 表；演进阶段门槛全部读取超参数表（`phase_b_min_settled` 初值 `50 套`、`phase_c_min_settled` 初值 `120 套`、`min_backtest_spearman` 初值 `0.40`、`weekly_explore_ratio` 初值 `20%`）：
  * **Phase A（结案图少于 `phase_b_min_settled`）**：纯黄牌建议模式，通过第一轨即可生成预选包调独立站 API 拿链接实测。
  * **Phase B（结案图介于两门槛之间）**：单特征满 `feature_min_n_calibrate`（初值 `20 套`）即由实测胜率接管权重，常规低分图需优化，同时每位投手每周享有 `weekly_explore_ratio`（默认 `20%`）的免死探索签直接生链测新脑洞。
  * **Phase C（结案图达标且回测 Spearman 与 CPA 增益验证有效）**：启用动态历史分位数及格门槛，永久保留免死探索签通道（若回测失效则自动降级回 Phase B）。

### 5.2 盘中急诊隔离 & 5.3 盘后 `T+N` 周度校准 & 5.4 动态 `1 变 N` 裂变

* **5.2 盘中急诊**：多时点 CSV 差值仅用于单计划止损与 CAPI 掉线告警，物理禁止写 `scoring_rubric_weights`。
* **5.3 盘后校准**：静置满 `t3_settle_hours`（初值 `72 小时`）后锁定终局分，每周定时任务按平滑收缩公式重算各特征与独立站 `hook_tag / selling_point_tag` 的真实胜率 Lift，推送超管一键确认生效。
* **5.4 动态 `1 变 N` 脱敏克隆器**：不再固定为 `1 变 5`——自动查询 `sites` 表中当前同市场所有 `is_active = 1` 的其余 `N` 个活跃站点，结合各站实时高毛利动销 Top SKU 池与各站独立品牌名，一次性生成 `N` 套互不撞衫的改图脚本与各站专属《预选链接创建包》。

## 6. 核心数据库物理表结构设计（SQL Schema V3.0 · 全解耦 15 张表）

```sql
-- 1. 独立站点资产、API密钥与站点级版位策略表 (支持 1..N 弹性扩站与动态换域名/换品牌)
CREATE TABLE sites (
    site_id                  TEXT PRIMARY KEY,          -- 如 s0001, s0008, s0010, s0015...
    site_display_name        TEXT NOT NULL,
    current_brand_name       TEXT NOT NULL,             -- 当前启用品牌名(换品牌时直接更新)
    active_clean_domain      TEXT NOT NULL,             -- 当前绑定的干净投流域名
    has_cloak_enabled        INTEGER NOT NULL DEFAULT 1,-- 1=挂斗篷站, 0=纯白规站
    allowed_devices_json     TEXT NOT NULL DEFAULT '["mobile"]', -- 站点版位设备锁，白规站可配 ["mobile","desktop"]
    allowed_publishers_json  TEXT NOT NULL DEFAULT '["facebook","instagram"]',
    default_age_range        TEXT NOT NULL DEFAULT '30-65+',
    store_api_base_url       TEXT NOT NULL,
    store_api_hmac_secret    TEXT NOT NULL,
    capi_primary_slot        TEXT,
    daily_budget_cap_usd     REAL NOT NULL DEFAULT 250.0,
    secondary_geo_cap_usd    REAL NOT NULL DEFAULT 40.0,-- 低CPM副仓(如PR)日限额
    active_promos_json       TEXT,                      -- 同步自独立站的当前真实满减/折扣码规则
    is_active                INTEGER NOT NULL DEFAULT 1,
    updated_at               TEXT NOT NULL
);

-- 2. 系统账号与投手档案表 (与站点解耦，支持 1..M 人员编制变动)
CREATE TABLE users_and_buyers (
    user_id                  TEXT PRIMARY KEY,          -- 如 u_gh, u_lm, u_mg
    buyer_code               TEXT NOT NULL UNIQUE,      -- 命名短码 如 GH, LM, MG
    display_name             TEXT NOT NULL,
    role                     TEXT NOT NULL DEFAULT 'BUYER', -- ADMIN / BUYER / CS_BD
    password_hash            TEXT NOT NULL,
    weekly_explore_quota     INTEGER NOT NULL DEFAULT 2,-- 按 weekly_explore_ratio 动态核定
    weekly_explore_used      INTEGER NOT NULL DEFAULT 0,
    shift_schedule_json      TEXT,                      -- 个体排班与提醒钟点配置
    persona_tags_json        TEXT,                      -- AI动态诊断行为标签
    is_active                INTEGER NOT NULL DEFAULT 1,
    created_at               TEXT NOT NULL
);

-- 3. 站点 <-> 投手 多对多时效排班绑定表 (支持1人管多站、离职交接不断历史账)
CREATE TABLE site_buyer_assignments (
    assignment_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id                  TEXT NOT NULL REFERENCES sites(site_id),
    user_id                  TEXT NOT NULL REFERENCES users_and_buyers(user_id),
    roxy_folder_code         TEXT,                      -- 对应 Roxy 在投文件夹标识
    effective_from_gmt       TEXT NOT NULL,             -- 接管生效时间
    effective_to_gmt         TEXT,                      -- NULL=当前在任; 非空=历史交接归档点
    assigned_by              TEXT
);

-- 4. 分国家市场财务运费、测图配额与止损阈值配置表 (支持一键扩展 CA/AU/EU/中东)
CREATE TABLE country_market_rules (
    country_code             TEXT PRIMARY KEY,          -- US, PR, CA, AU, GB, DE, AE...
    country_name_cn          TEXT NOT NULL,
    market_tier              TEXT NOT NULL DEFAULT 'TIER_1_PRIMARY', -- TIER_1_PRIMARY / LOW_CPM_FEEDER
    default_lang_tag         TEXT NOT NULL DEFAULT '英文',
    shipping_cost_usd        REAL NOT NULL,             -- 该国实际国际专线运费(US/PR初值55.0，各国独立)
    fallback_breakeven_cpa   REAL NOT NULL,             -- 实单<10笔时的冷启动兜底保本CPA(US 117.05 / PR 56.87)
    vso_target_ratio         REAL NOT NULL DEFAULT 0.65,-- 目标VSO成本占动态保本CPA比例
    single_test_abo_usd      REAL NOT NULL DEFAULT 25.0,-- 单张新图ABO测试日预算
    daily_new_creatives_cnt  INTEGER NOT NULL DEFAULT 2,-- 每站每日建议测图张数
    stage1_spend_usd         REAL NOT NULL DEFAULT 22.0,-- 早盘止损触发花费
    stage1_min_ctr_pct       REAL NOT NULL DEFAULT 1.5, -- 早盘最低链接点击率%
    stage1_max_cpc_usd       REAL NOT NULL DEFAULT 4.5, -- 早盘最高容忍CPC
    stage1_min_lpv_rate_pct  REAL NOT NULL DEFAULT 55.0,-- 最低落地页到达率%
    stage2_spend_usd         REAL NOT NULL DEFAULT 45.0,-- 终审裁决触发花费
    whale_cart_threshold_usd REAL NOT NULL DEFAULT 250.0,-- 大单高优抢救金额线
    is_active                INTEGER NOT NULL DEFAULT 1,
    updated_at               TEXT NOT NULL
);

-- 5. 前后端货盘售价与百盒人民币成本字典表 (支持随时导入新批发价表刷新)
CREATE TABLE sku_catalog_margins (
    sku_code                 TEXT PRIMARY KEY,          -- 如 RT40, TR30, BB10
    product_name_en          TEXT NOT NULL,
    product_name_cn          TEXT,
    spec_label               TEXT NOT NULL,             -- 精确规格如 40mg*10vials
    retail_price_usd         REAL NOT NULL,
    cost_1box_cny            REAL,
    cost_50box_cny           REAL,
    cost_100box_cny          REAL NOT NULL,             -- 主核算列：单品100盒单价(元/盒)
    pricing_warning_tag      TEXT,
    is_promoted_focus        INTEGER NOT NULL DEFAULT 1,-- 1=允许进入AI裂变推荐池
    updated_at               TEXT NOT NULL
);

-- 6. 多收款通道动态费率、滚动压款与通道专属挽回话术模板表
CREATE TABLE payment_channels (
    channel_code             TEXT PRIMARY KEY,          -- REPAY_CARD, REPAY_APPLEPAY, REPAY_AFTERPAY, ZELLE, PAYPAL...
    display_name             TEXT NOT NULL,
    fee_rate                 REAL NOT NULL,             -- 扣点率(Zelle等未敲定通道可填暂估值并随时改)
    reserve_rate             REAL NOT NULL DEFAULT 0.0, -- 滚动压款比例
    reserve_days             INTEGER NOT NULL DEFAULT 0,
    is_rate_provisional      INTEGER NOT NULL DEFAULT 0,
    rescue_templates_json    TEXT,                      -- 通道专属英/西/多语种挽回话术与账单说明模板(零硬编码)
    is_active                INTEGER NOT NULL DEFAULT 1,
    effective_from           TEXT NOT NULL
);

-- 7. 广告户、母主体防撞衫、号商点位与全盘真实总消耗账本
CREATE TABLE ad_accounts_ledger (
    ad_account_id            TEXT PRIMARY KEY,
    site_id                  TEXT NOT NULL REFERENCES sites(site_id),
    vendor_code              TEXT NOT NULL,
    owner_entity_name        TEXT NOT NULL,
    topup_fee_rate           REAL NOT NULL DEFAULT 0.05,
    account_timezone         TEXT NOT NULL DEFAULT 'America/Los_Angeles',
    account_status           TEXT NOT NULL DEFAULT 'ACTIVE',
    total_topup_usd          REAL NOT NULL DEFAULT 0.0,
    unexported_burn_usd      REAL NOT NULL DEFAULT 0.0,
    refundable_bal_usd       REAL NOT NULL DEFAULT 0.0,
    updated_at               TEXT NOT NULL
);

-- 8. 动态合规红线词、高危视觉禁令与废弃品牌词库表 (换品牌或新增风控词网页端5秒生效)
CREATE TABLE compliance_and_brand_lexicon (
    lexicon_id               INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_type               TEXT NOT NULL,             -- BANNED_MEDICAL_TERM / BANNED_VISUAL_RULE / BANNED_INQUIRY_PHRASE / DEPRECATED_BRAND_WORD / BAD_PAGE_REGEX
    scope_site_id            TEXT,                      -- NULL=全局生效; 指定site_id=仅对该站禁用(如防跨站串品牌名)
    pattern_text             TEXT NOT NULL,
    severity                 TEXT NOT NULL DEFAULT 'HARD_BLOCK', -- HARD_BLOCK / SOFT_PENALTY
    reason_note              TEXT,
    is_active                INTEGER NOT NULL DEFAULT 1,
    updated_at               TEXT NOT NULL
);

-- 9. 全局统计超参数、内部测试号名单与设备屏幕分辨率字典表 (网页端滑块/JSON热配置)
CREATE TABLE system_hyperparams_and_dicts (
    config_key               TEXT PRIMARY KEY,
    -- 预置键示例:
    -- 'fx_usd_cny' -> '6.67'
    -- 'top_k_stock_pool_size' -> '10'
    -- 'cbo_max_scale_step_pct' -> '0.25'
    -- 'min_visitor_sample_n' -> '30'
    -- 't3_settle_hours' -> '72'
    -- 'phase_b_min_settled' -> '50'
    -- 'phase_c_min_settled' -> '120'
    -- 'feature_min_n_calibrate' -> '20'
    -- 'weekly_explore_ratio' -> '0.20'
    -- 'blacklist_min_runs' -> '2'
    -- 'blacklist_min_spend_usd' -> '85.0'
    -- 'phash_cross_site_max_sim' -> '0.80'
    -- 'phash_blacklist_min_sim' -> '0.85'
    -- 'test_account_patterns_json' -> '[...9组初始测试邮箱手机及test规则...]'
    -- 'device_screen_tiers_json' -> '{...iPhone/Android分辨率档次映射字典...}'
    config_value_json        TEXT NOT NULL,
    description_cn           TEXT NOT NULL,
    updated_at               TEXT NOT NULL
);

-- 10. 多模态兼容素材资产、独立站预选生链包与生命周期主表
CREATE TABLE creatives_vault (
    global_cr_id             TEXT PRIMARY KEY,          -- 跨店防撞复合主键 如 s0010_C0002
    site_id                  TEXT NOT NULL REFERENCES sites(site_id),
    created_by_user_id       TEXT REFERENCES users_and_buyers(user_id), -- 绑定创作当时的投手，换人不串账
    store_cr_code            TEXT,                      -- 独立站API签发短码 如 C0002
    parent_seed_cr_id        TEXT,                      -- 1变N克隆源母本 global_cr_id
    media_type               TEXT NOT NULL DEFAULT 'STATIC_IMAGE', -- STATIC_IMAGE / CAROUSEL / VIDEO(预留兼容)
    post_format              TEXT NOT NULL DEFAULT 'LINK_CARD',
    file_path                TEXT NOT NULL,
    file_md5                 TEXT NOT NULL,
    image_phash              TEXT,                      -- 允许NULL(单图填64位pHash，纯视频留空)
    carousel_or_video_json   TEXT,                      -- 轮播多图列表或二期视频关键帧pHash数组
    primary_text             TEXT NOT NULL,
    headline_text            TEXT,
    description_text         TEXT,
    page_name_used           TEXT,
    hook_tag                 TEXT NOT NULL,             -- 从独立站 link-options 动态拉取预填
    format_tag               TEXT NOT NULL,
    selling_point_tag        TEXT NOT NULL,
    lang_tag                 TEXT NOT NULL,
    landing_type             TEXT NOT NULL,
    landing_value            TEXT NOT NULL,
    store_remark             TEXT,
    tracking_url             TEXT,                      -- 独立站API回传的探针绑定URL
    url_needs_meta_sync      INTEGER NOT NULL DEFAULT 0,
    visual_motif             TEXT,
    featured_skus_json       TEXT,
    trust_badges_json        TEXT,
    rubric_version_used      INTEGER DEFAULT 1,
    ai_pre_score             REAL,
    is_exploration_bypass    INTEGER NOT NULL DEFAULT 0,
    ai_audit_json            TEXT,
    independent_runs_cnt     INTEGER NOT NULL DEFAULT 0,
    alpha_score              REAL DEFAULT 0.0,
    t3_settled_at            TEXT,
    lifecycle_state          TEXT NOT NULL DEFAULT 'DRAFT',
    created_at               TEXT NOT NULL,
    UNIQUE(site_id, store_cr_code),
    UNIQUE(site_id, file_md5)
);

-- 11. 独立站“未登记广告手动归位”同步映射表
CREATE TABLE store_reclaimed_ads_map (
    site_id                  TEXT NOT NULL REFERENCES sites(site_id),
    meta_ad_id               TEXT NOT NULL,
    meta_ad_name             TEXT,
    reclaimed_cr_code        TEXT NOT NULL,
    global_cr_id             TEXT NOT NULL REFERENCES creatives_vault(global_cr_id),
    synced_at_gmt            TEXT NOT NULL,
    PRIMARY KEY (site_id, meta_ad_id)
);

-- 12. 第二轨软评分动态特征权重与周度自进化表
CREATE TABLE scoring_rubric_weights (
    feature_key              TEXT PRIMARY KEY,
    feature_category         TEXT NOT NULL,
    rule_tier                TEXT NOT NULL DEFAULT 'SOFT_DYNAMIC',
    description_cn           TEXT NOT NULL,
    initial_weight           REAL NOT NULL,
    active_weight            REAL NOT NULL,
    proposed_weight          REAL,
    empirical_n              INTEGER NOT NULL DEFAULT 0,
    empirical_win_rate       REAL,
    lift_vs_baseline         REAL,
    rubric_version           INTEGER NOT NULL DEFAULT 1,
    last_calibrated_at       TEXT
);

-- 13. Meta CSV 分国家多时点导入快照表
CREATE TABLE ad_insights_snapshots (
    snapshot_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ad_account_id            TEXT NOT NULL REFERENCES ad_accounts_ledger(ad_account_id),
    site_id                  TEXT NOT NULL,
    user_id_at_time          TEXT REFERENCES users_and_buyers(user_id), -- 快照发生时的当值投手
    global_cr_id             TEXT REFERENCES creatives_vault(global_cr_id),
    imported_at              TEXT NOT NULL,
    report_start_date        TEXT NOT NULL,
    report_end_date          TEXT NOT NULL,
    campaign_name_raw        TEXT NOT NULL,
    base_series_name         TEXT NOT NULL,
    country_code             TEXT NOT NULL,
    delivery_status          TEXT,
    daily_budget_usd         REAL,
    budget_type              TEXT,
    spend_usd                REAL NOT NULL DEFAULT 0.0,
    impressions              INTEGER NOT NULL DEFAULT 0,
    cpm_usd                  REAL,
    link_clicks              INTEGER NOT NULL DEFAULT 0,
    cpc_link_usd             REAL,
    ctr_link_pct             REAL,
    landing_page_views       INTEGER NOT NULL DEFAULT 0,
    fb_purchases             INTEGER NOT NULL DEFAULT 0
);

-- 14. 独立站 14 维一方访客画像与会话行为表
CREATE TABLE visitor_profiles_14d (
    visit_id                 TEXT PRIMARY KEY,
    site_id                  TEXT NOT NULL,
    store_cr_code            TEXT,
    global_cr_id             TEXT,
    utm_campaign             TEXT,
    utm_term                 TEXT,
    utm_content              TEXT,                      -- ad.id 精确隔离同素材不同广告实例
    placement                TEXT,
    visited_at_gmt           TEXT NOT NULL,
    os_name                  TEXT,
    device_model_raw         TEXT,
    browser_name             TEXT,
    region_state             TEXT,
    city_name                TEXT,
    timezone_str             TEXT,
    device_tier_inferred     TEXT,                      -- 由 device_screen_tiers_json 动态字典补全
    os_version               TEXT,
    device_type              TEXT,
    screen_resolution        TEXT,
    country_code             TEXT,
    isp_name                 TEXT,
    ip_type                  TEXT,
    browser_lang             TEXT,
    funnel_stage             TEXT,
    page_views_count         INTEGER DEFAULT 1,
    prob_fingerprint         TEXT
);

-- 15. 独立站订单与 WhatsApp 聊单统一营收主表 (入库即冻结当时汇率、百盒货本与本国运费快照)
CREATE TABLE unified_orders (
    order_id                 TEXT PRIMARY KEY,
    order_source             TEXT NOT NULL,             -- STORE_1ST / STORE_REPEAT / WHATSAPP_RESCUE / WHATSAPP_REPEAT
    site_id                  TEXT NOT NULL,
    user_id_at_time          TEXT REFERENCES users_and_buyers(user_id), -- 成单时刻负责该站的投手快照
    attributed_cr_id         TEXT,
    attributed_ad_id         TEXT,
    attribution_method       TEXT,
    customer_hash            TEXT NOT NULL,
    customer_name            TEXT,
    customer_email           TEXT,
    customer_phone           TEXT,
    country_code             TEXT NOT NULL,
    state_code               TEXT,
    is_internal_test         INTEGER NOT NULL DEFAULT 0,-- 由 test_account_patterns_json 动态判定
    payment_status           TEXT NOT NULL,
    payment_channel          TEXT REFERENCES payment_channels(channel_code),
    items_json               TEXT NOT NULL,
    subtotal_usd             REAL NOT NULL,
    discount_usd             REAL NOT NULL DEFAULT 0.0,
    shipping_paid_usd        REAL NOT NULL,
    gross_paid_usd           REAL NOT NULL,
    snapshot_fx_rate         REAL NOT NULL,             -- 下单时刻冻结汇率(防日后改汇率污染历史账)
    cogs_100box_usd          REAL NOT NULL,             -- 下单时刻冻结百盒总货本
    shipping_cost_usd        REAL NOT NULL,             -- 下单时刻从 country_market_rules 冻结该国实际运费
    acct_net_profit_usd      REAL,
    cash_net_profit_usd      REAL,
    rescue_status            TEXT DEFAULT 'NONE',
    created_at_gmt           TEXT NOT NULL
);

-- 16. 本地 RAG 预测误差复盘知识库表
CREATE TABLE rag_case_memory (
    case_id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    global_cr_id             TEXT NOT NULL REFERENCES creatives_vault(global_cr_id),
    case_type                TEXT NOT NULL,
    country_code             TEXT NOT NULL,
    spend_usd                REAL NOT NULL,
    vso_count                INTEGER NOT NULL,
    paid_count               INTEGER NOT NULL,
    realized_cpa_usd         REAL,
    distilled_rule_text      TEXT NOT NULL,
    embedding_json           TEXT,
    approved_by_admin        INTEGER NOT NULL DEFAULT 1,
    created_at               TEXT NOT NULL
);
```

## 7. 工程模块、独立站联调 API 清单与零硬编码 Gemini Prompt 契约

### 7.1 工程目录职责（环境变量 `.env` 驱动端口与路径）

* 技术栈：**Python 3.11 + FastAPI + SQLite（WAL）/ PostgreSQL 16 + Tailwind CSS 响应式工作台 + Pillow / ImageHash + `google-genai` SDK**。
* 核心模块：
  * `app/config/dynamic_registry.py`：统一缓存并热加载 `country_market_rules`、`compliance_and_brand_lexicon`、`system_hyperparams_and_dicts` 与 `payment_channels` 配置。
  * `app/integrations/store_link_api.py`：独立站合法选项拉取、《预选链接创建包》HMAC 幂等提交、回传 `Cxxxx` 链接接收、换落地页刷新与未登记归位同步客户端。
  * `app/ingestors/fb_csv_parser.py`：`utf-8-sig / gb18030` 自适应 CSV 解析器（兼容中英文表头映射、自动剥离空汇总行、合并双购买指标、按当值排班表 `site_buyer_assignments` 归属战绩）。
  * `app/engines/margin_and_breakeven.py`：下单时刻汇率/百盒货本/分国家运费静态快照计算器 + 分国家滚动 30 天动态保本 CPA 计算器。
  * `app/engines/vso_leaderboard.py`：动态测试单剥离、VSO 去重、分国家自适应赛马计分、`Top K` 股票池晋级与预算硬上限分配器。
  * `app/engines/rubric_calibrator.py`：`T+N` 小时归因落定扫描、特征 Lift 平滑收缩重算与 Spearman 回测门控引擎。
  * `app/ai/pre_launch_gate.py`：动态词库第一轨硬拦截 + 第二轨动态权重评分 + 独立站预选包自动组装 + 免死探索签放行器。
  * `app/ai/cross_site_cloner.py`：基于当前活跃站点列表与实时高毛利热销 SKU 池的 **`1 变 N` 跨站脱敏克隆生成器**。

### 7.2 交付独立站后台开发团队的 4 个内部接口联调清单

| 接口路径与方法 | 用途说明 | 关键输入与回传约束 |
| :--- | :--- | :--- |
| `GET /api/v1/ad-brain/sites/{site_id}/link-options` | 拉取该店当前合法的钩子、形式（单图/轮播/视频）、卖点、语言枚举及在售专辑页/单品页列表 | 供 Ad Brain 动态渲染下拉框与 AI 预选包，零静态枚举硬编码 |
| `POST /api/v1/ad-brain/sites/{site_id}/creatives/register-link` | 接收投手确认后的素材文件与预选创建包，落库绑定探针并签发 `Cxxxx` | 强制 `idempotency_key` 幂等防重，回传 `cr_code` 与完整带宏 `tracking_url` |
| `PATCH /api/v1/ad-brain/sites/{site_id}/creatives/{cr_code}/landing` | 同步修改已有 `Cxxxx` 素材的落地页 | 返回更新后的 `tracking_url`，触发 Ad Brain 标红提醒替换 Meta 旧链接 |
| `GET /api/v1/ad-brain/sites/{site_id}/reclaimed-ads` | 增量拉取独立站后台手动“去素材库归位”的未登记广告映射与主像素状态 | 返回 `[{"ad_id": "...", "cr_code": "C0002"}]`，自动追认历史漏绑访客与订单 |

### 7.3 零字面量硬编码的 Gemini API 动态模板契约

#### 契约一：动态词库安检 + 动态权重软评分 + 独立站《预选链接创建包》生成 Prompt

```text
你是高合规跨境独立站投流风控与 2026年10月底最新版 Meta Andromeda (Retrieval MoE + GenRecs) 转化审计专家。
请审查准备投往目标市场【{country_code}（默认语言：{market_default_lang}）】、站点【{site_id} : {active_clean_domain}（当前品牌：{current_brand_name}）】的待上刊素材（媒体类型：{media_type}，版式：{post_format}）：
- 外围主文案：{primary_text} | 卡片主标题：{headline_text} | 卡片副标题：{description_text} | 公共主页名：{page_name}
- 当前站点真实生效促销规则：{active_promos_json}
- 数据库实时加载的禁用医疗词/高危视觉禁令/禁用询盘词/废弃旧品牌词黑名单：{dynamic_compliance_lexicon_json}
- 当前站点全量合法 SKU 与精确毫克规格表：{valid_sku_specs_json}
- 当前站点合法生链选项字典 (钩子/形式/卖点/语言/专辑与单品路由)：{store_link_options_json}
- 当前系统演进阶段：{enforcement_phase} | 当前生效动态特征权重表：{dynamic_rubric_weights_json}
- 投手剩余免死探索签：{remaining_explore_quota} | 本地历史相似已结案正负样本：{rag_top_cases}

请严格输出 JSON：
1. 【第一轨：保命与防呆死红线 (hard_gate_violations)】：逐项比对是否命中 {dynamic_compliance_lexicon_json} 中的任何高危视觉规则、医疗药效词或已废弃/他站品牌词；是否超出 {active_promos_json} 虚构折扣或赠品；画面印出的 SKU 代号与毫克规格是否与 {valid_sku_specs_json} 冲突或存在 AI 乱码拼写；{page_name} 是否命中异常主页正则。命中任一 HARD_BLOCK 项则 verdict="HARD_GATE_BLOCK"，置灰独立站生链按钮。
2. 【第二轨：动态特征识别与软评分】：识别命中的全部特征键及是否属于新奇探索概念 is_novel_concept，由后端结合 {dynamic_rubric_weights_json} 计算当前软评分。
3. 【组装独立站《预选链接创建包》 (prefilled_link_package)】：严格从 {store_link_options_json} 的合法枚举与路由中匹配预填 hook_tag、format_tag、selling_point_tag、lang_tag、landing_type、landing_value 与 remark。
4. 【策略与秒改建议】：输出适配 {country_code} 市场与站点设备策略 {allowed_devices_json} 的三槽位优化文案（使用 {market_default_lang} 对应的地道母语撰写）。
```

#### 契约二：冠军图跨活跃站点“`1 变 N`”动态脱敏裂变生成 Prompt

```text
站点 {source_site_id} 的素材 {global_cr_id} 在【{country_code}】市场经归因落定后跑出已付 CPA ${realized_cpa}（优于该国当前动态保本线 ${dynamic_breakeven_cpa}），已晋升 Top {top_k_pool_size} 核心股票池。
请提取其底层获客槽位结构，为当前同市场其余 {target_sites_count} 个活跃独立站 {active_target_sites_json}（含各站专属域名与各自当前品牌名）分别生成互不撞衫的克隆执行单与各站专属《预选链接创建包》：
1. 严禁复用原图构图与背景色调（确保重构后哈希相似度低于 {phash_cross_site_max_sim}，且严禁出现 {deprecated_or_other_site_brands} 中的旧品牌或其他站点品牌词）；
2. 每套方案从系统实时查询出的【{country_code} 近30天高毛利动销主推品池：{dynamic_high_margin_hot_skus_json}】中错位挑选 3-4 个缩写代号，严格按其 spec_label 标注规格零差错；
3. 每套方案按各目标站的合法选项字典配齐 {market_default_lang} 三槽位文案与预选生链包，供各站当值投手确认后分别调各站独立 API 签发新 Cxxxx 探针链接。
```

## 8. 分阶段极速交付里程碑（MVP 3 天上线路线图）

| 阶段 | 核心交付模块 | 上线即刻产生的业务止血与扩盘价值 |
| :--- | :--- | :--- |
| **Phase 1（Day 1）** | 16 张全解耦表与出厂种子配置初始化（含 `M:N` 排班表、分国家规则表、通道话术表、全局超参数页）、快照级毛利账本、双编码 CSV 解析器、**通道模板驱动的大单拒付抢救台** | 当天看清全盘含死户真实总消耗 ROI；用通道自适应话术捞回刷卡失败真实大客户；支持随时换人接店、改汇率、调 Zelle 待定费率、增删测试账号而零代码改动 |
| **Phase 2（Day 2）** | 动态词库第一轨死红线 + Phase A 动态软评分与探索配额 + **独立站《预选链接创建包》确认与 `register-link` API 联调闭环** | 一处传图确认即拿回独立站绑好探针的真实 `?cr=Cxxxx...` 链接；未来换品牌名或新增风控词只需在网页词库点添加即刻全站生效 |
| **Phase 3（Day 3）** | 分辨率字典画像补全与断链缝合、未登记归位同步、盘中隔离急诊室、**`T+N` 周度特征权重自动校准器**与 **`1 变 N` 跨活跃站动态裂变器** | 满样本自动接管初始分值，未来扩至 10+ 站点或新开加拿大/澳洲/欧洲/中东市场时，后台新增一行国家配置即可无缝横向复制 |
