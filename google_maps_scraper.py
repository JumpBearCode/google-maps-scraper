"""
Google Maps Restaurant Scraper

Uses the official Google Places API (New) with adaptive grid search
to find restaurants in a given area and identify which ones lack a website.
"""

import argparse
import csv
import json
import math
import os
import sys
import time

import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "")
BASE_URL = "https://places.googleapis.com/v1/places:searchText"

# Fields to request from the API (controls billing tier)
FIELD_MASK = ",".join([
    "places.id",
    "places.displayName",
    "places.formattedAddress",
    "places.websiteUri",
    "places.nationalPhoneNumber",
    "places.rating",
    "places.userRatingCount",
    "places.businessStatus",
    "places.googleMapsUri",
    "places.types",
])

# Maximum results the API returns per query (across all pages)
MAX_RESULTS_PER_QUERY = 60
# Results per page
PAGE_SIZE = 20
# Minimum radius in meters before we stop subdividing
MIN_RADIUS_METERS = 200
# Delay between API calls to stay under rate limits
REQUEST_DELAY_SECONDS = 0.3


def text_search(query: str, lat: float, lng: float, radius: float,
                page_token: str | None = None) -> dict:
    """Execute a single Places API Text Search request."""
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": API_KEY,
        "X-Goog-FieldMask": FIELD_MASK + ",nextPageToken",
    }

    body: dict = {
        "textQuery": query,
        "pageSize": PAGE_SIZE,
        "locationBias": {
            "circle": {
                "center": {"latitude": lat, "longitude": lng},
                "radius": radius,
            }
        },
    }

    if page_token:
        body["pageToken"] = page_token

    time.sleep(REQUEST_DELAY_SECONDS)
    resp = requests.post(BASE_URL, headers=headers, json=body, timeout=30)
    resp.raise_for_status()
    return resp.json()


def search_all_pages(query: str, lat: float, lng: float,
                     radius: float) -> list[dict]:
    """Fetch all pages (up to 60 results) for a single location search."""
    all_places = []
    page_token = None

    for _ in range(3):  # max 3 pages
        data = text_search(query, lat, lng, radius, page_token)
        places = data.get("places", [])
        all_places.extend(places)

        page_token = data.get("nextPageToken")
        if not page_token:
            break

    return all_places


def offset_lat_lng(lat: float, lng: float, dx_m: float,
                   dy_m: float) -> tuple[float, float]:
    """Offset a lat/lng coordinate by dx (east) and dy (north) in meters."""
    new_lat = lat + (dy_m / 111_320)
    new_lng = lng + (dx_m / (111_320 * math.cos(math.radians(lat))))
    return new_lat, new_lng


def generate_grid_centers(lat: float, lng: float, radius_km: float,
                          step_km: float) -> list[tuple[float, float]]:
    """
    Generate a grid of center points that covers a circle of radius_km
    around (lat, lng), with each grid cell being step_km apart.
    """
    centers = []
    step_m = step_km * 1000
    radius_m = radius_km * 1000
    steps = int(math.ceil(radius_m / step_m))

    for dy in range(-steps, steps + 1):
        for dx in range(-steps, steps + 1):
            cx, cy = dx * step_m, dy * step_m
            # Only include points within the overall search radius
            if math.sqrt(cx**2 + cy**2) <= radius_m + step_m:
                clat, clng = offset_lat_lng(lat, lng, cx, cy)
                centers.append((clat, clng))

    return centers


def adaptive_search(query: str, lat: float, lng: float, radius: float,
                    seen_ids: set[str], depth: int = 0) -> list[dict]:
    """
    Search an area. If results hit the 60-result cap, subdivide into
    4 quadrants and search each recursively (adaptive grid refinement).
    """
    max_depth = 5
    results = search_all_pages(query, lat, lng, radius)
    new_results = [p for p in results if p.get("id") not in seen_ids]

    for p in new_results:
        seen_ids.add(p.get("id", ""))

    # If we hit the cap and radius is large enough, subdivide
    if len(results) >= MAX_RESULTS_PER_QUERY and radius > MIN_RADIUS_METERS and depth < max_depth:
        half_r = radius / 2
        offset = radius * 0.5
        quadrants = [
            offset_lat_lng(lat, lng, -offset, offset),   # NW
            offset_lat_lng(lat, lng, offset, offset),     # NE
            offset_lat_lng(lat, lng, -offset, -offset),   # SW
            offset_lat_lng(lat, lng, offset, -offset),    # SE
        ]
        for qlat, qlng in quadrants:
            sub_results = adaptive_search(
                query, qlat, qlng, half_r, seen_ids, depth + 1
            )
            new_results.extend(sub_results)

    return new_results


