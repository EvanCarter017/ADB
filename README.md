# Peptides Ad Brain V3.0 — 多肽独立站矩阵广告数据大脑（全动态解耦终版）

面向多站点跨境矩阵的 **“全配置化投流量化决策 + 多模态 AI 双轨审图裂变 + 独立站探针生链协同 + 投手千人千面带教”** 自营交易室（Prop-Trading Desk）中枢系统。

> **工程位置**：`D:\Ad Brain`（旧版 V2.1 代码已完整归档于 `_legacy_v21/` 供对照备查，`D:\peptides-ad-brain` 保持原样未动）

---

## 一键启动（Windows）

双击运行 `start_brain_v3.bat`，或在终端执行：

```powershell
cd "D:\Ad Brain"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8890
```

本机打开：`http://127.0.0.1:8890/`（局域网同网段通过主机 IP `:8890` 访问，严禁仅监听环回地址）

### 出厂演示角色与默认登录凭证

| 角色层级 | 登录账号 | 默认密码 | 权限与物理隔离边界 |
| :--- | :--- | :--- | :--- |
| **投资总监（超管 `ADMIN`）** | `admin` | `peptides888` | 全局含死户双口径真实 ROI、15:30 号商报充单、CAPI 热备槽位监控、`T+N` 权重校准审批、跨站 `1 变 N` 裂变派单、全部“四死全活”配置热修改 |
| **一线投手（`BUYER` · 6 人）** | `MG` / `GH` / `LM` / `LJ` / `YANG` / `DG` | `buyer123` | 严格按 `site_buyer_assignments` 时效排班隔离（支持 `M:N` 一人管多站与换岗交接不断账；越权访问他站强制 `403` 拦截） |
| **专职私域客服（`CS_BD`）** | `CS1` | `cs123` | 仅限访问 **60 秒大单拒付黄金抢救台** 与 **WhatsApp 私域二转录入台**，零广告秘钥暴露 |

---

## “四死全活”架构落地清单

### 永久焊死层（4 条物理安全铁律）
1. **100% 严禁调用 Meta Marketing API**：全系统零 Meta API 依赖，离线解析 `utf-8-sig / gb18030` 分国家 CSV / XLSX，物理杜绝跨绿盾 BM 连坐。
2. **发号权 100% 归属独立站后台 + 全局复合主键 `{site_id}_{store_cr_code}`**：通过 HMAC-SHA256 签名与 `idempotency_key` 幂等调用 `register-link` 接口回传真实 `?cr=Cxxxx` 探针链接。
3. **5.2 盘中快照与 5.1/5.3 审图权重物理隔离**：`INTRADAY_DIFF` 快照仅用于单计划吸血鬼止损与 CAPI 掉线告警，通过 `v_ad_canonical_latest` 视图物理隔离结算账与动态特征权重。
4. **预算硬上限强断言 `SUM(推荐预算) <= 站点日上限` + 历史订单静态快照锁**：订单入库即静态冻结当时的 `snapshot_fx_rate`、`cogs_100box_usd` 与本国实际专线运费 `shipping_cost_usd`，日后改汇率/改运费绝不篡改历史利润账。

### 全动态热配置层（网页端即改即生效）
- 站点扩编（`s0011+`）与 `M:N` 投手时效交接（`site_buyer_assignments`）
- 分国家市场规则与一键开国（`US / PR / CA / AU / GB / AE`）+ 滚动 30 天实单动态保本 CPA
- 多收款通道动态费率、滚动压款与英/西双语专属抢救话术模板（`REPAY_* / ZELLE / PAYPAL`）
- 动态合规红线词、高危视觉禁令与废弃品牌黑名单（`DEPRECATED_BRAND_WORD` 5 秒全站拦截）
- 全局统计超参数、9 组内部测试号剥离规则与屏幕分辨率机型档次字典（`TIER_1_FLAGSHIP`）

---

## 运行自动化全链路验收测试

```powershell
cd "D:\Ad Brain"
.\.venv\Scripts\python.exe -m pytest tests/test_v3_acceptance.py -v
```
