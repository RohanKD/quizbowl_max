"""Configuration constants for qb_canon."""

from pathlib import Path

# Paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data" / "raw"
REPORTS_DIR = PROJECT_ROOT / "reports"
CANON_CACHE_DIR = PROJECT_ROOT / "data" / "canon"

# QB Reader API
DIFFICULTIES = [8, 9]  # 8 = nationals-level, 9 = hardest
API_RATE_LIMIT = 15  # requests per second (under 20 limit)
API_PAGE_SIZE = 25  # results per query page (API max)
API_BASE_URL = "https://www.qbreader.org/api"

# Answer normalization
FUZZY_MATCH_THRESHOLD = 85  # rapidfuzz token_sort_ratio

# Clustering
EMBEDDING_MODEL = "all-MiniLM-L6-v2"
CLUSTER_DISTANCE_THRESHOLD = 0.78  # cosine distance for agglomerative clustering

# Clue position labels
POSITION_LABELS = {
    "EARLY": (0.0, 0.33),
    "MID": (0.33, 0.66),
    "GIVEAWAY": (0.66, 1.0),
}

# Full QB Reader category hierarchy
# Maps category → list of subcategories (API-filterable)
CATEGORY_HIERARCHY: dict[str, list[str]] = {
    "Literature": [
        "American Literature",
        "British Literature",
        "Classical Literature",
        "European Literature",
        "World Literature",
        "Other Literature",
    ],
    "History": [
        "American History",
        "Ancient History",
        "European History",
        "World History",
        "Other History",
    ],
    "Science": [
        "Biology",
        "Chemistry",
        "Physics",
        "Other Science",
    ],
    "Fine Arts": [
        "Visual Fine Arts",
        "Auditory Fine Arts",
        "Other Fine Arts",
    ],
    "Religion": [],
    "Mythology": [],
    "Philosophy": [],
    "Social Science": [],
    "Current Events": [],
    "Geography": [],
    "Other Academic": [],
    "Pop Culture": [
        "Movies",
        "Music",
        "Sports",
        "Television",
        "Video Games",
        "Other Pop Culture",
    ],
}

# Flat list of all subcategories for the CLI
SUBCATEGORIES = [
    sub for subs in CATEGORY_HIERARCHY.values() for sub in subs
]

# All categories
CATEGORIES = list(CATEGORY_HIERARCHY.keys())
