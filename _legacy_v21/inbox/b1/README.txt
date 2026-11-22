请将 Evan 负责站点的每日离线导出文件直接拖入本目录（文件名不限，系统自动按列识别）：

每日必传（纯离线物理防关联，严禁接 Meta 官方 API）：
  1. Meta Ads 广告导出表 —— 最近 7 天、广告（Ad）层级、按天（Day）细分（支持中/英文 CSV 或 XLSX）
  2. WooCommerce 订单导出表 —— 最近 7 天全状态订单（含 Completed / Processing / Pending / Failed，CSV）
每周选传：
  3. 站内落地页行为表（GA4 着陆页导出 CSV）
上新必检：
  4. 新广告素材原图 / 视频，文件名以创意编码开头（如 C108_IMG_coa-verified_bulk600_v1.png），自动过 3 秒防炸 BM 安检门与跨站 pHash 查重
  5. 可选：notes.txt 记录今日手动调价/换素材原因

若文件格式异常或触发防关联/敏感词红线，系统会自动移入 _rejected/ 并附带 .reason.txt 整改说明。
