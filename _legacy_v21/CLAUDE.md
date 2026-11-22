# CLAUDE.md — Peptides Ad Brain V2.1 架构与操盘铁律手册

本仓库为 **Peptides Ad Brain V2.1（多肽广告全局数据大脑与千人千面投手带教系统）**，服务于 `1..N` 个物理隔离的多肽（Peptides）跨境 WooCommerce 独立站与 `1..M` 名 Meta 投手（覆盖美国本土 `US` + 波多黎各 `PR` 免清关区，兼具单盒引流与满 `\$600` 诊所/实验室 B2B 整盒混批业务）。

---

## 核心执行铁律（严禁违背）

1. **绝对禁止调用任何 Meta 官方 API**：
   - 全系统只允许读取投手离线导出的中/英文 CSV、XLSX 与本地创意素材文件，物理杜绝多个独立 BM 产生 API Token、IP 或指纹层面的跨户关联连坐。
2. **双层预算硬锁（代码级 `assert` 强校验）**：
   - 单广告系列推荐总预算必须 `<= campaign_cap`，整站所有广告系列推荐预算之和必须 `<= site_cap`（见 `config/buyers.toml` 的 `site_cap` 与 `config/budgets.csv` 的 `__SITE__`）；
   - 单次扩量步幅严格锁死 `<= +20%`（`scale_step = 0.20`），且编辑后 3 天冷却期内禁止连续叠加改预算。
3. **追踪失真或收银台熔断时禁止盲目扩砍**：
   - 当 Pixel 与 WooCommerce 实付单核对未通过（`T1`/`T2` 异常）时，禁止任何扩量建议；
   - 当三四手高风控收单通道异常导致大量订单卡 `wc-pending` / `wc-failed` 触发 **收银台熔断器 (`checkout_breaker`)** 时，自动冻结高意向结账广告组的关停（`pause`）与砍预算（`cut`）动作，联动客服执行 WhatsApp 弃单催付。
4. **上新 3 秒防炸 BM 安检门与跨站洗指纹隔离**：
   - 所有新上传素材与广告文案实时读取 `config/compliance_rules.json`（支持运行时免重启热更新），命中受控多肽原名及数字谐音变体（如 `S3maglutide`、`T1rzepatide`、`R3tatrutide`）、针管注射器或减肥身材对比立即红灯拦截；
   - 跨不同站点上传相同 `MD5` 或 `pHash` 视觉相似度 `> 85%` 的素材立即拦截，严防多 BM 素材同源关联封户。
5. **客户隐私零留存**：
   - WooCommerce 订单导入器自动剥离客户姓名、邮箱、电话与街道地址，数据库 `data/adlab.sqlite` 与归档目录 `archive/` 严禁留存任何买家 PII 明文。

---

## 每日标准工作流（Daily Run）

1. `.\.venv\Scripts\python.exe -m adlab status` —— 核查各投手今日导出表是否齐全。
2. `.\.venv\Scripts\python.exe -m adlab daily` —— 自动解析中/英文 Meta 导出表、WooCommerce 订单表（含 T+3 / 7 日滚动回溯覆盖）、GA4 落地页表与新素材安检，输出 `reports/<date>/zh/team.md`（老板内参）与 `reports/<date>/zh/<buyer>.md`（各投手专属作战卡）。
3. 如需在重点简报末尾追加人工/AI 复盘意见，可在对应 `.md` 末尾添加 `## Analyst notes (Claude)` 标题段（保持该英文锚点标题以便 Web 工作台自动提取渲染，正文使用纯正多肽实战中文）。

---

## 关键目录与配置映射

- `config/domain_profile.json`：多肽行业基因库（`\$600` B2B 大单阈值、`7.5%+10%+2.5%` 高风控通道扣点、5 大爆款视觉分类、5 大痛点钩子、6 款真实多肽 Kit SKU 成本表、多模态防炸户预审 Prompt）。
- `config/compliance_rules.json` & `config/compliance.toml`：一类必死药名及变体正则、二类注射/医疗宣称词、三类高危视觉概念及跨站 `pHash > 85%` 防关联拦截提示模板。
- `config/buyers.toml` & `config/budgets.csv`：动态 `1..N` 站点、`1..M` 投手画像与 `site_cap` 预算硬上限。
- `config/columns.toml`：Meta 广告管理工具与 WooCommerce 全量中英文表头模糊映射字典。
- `adlab/compliance_gate.py`：64 位 DCT 感知哈希计算、PNG 文本块/OCR 敏感词热更新扫描与跨站防关联安检门。
- `adlab/metrics.py` & `adlab/planner.py`：POAS 真实净利核算、`US`/`PR` 剪刀差、收银台熔断器与贝叶斯预算求解器。
- `sample_data/`：可直接拖入 Web 上传页验证的中/英文 Meta CSV、WooCommerce CSV、合规盲标图、敏感词违规图与跨站 `pHash > 85%` 撞图样本。
