"""Fetch tossups from QB Reader API or a local dump."""

import json
import time
from pathlib import Path

import requests

from qb_canon.config import API_BASE_URL, API_PAGE_SIZE, API_RATE_LIMIT, DATA_DIR, DIFFICULTIES


def _cache_path(category: str, subcategory: str | None, difficulties: list[int]) -> Path:
    diff_str = "_".join(str(d) for d in sorted(difficulties))
    label = subcategory or category
    safe_name = label.lower().replace(" ", "_")
    return DATA_DIR / f"{safe_name}_d{diff_str}.json"


def fetch_tossups(
    category: str,
    subcategory: str | None = None,
    difficulties: list[int] = DIFFICULTIES,
    use_cache: bool = True,
    progress_callback=None,
) -> list[dict]:
    """Fetch all tossups for a category/subcategory+difficulty from QB Reader API.

    Uses the raw API via requests to support all categories including Pop Culture.
    progress_callback(fetched, total) is called after each page if provided.
    """
    cache = _cache_path(category, subcategory, difficulties)

    if use_cache and cache.exists():
        with open(cache) as f:
            return json.load(f)

    all_tossups: list[dict] = []
    page = 1
    total_found = None
    min_interval = 1.0 / API_RATE_LIMIT

    while True:
        t0 = time.monotonic()

        params: dict = {
            "questionType": "tossup",
            "difficulties": ",".join(str(d) for d in difficulties),
            "maxReturnLength": API_PAGE_SIZE,
            "tossupPagination": page,
        }
        if subcategory:
            params["subcategories"] = subcategory
        else:
            params["categories"] = category

        resp = requests.get(f"{API_BASE_URL}/query", params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()

        tossup_data = data.get("tossups", {})
        if total_found is None:
            total_found = tossup_data.get("count", 0)

        questions = tossup_data.get("questionArray", [])
        if not questions:
            break

        for t in questions:
            all_tossups.append(
                {
                    "question_sanitized": t.get("question_sanitized", t.get("question", "")),
                    "answer": t.get("answer", ""),
                    "answer_sanitized": t.get("answer_sanitized", t.get("answer", "")),
                    "set": t.get("set", {}).get("name", "") if isinstance(t.get("set"), dict) else str(t.get("set", "")),
                    "number": t.get("number", 0),
                    "difficulty": t.get("difficulty", 0),
                    "subcategory": t.get("subcategory", ""),
                }
            )

        if progress_callback:
            progress_callback(len(all_tossups), total_found)

        page += 1

        elapsed = time.monotonic() - t0
        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)

    # Cache results
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(cache, "w") as f:
        json.dump(all_tossups, f)

    return all_tossups


def load_from_dump(
    dump_path: str,
    subcategory: str,
    difficulties: list[int] = DIFFICULTIES,
) -> list[dict]:
    """Stream-parse a QB Reader JSON dump, filtering by subcategory/difficulty."""
    import ijson

    results = []
    diff_set = set(difficulties)
    sub_lower = subcategory.lower()

    with open(dump_path, "rb") as f:
        for item in ijson.items(f, "tossups.item"):
            if (
                item.get("subcategory", "").lower() == sub_lower
                and item.get("difficulty") in diff_set
            ):
                results.append(
                    {
                        "question_sanitized": item.get(
                            "question_sanitized", item.get("question", "")
                        ),
                        "answer": item.get("answer", ""),
                        "answer_sanitized": item.get(
                            "answer_sanitized", item.get("answer", "")
                        ),
                        "set": item.get("set", {}).get("name", ""),
                        "number": item.get("number", 0),
                        "difficulty": item.get("difficulty", 0),
                        "subcategory": item.get("subcategory", ""),
                    }
                )

    cache = _cache_path("", subcategory, difficulties)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(cache, "w") as f:
        json.dump(results, f)

    return results
