"""Download latest international football CSVs from martj42/international_results and rebuild site/data.json."""
from __future__ import annotations

import urllib.request
from pathlib import Path

from src.build import main as build_main

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
BASE_URL = "https://raw.githubusercontent.com/martj42/international_results/master"
FILES = ["results.csv", "shootouts.csv", "former_names.csv"]


def refresh_csvs():
    RAW.mkdir(parents=True, exist_ok=True)
    for fname in FILES:
        url = f"{BASE_URL}/{fname}"
        dest = RAW / fname
        print(f"Downloading {url} -> {dest}...")
        urllib.request.urlretrieve(url, dest)
    print("All CSVs refreshed from martj42/international_results.")


if __name__ == "__main__":
    refresh_csvs()
    build_main()
