# Ad Brain ↔ VialCove 总后台双桥密钥与站点对齐台账（6 站 / 6 投手）

更新时间：2026-11-23T01:58:00+08:00（位于 `/data/` 目录，已列入 `.gitignore`，严禁外泄或写入前端）

## 一、机制与实测通车状态（`peptide-core 0.34.13` / 总后台 `2026.11.22-1558`）
- 密钥由 **VialCove 总后台 → Ad Brain 接口 → 给所有店铺开启** 统一生成，服务端 `User-Agent: AdBrain-Bridge/1.0` + 4 头 HMAC-SHA256 签名已全部实测打通。

| 店铺 / 负责投手 | 登录账号 | 站点 ID | 站点标识 (`X-AdBrain-Site`) | 接口根地址 (`base_url`) | 实测状态 |
|---|---|---|---|---|---|
| **光辉** | `GH` | `s0008` | `lumornea.com` | `https://www.lumornea.com/wp-json/peptide/v1/adbrain/` | ✅ 200 OK（options + pull 已通车） |
| **李军** | `JUN` | `s0006` | `sarnovea.com` | `https://www.sarnovea.com/wp-json/peptide/v1/adbrain/` | ✅ 200 OK（options + pull 已通车） |
| **老毛** | `LM` | `s0009` | `korgavex.com` | `https://www.korgavex.com/wp-json/peptide/v1/adbrain/` | ✅ 200 OK（options + pull 已通车） |
| **芒果** | `MG` | `s0010` | `dalhoben.com` | `https://www.dalhoben.com/wp-json/peptide/v1/adbrain/` | ✅ 200 OK（options + pull 已通车） |
| **阳** | `YANG` | `s0007` | `rovkazar.com` | `https://www.rovkazar.com/wp-json/peptide/v1/adbrain/` | ✅ 200 OK（options + pull 已通车） |
| **地瓜** | `DG` | `s0011` | 待填 | `local://mock-store/s0011`（密钥已就绪） | ⏳ 待提供地瓜店铺域名后一键启用 |
