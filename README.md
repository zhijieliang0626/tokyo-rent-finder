# 驹场东大前 找房

自动搜集「到 駒場東大前 通勤 ≤40 分钟、换乘 ≤2 次」的租房，并在网页上筛选。

- **数据来源**：CHINTAI（chintai.net）一览页，不用 SUUMO
- **默认条件**（改 `config.json`）：
  - 家賃 ≤ 13 万円（`rent_includes_fee: true` 则含管理费）
  - 面积 ≥ 35㎡
  - 车站徒步 ≤ 10 分
  - 築 ≤ 30 年
  - 通勤 ≤ 40 分、换乘 ≤ 2 次
- **更新**：GitHub Actions 每 3 小时自动抓一次；也可以在 Actions 页面手动点 *Run workflow* 立刻更新
- **网页**：GitHub Pages（`docs/` 文件夹）。打开网页就是最新数据，刷新即可

## 第一次设置（约 3 分钟）

1. 在 GitHub 新建一个仓库（例如 `tokyo-rent-finder`，Public），把本文件夹里所有文件上传进去
   （包括隐藏的 `.github` 文件夹）
2. 仓库 **Settings → Pages**：Source 选 *Deploy from a branch*，Branch 选 `main`，文件夹选 `/docs`，保存
3. 仓库 **Settings → Actions → General → Workflow permissions**：选 *Read and write permissions*，保存
4. **Actions** 标签页 → 左边「抓取房源」→ *Run workflow*，跑一次（约 15–20 分钟）
5. 打开 `https://<你的用户名>.github.io/tokyo-rent-finder/`

## 文件说明

| 文件 | 作用 |
|---|---|
| `config.json` | 搜索条件 |
| `scraper/rail_graph.py` | 线路图和站间时间，计算每个车站到驹场东大前的通勤时间 |
| `scraper/chintai_stations.json` | CHINTAI 车站代码 |
| `scraper/scrape.py` | 抓取脚本 |
| `docs/index.html` | 网页 |
| `docs/data/*.json` | 抓到的数据（由 Actions 自动更新） |

## 注意

- 通勤时间是按常见班次估算的「乘车 + 换乘」时间，不含走到车站和第一班车的等待，误差约 ±3 分钟。签约前用 Google Maps / 乗換案内 核对。
- `max_rent_yen` 只能用 CHINTAI 支持的档位：…100000, 110000, 120000, 130000, 140000, 150000…
- 同一套房常常由多家中介同时登出，网页默认把它们合并显示（可以关掉）。
- 房源可能已经被订走，以 CHINTAI 页面为准。抓取间隔 1.5 秒/次，只读一览页，遵守 robots.txt。
