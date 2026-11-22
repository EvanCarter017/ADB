# Peptides Ad Brain V2.1 — 多肽广告全局数据大脑与千人千面投手带教系统

专为**跨境多肽（Peptides）独立站（美国本土 `US` + 波多黎各免清关区 `PR`，兼具 C 端单盒体验与 B2B 诊所/经销商/实验室满 `\$600` 阶梯混批业务）**打造的纯离线 Meta 广告经营总控与千人千面投手实战带教平台。

> **物理防关联铁律**：全系统**严禁调用任何 Meta 官方 API**，100% 采用离线中/英文 CSV 与 XLSX 拖拽导入架构，确保多个物理隔离的独立 BM 绝对零关联、零连坐风险。

---

## 一键启动（Windows）

双击运行根目录下的 `start_brain.bat`，或在终端执行：

```powershell
# 开启带角色权限隔离（RBAC 403 防越权）的实战 Web 控制台
.\.venv\Scripts\python.exe -m adlab serve --auth --host 127.0.0.1 --port 8765
```

浏览器访问：`http://127.0.0.1:8765/`

### 默认登录凭证（`--auth` 权限隔离模式）

| 角色 | 账号 | 默认密码 | 可见与操作权限范围 |
|---|---|---|---|
| **超级管理员（老板总控）** | `admin` | `peptides888` | 查看全盘 `1..N` 站点、老板专属《全局经营决策与 Meta 竞价深讲内参》、动态增删站点与子账号、审批预算上限 |
| **投手 1 · 阿杰（稳健B2B大单型）** | `b1` | `buyer123` | 仅限 `peptides-westlab.com`（访问他站接口强制 `403` 拦截） |
| **投手 2 · 小林（高频乱改重置学习期型）** | `b2` | `buyer123` | 仅限 `us-lyolab-direct.com`（访问他站接口强制 `403` 拦截） |
| **投手 3 · 大伟（亏损死扛恋战型）** | `b3` | `buyer123` | 仅限 `janopure-peptides.com`（访问他站接口强制 `403` 拦截） |
| **投手 4 · 思思（C端噱头标题党型）** | `b4` | `buyer123` | 仅限 `biovials-express.com`（访问他站接口强制 `403` 拦截） |
| **投手 5 · 阿凯（纯新手待带教型）** | `b5` | `buyer123` | 仅限 `pacific-researchkit.com`（访问他站接口强制 `403` 拦截） |
| **动态新增第 `6..M` 名投手** | `b6`... | `buyer123` | 新增后自动开通独立子账号与收件箱，立即生效 |

> 亦可支持无密码专属令牌链接模式：`.\.venv\Scripts\python.exe -m adlab serve --private-links`。

---

## 核心实战能力矩阵

1. **真实多肽 POAS 净利核算与 `\$600+` B2B 大单识别（`config/domain_profile.json`）**
   - 内置 `RT-10-KIT`（Retatrutide 10mg×10）、`TZ-15-KIT`（Tirzepatide 15mg×10）、`SM-05-KIT`（Semaglutide 5mg×10）、`BPC-TB-KIT`、`GHK-CU-50`、`CJC-IPA-KIT` 真实冻干产线 COGS 与冷链履约成本。
   - 自动扣除高风控收单通道真实损耗（**`7.5%` 通道手续费 + `2.5%` 拒付缓冲**，并单独核算 **`10%` 循环押金占用资金池**），输出真实 **POAS**，精准标记 **`B2B 批发/诊所大客户 ($600+)`**。
2. **上新 3 秒防炸 BM 安检门 + 跨站 `pHash > 85%` 洗指纹查重（`config/compliance_rules.json`）**
   - **热更新词库**：实时拦截一类必死受控多肽与处方药原名及数字谐音变体（如 `s[e3]maglutid`、`t[i1]rzepatid`、`r[e3]tatrutid`、`Ozempic`、`Mounjaro`、`BPC-157` 等）、二类注射/减重宣称（`Subcutaneous`、`Syringe`、`Needle`、`Weight Loss`、`Rx Only`）、三类高危视觉特征（针管/未打码药名瓶贴/胖瘦身材对比）。
   - **跨站防关联红线**：基于 64 位 2D-DCT 感知哈希（`pHash`），当不同独立站上传相同 `MD5` 或视觉相似度 `> 85%` 的同源素材时，立即红灯拦截并提示洗指纹改图方案。
3. **四段漏斗哨兵与三四手收银台异常熔断器（`adlab/funnel.py` + `adlab/planner.py`）**
   - `Click -> LPV` 折损：精准预警斗篷（Cloaking/合规路由）误杀美本/波多黎各真实住宅蜂窝 IP 或跨国跳转超时。
   - `LPV -> ATC/IC` 折损：精准识别 C 端贪便宜散客噱头与 10 支整盒 Kit 批发定价错配。
   - `IC -> Purchase` **收银台熔断器**：当发起结账正常但 WooCommerce 大量卡 `Pending/Failed` 时，判定外部三四手收单通道异常，**自动冻结相关高意向广告组的关停与砍预算建议（转为 `Hold` 保护）**，并提示联动 WhatsApp 1对1 弃单催付。
4. **像素六阶晋升 + Gamma-Poisson 贝叶斯预算求解器（硬锁 `sum <= site_cap` 且单次扩量 `<= +20%`）**
   - 代码级 `assert` 强校验单站推荐预算总和绝不突破 `site_cap`，单广告组/系列单次扩量绝不突破 `+20%`。
   - 支持 **T+3 / 7 日滚动延迟归因回溯**：重新上传近 7 日导出表自动无损覆盖修正历史成交与 POAS，严防重复累加。
5. **双轨内参输出**
   - **老板视角**：《全局经营决策与 Meta 竞价原理深讲内参》（冷启动 ABO 防 CBO 偏食、美本 `US` vs 波多黎各 `PR` 流量剪刀差、频次 `> 2.3` 视觉疲劳替换、高净利 SKU 预算倾斜）。
   - **投手视角**：《每日专属作战与盘感训练卡》+ 多肽真实询盘/卡单互动思考题库 + Brier 预测校准。

---

## 常用命令行速查

```powershell
# 查看各站点今日上传与缺口状态
.\.venv\Scripts\python.exe -m adlab status

# 执行每日数据入库、贝叶斯诊断与中英双轨战报生成
.\.venv\Scripts\python.exe -m adlab daily

# 动态新增第 6..N 个独立站与投手（严禁写死 5 个上限）
.\.venv\Scripts\python.exe -m adlab site add "老周" "peptides-eastcoast.com" --experience senior

# 设置或调整单站/单系列每日预算硬上限
.\.venv\Scripts\python.exe -m adlab cap b1 __SITE__ 1500

# 重建 7 日完整多肽实战演示库与 sample_data/ 拖拽测试包
.\.venv\Scripts\python.exe scripts/seed_peptides_workspace.py

# 运行全量自动化验收测试套件（pytest）
.\.venv\Scripts\python.exe -m pytest -v
```
