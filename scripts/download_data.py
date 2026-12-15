"""Download the Olist Brazilian E-Commerce dataset and verify it.

    python scripts/download_data.py

Source: the public dataset by Olist on Kaggle (CC BY-NC-SA 4.0),
https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
This script fetches an unmodified copy of the CSVs from a public GitHub
mirror and checks every file's SHA-256 against the copy this project was
built and tested with. If you prefer, download the zip from Kaggle and
extract the CSVs into data/raw/ instead: the checks below still apply.
"""
from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

MIRROR = "https://raw.githubusercontent.com/spdrio/Brazilian-E-Commerce-Public-Dataset-by-Olist/HEAD/files/"
RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"
FILES = {
    "olist_customers_dataset.csv": "983a422239e1712ded753b3bf9ecf47dc73f144d306029dcfa99e70a226883d2",
    "olist_order_items_dataset.csv": "0bc4d068c4fe38cbb01bd90e8746e3c613fe7b4baef75fab7b0e329701c3e279",
    "olist_order_payments_dataset.csv": "4f713964f2815dbbaa40b9488268c55aac3627bfce5aa96cf58d1f3616de3cc0",
    "olist_order_reviews_dataset.csv": "0dff69f6fed33a13648020198ea94d7ae12afbdd4904186c6cd904e27a3e1ccd",
    "olist_orders_dataset.csv": "8df58ef3d2d7e9944010f7beecd9b75367f5588ec6e3c91cec19ae3345ef9ecf",
    "olist_products_dataset.csv": "3e6569628a17fbc75fd206ee357b59e20364b9afa90f5b6cd5b4d624c58aa9cc",
    "olist_sellers_dataset.csv": "1f643d2b950373b85735e7794b20986f528d7a000432e7c6f9bcbb44d0846a0e",
    "product_category_name_translation.csv": "9da093e114e517534d7a6903b253b0d24a582830b99ea9e8ef48a90b79d60967",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    failed = []
    for name, expected in FILES.items():
        target = RAW_DIR / name
        if target.exists() and sha256(target) == expected:
            print(f"ok        {name} (already downloaded)")
            continue
        print(f"download  {name} ...", flush=True)
        tmp = target.with_suffix(".part")
        urllib.request.urlretrieve(MIRROR + name, tmp)
        if sha256(tmp) != expected:
            tmp.unlink()
            failed.append(name)
            print(f"FAILED    {name}: checksum does not match, file discarded")
            continue
        tmp.replace(target)
        print(f"ok        {name}")
    if failed:
        print(f"\n{len(failed)} file(s) failed verification. Download them from Kaggle instead.")
        return 1
    print(f"\nAll {len(FILES)} files verified in {RAW_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
