# Google Maps 餐馆数据爬取工具

使用 **Google Places API (New)** 官方接口，通过自适应网格搜索，爬取 Google Maps 上的餐馆数据。核心用途：找出哪些餐馆没有列出自己的网站。

## 工作原理

### 问题

Google Places API 单次搜索最多返回 **60 条结果**。搜 "Korean restaurant Atlanta"，即使亚特兰大有 1000 家韩餐，你也只能拿到排名最靠前的 60 家。

### 解决方案：自适应网格搜索

借鉴微积分中数值积分的思想 —— 把搜索区域切成足够小的格子，逐个搜索：

```
┌──────────────────────────┐
│  ●───●───●───●───●───●   │   ● = 网格中心点（间距 1km）
│  │   │   │   │   │   │   │   每个 ● 搜索半径 1km 内的餐馆
│  ●───●───●───●───●───●   │
│  │   │   │   │   │   │   │   如果某个格子返回了 60 条（触顶），
│  ●───●───●───●───●───●   │   自动细分为 4 个子格子
│  │   │   │   │   │   │   │   继续递归搜索。
│  ●───●───●───●───●───●   │
│  │   │   │   │   │   │   │   所有结果通过 place_id 去重，
│  ●───●───●───●───●───●   │   不会有重复数据。
│                          │
└──────────────────────────┘
```

### 核心参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--radius` | 5.0 km | 总搜索区域半径 |
| `--grid-step` | 1.0 km | 每个网格的步长，越小越细致，但 API 调用越多 |
| `--no-website-only` | 关闭 | 只输出没有网站的餐馆 |

#### `--radius` 和 `--grid-step` 的关系

- `--radius 5 --grid-step 1` → 约 80 个格子 → 覆盖 5km 半径，足够细致
- `--radius 10 --grid-step 2` → 约 80 个格子 → 覆盖 10km 半径，粒度较粗
- `--radius 5 --grid-step 0.5` → 约 310 个格子 → 非常细致，API 调用更多

#### 什么时候会触发自适应细分？

当某个格子返回恰好 60 条结果（API 上限）时，脚本认为该区域可能还有遗漏。它会自动将该格子拆分为 4 个象限，每个象限半径减半，再次搜索。最多递归 5 层，或直到半径小于 200m。

### API 费用估算

Places API **Enterprise 级别**（获取 `websiteUri` 字段必需）标价 $35/1,000 次请求，但每月有 **1,000 次免费额度**。

| 场景 | 网格数 | 预估 API 调用次数 | 月费用 |
|------|--------|-------------------|--------|
| 5km 半径，1km 步长 | ~80 | ~100-150 | **免费**（在 1K 额度内） |
| 10km 半径，1km 步长 | ~310 | ~350-500 | ~$0-17 |
| 20km 半径，2km 步长 | ~310 | ~350-500 | ~$0-17 |
| 整个城市（30km，1km 步长） | ~2,800 | ~3,000+ | ~$70+ |

大多数场景（搜索某个街区或城区），**免费额度完全够用**。

## 安装

### 前提条件

- Python 3.11+
- [uv](https://docs.astral.sh/uv/)（Python 包管理器）
- 一个启用了 **Places API (New)** 的 Google Cloud 项目

### 1. 获取 Google Maps API Key

1. 打开 [Google Cloud Console](https://console.cloud.google.com/)
2. 创建新项目（或选择已有项目）
3. 进入 **APIs & Services → Library**
4. 搜索 **"Places API (New)"**，点击 **Enable**
5. 进入 **APIs & Services → Credentials**
6. 点击 **Create Credentials → API Key**
7. （推荐）将 Key 的权限限制为仅 Places API

### 2. 克隆项目并安装依赖

```bash
git clone https://github.com/JumpBearCode/google-maps-scraper.git
cd google-maps-scraper

# 安装依赖
uv sync
```

### 3. 配置 API Key

```bash
cp .env.example .env
```

编辑 `.env` 文件，填入你的 API Key：

```
GOOGLE_MAPS_API_KEY=你的_api_key
```

## 使用方法

### 基本用法：搜索某个区域的餐馆

```bash
uv run python google_maps_scraper.py "Korean restaurant" \
    --lat 33.749 --lng -84.388 \
    --radius 5 \
    --output results.csv
```

### 只查找没有网站的餐馆

```bash
uv run python google_maps_scraper.py "restaurant Atlanta" \
    --lat 33.749 --lng -84.388 \
    --radius 5 \
    --no-website-only \
    --output no_website.csv
```

### 搜索更大的区域（使用更粗的网格）

```bash
uv run python google_maps_scraper.py "Chinese restaurant" \
    --lat 33.749 --lng -84.388 \
    --radius 15 \
    --grid-step 2 \
    --output chinese_restaurants.csv
```

### 输出为 JSON 格式

```bash
uv run python google_maps_scraper.py "restaurant" \
    --lat 33.749 --lng -84.388 \
    --radius 3 \
    --output results.json
```

### 如何获取目标区域的经纬度

1. 打开 [Google Maps](https://maps.google.com)
2. 在目标区域的中心点 **右键点击**
3. 第一个选项会显示坐标 —— 点击即可复制
4. 分别填入 `--lat` 和 `--lng`

## 输出字段

| 字段 | 说明 |
|------|------|
| `place_id` | Google Place 唯一 ID |
| `name` | 餐馆名称 |
| `address` | 完整地址 |
| `phone` | 电话号码 |
| `website` | 网站 URL（没有则为空） |
| `has_website` | `True` / `False` |
| `rating` | Google 评分（1-5） |
| `rating_count` | 评价数量 |
| `status` | `OPERATIONAL`（营业中）、`CLOSED_TEMPORARILY`（暂停营业）等 |
| `google_maps_url` | 该餐馆的 Google Maps 链接 |
| `types` | 类型标签（如 `restaurant, food, korean_restaurant`） |

## 爬取流程

```
1. 解析参数（搜索词、中心经纬度、半径、网格步长）
           │
           ▼
2. 生成覆盖搜索区域的网格中心点
           │
           ▼
3. 对每个网格：
   ├── 调用 Places API Text Search（最多 3 页 = 60 条）
   ├── 如果返回 60 条（触顶）：
   │   └── 拆分为 4 个象限，递归搜索
   └── 用 place_id 去重
           │
           ▼
4. 提取字段：名称、地址、电话、网站、评分等
           │
           ▼
5. （可选）过滤出没有网站的餐馆
           │
           ▼
6. 保存为 CSV 或 JSON
```
