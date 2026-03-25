# Google Maps Restaurant Scraper

Scrape restaurant data from Google Maps using the **official Places API (New)** with adaptive grid search. Designed to find restaurants that are missing a website listing.

## How It Works

### The Problem

The Google Places API returns at most **60 results per query**. If you search "Korean restaurant Atlanta", you'll only get the top 60 — even if there are 1,000.

### The Solution: Adaptive Grid Search

Inspired by numerical integration (calculus), we divide the search area into small grid cells and search each one individually:

```
┌──────────────────────────┐
│  ●───●───●───●───●───●   │   ● = grid center (1km apart)
│  │   │   │   │   │   │   │   Each ● searches a 1km radius
│  ●───●───●───●───●───●   │
│  │   │   │   │   │   │   │   If any cell returns 60 results
│  ●───●───●───●───●───●   │   (the API cap), it automatically
│  │   │   │   │   │   │   │   subdivides into 4 smaller cells
│  ●───●───●───●───●───●   │   and searches again.
│  │   │   │   │   │   │   │
│  ●───●───●───●───●───●   │   Results are deduplicated by
│                          │   place_id across all cells.
└──────────────────────────┘
```

### Key Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `--radius` | 5.0 km | Total search area radius from center point |
| `--grid-step` | 1.0 km | Size of each grid cell. Smaller = more thorough but more API calls |
| `--no-website-only` | off | Only output restaurants that lack a website |

#### How `--radius` and `--grid-step` interact

- `--radius 5 --grid-step 1` → ~80 grid cells → covers 5km radius thoroughly
- `--radius 10 --grid-step 2` → ~80 grid cells → covers 10km radius, coarser
- `--radius 5 --grid-step 0.5` → ~310 grid cells → very thorough but more API calls

#### When does adaptive subdivision trigger?

If a single grid cell returns exactly 60 results (the API maximum), the scraper assumes there may be more restaurants in that area. It automatically splits the cell into 4 quadrants with half the radius and searches each one. This repeats up to 5 levels deep or until the radius is below 200m.

### API Cost Estimation

The Places API **Enterprise tier** (required for `websiteUri`) costs $35 per 1,000 requests, but includes **1,000 free requests/month**.

| Scenario | Grid Cells | Est. API Calls | Monthly Cost |
|----------|-----------|---------------|-------------|
| 5km radius, 1km step | ~80 | ~100-150 | **Free** (within 1K quota) |
| 10km radius, 1km step | ~310 | ~350-500 | ~$0-17 |
| 20km radius, 2km step | ~310 | ~350-500 | ~$0-17 |
| Full city (30km, 1km step) | ~2,800 | ~3,000+ | ~$70+ |

For most use cases (searching a specific neighborhood or city district), the **free tier is sufficient**.

## Setup

### Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) (Python package manager)
- A Google Cloud project with the **Places API (New)** enabled

### 1. Get a Google Maps API Key

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or select existing)
3. Navigate to **APIs & Services → Library**
4. Search for **"Places API (New)"** and click **Enable**
5. Go to **APIs & Services → Credentials**
6. Click **Create Credentials → API Key**
7. (Recommended) Restrict the key to only the Places API

### 2. Clone and Install

```bash
git clone https://github.com/JumpBearCode/google-maps-scraper.git
cd google-maps-scraper

# Install dependencies
uv sync
```

### 3. Configure API Key

```bash
cp .env.example .env
```

Edit `.env` and add your API key:

```
GOOGLE_MAPS_API_KEY=your_actual_api_key_here
```

## Usage

### Basic: Search for restaurants in an area

```bash
uv run python google_maps_scraper.py "Korean restaurant" \
    --lat 33.749 --lng -84.388 \
    --radius 5 \
    --output results.csv
```

### Find restaurants WITHOUT a website

```bash
uv run python google_maps_scraper.py "restaurant Atlanta" \
    --lat 33.749 --lng -84.388 \
    --radius 5 \
    --no-website-only \
    --output no_website.csv
```

### Search a larger area with coarser grid

```bash
uv run python google_maps_scraper.py "Chinese restaurant" \
    --lat 33.749 --lng -84.388 \
    --radius 15 \
    --grid-step 2 \
    --output chinese_restaurants.csv
```

### Output as JSON

```bash
uv run python google_maps_scraper.py "restaurant" \
    --lat 33.749 --lng -84.388 \
    --radius 3 \
    --output results.json
```

### How to find lat/lng for your target area

1. Open [Google Maps](https://maps.google.com)
2. Right-click on the center of your target area
3. The first option shows the coordinates — click to copy
4. Use them as `--lat` and `--lng`

## Output Fields

| Field | Description |
|-------|-------------|
| `place_id` | Unique Google Place ID |
| `name` | Restaurant name |
| `address` | Full formatted address |
| `phone` | Phone number |
| `website` | Website URL (empty if none) |
| `has_website` | `True` / `False` |
| `rating` | Google rating (1-5) |
| `rating_count` | Number of reviews |
| `status` | `OPERATIONAL`, `CLOSED_TEMPORARILY`, etc. |
| `google_maps_url` | Direct link to the Google Maps listing |
| `types` | Place types (e.g. `restaurant, food, korean_restaurant`) |

## Scraping Flow

```
1. Parse arguments (query, center lat/lng, radius, grid step)
           │
           ▼
2. Generate grid of center points covering the search area
   (circular coverage using the specified radius and step)
           │
           ▼
3. For each grid cell:
   ├── Call Places API Text Search (up to 3 pages = 60 results)
   ├── If results == 60 (hit the cap):
   │   └── Subdivide into 4 quadrants, search each recursively
   └── Deduplicate by place_id
           │
           ▼
4. Extract fields: name, address, phone, website, rating, etc.
           │
           ▼
5. (Optional) Filter to only restaurants without a website
           │
           ▼
6. Save to CSV or JSON
```