def extract_place_info(place: dict) -> dict:
    """Extract relevant fields from a Places API response object."""
    display_name = place.get("displayName", {})
    website = place.get("websiteUri", "")

    return {
        "place_id": place.get("id", ""),
        "name": display_name.get("text", ""),
        "address": place.get("formattedAddress", ""),
        "phone": place.get("nationalPhoneNumber", ""),
        "website": website,
        "has_website": bool(website),
        "rating": place.get("rating", ""),
        "rating_count": place.get("userRatingCount", ""),
        "status": place.get("businessStatus", ""),
        "google_maps_url": place.get("googleMapsUri", ""),
        "types": ", ".join(place.get("types", [])),
    }


def save_csv(places: list[dict], output_path: str) -> None:
    """Save results to CSV."""
    if not places:
        print("No results to save.")
        return

    fieldnames = places[0].keys()
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(places)

    print(f"Saved {len(places)} results to {output_path}")


def save_json(places: list[dict], output_path: str) -> None:
    """Save results to JSON."""
    if not places:
        print("No results to save.")
        return

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(places, f, ensure_ascii=False, indent=2)

    print(f"Saved {len(places)} results to {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Scrape Google Maps for restaurants missing a website"
    )
    parser.add_argument(
        "query",
        help='Search query, e.g. "Korean restaurant Atlanta"',
    )
    parser.add_argument(
        "--lat", type=float, required=True,
        help="Center latitude of search area",
    )
    parser.add_argument(
        "--lng", type=float, required=True,
        help="Center longitude of search area",
    )
    parser.add_argument(
        "--radius", type=float, default=5.0,
        help="Search radius in km (default: 5.0)",
    )
    parser.add_argument(
        "--grid-step", type=float, default=1.0,
        help="Grid step size in km (default: 1.0)",
    )
    parser.add_argument(
        "--output", default="results.csv",
        help="Output file path (supports .csv and .json, default: results.csv)",
    )
    parser.add_argument(
        "--no-website-only", action="store_true",
        help="Only output restaurants that do NOT have a website",
    )

    args = parser.parse_args()

    if not API_KEY:
        print("Error: GOOGLE_MAPS_API_KEY not set.")
        print("Create a .env file with: GOOGLE_MAPS_API_KEY=your_key_here")
        sys.exit(1)

    # Generate grid centers covering the search area
    centers = generate_grid_centers(args.lat, args.lng, args.radius, args.grid_step)
    grid_radius = args.grid_step * 1000  # convert km to meters

    print(f"Search query: {args.query}")
    print(f"Center: ({args.lat}, {args.lng}), Radius: {args.radius}km")
    print(f"Grid step: {args.grid_step}km → {len(centers)} grid cells")
    print(f"Each cell uses adaptive search (subdivides if >60 results)")
    print()

    seen_ids: set[str] = set()
    all_places: list[dict] = []
    api_calls = 0

    for i, (clat, clng) in enumerate(centers, 1):
        print(f"[{i}/{len(centers)}] Searching around ({clat:.4f}, {clng:.4f})...",
              end=" ", flush=True)

        before = len(seen_ids)
        results = adaptive_search(args.query, clat, clng, grid_radius, seen_ids)

        new_places = [extract_place_info(p) for p in results]
        all_places.extend(new_places)
        new_count = len(seen_ids) - before

        print(f"found {new_count} new ({len(seen_ids)} total)")

    # Filter to no-website only if requested
    if args.no_website_only:
        all_places = [p for p in all_places if not p["has_website"]]
        print(f"\nFiltered to {len(all_places)} restaurants WITHOUT a website")

    # Save output
    print()
    if args.output.endswith(".json"):
        save_json(all_places, args.output)
    else:
        save_csv(all_places, args.output)

    # Summary
    total = len(all_places)
    no_website = sum(1 for p in all_places if not p["has_website"])
    has_website = total - no_website
    print(f"\nSummary: {total} restaurants total")
    print(f"  - With website:    {has_website}")
    print(f"  - Without website: {no_website}")


if __name__ == "__main__":
    main()
