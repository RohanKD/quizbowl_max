"""Semantic clue clustering using sentence-transformers + agglomerative clustering."""

import json
import pickle

import numpy as np
from rich.progress import Progress, SpinnerColumn, TextColumn
from sentence_transformers import SentenceTransformer
from sklearn.cluster import AgglomerativeClustering

from qb_canon.config import (
    CANON_CACHE_DIR,
    CLUSTER_DISTANCE_THRESHOLD,
    DATA_DIR,
    DIFFICULTIES,
    EMBEDDING_MODEL,
)
from qb_canon.models import CanonEntry, Clue, ClueCluster
from qb_canon.parse import get_answer_variants, group_clues_by_answer, split_clues

_model = None


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(EMBEDDING_MODEL)
    return _model


def _cluster_clues(clues: list[Clue]) -> list[ClueCluster]:
    """Cluster a list of clues (all for the same answer) by semantic similarity."""
    if len(clues) <= 1:
        if clues:
            return [
                ClueCluster(
                    label=clues[0].text,
                    clues=clues,
                    frequency=1,
                    avg_position=clues[0].position,
                )
            ]
        return []

    model = _get_model()
    texts = [c.text for c in clues]
    embeddings = model.encode(texts, show_progress_bar=False, normalize_embeddings=True)

    # Agglomerative clustering with cosine distance
    # With normalized embeddings, cosine distance = 1 - dot product
    clustering = AgglomerativeClustering(
        n_clusters=None,
        distance_threshold=CLUSTER_DISTANCE_THRESHOLD,
        metric="cosine",
        linkage="average",
    )
    labels = clustering.fit_predict(embeddings)

    # Group clues by cluster label
    cluster_groups: dict[int, list[Clue]] = {}
    for clue, label in zip(clues, labels):
        cluster_groups.setdefault(label, []).append(clue)

    results = []
    for group in cluster_groups.values():
        # Pick the most common-position clue as the representative label
        distinct_sources = len({c.source_question_id for c in group})
        avg_pos = np.mean([c.position for c in group])

        # Pick the shortest clue as the representative
        representative = min(group, key=lambda c: len(c.text))

        results.append(
            ClueCluster(
                label=representative.text,
                clues=group,
                frequency=distinct_sources,
                avg_position=float(avg_pos),
            )
        )

    # Sort by frequency descending
    results.sort(key=lambda c: -c.frequency)
    return results


def build_canon(
    grouped_clues: dict[str, list[Clue]],
) -> list[CanonEntry]:
    """Build canon entries from answer-grouped clues."""
    entries = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
    ) as progress:
        task = progress.add_task(
            "Clustering clues...", total=len(grouped_clues)
        )

        for answer, clues in grouped_clues.items():
            clusters = _cluster_clues(clues)
            total = len({c.source_question_id for c in clues})
            variants = get_answer_variants(clues)

            entries.append(
                CanonEntry(
                    answer=answer,
                    answer_variants=variants,
                    total_appearances=total,
                    clusters=clusters,
                )
            )
            progress.advance(task)

    # Sort by total appearances descending
    entries.sort(key=lambda e: -e.total_appearances)
    return entries


def _cache_label(category: str, subcategory: str | None) -> str:
    label = subcategory or category
    return label.lower().replace(" ", "_")


def _canon_cache_path(category: str, subcategory: str | None, difficulties: list[int]):
    diff_str = "_".join(str(d) for d in sorted(difficulties))
    safe_name = _cache_label(category, subcategory)
    return CANON_CACHE_DIR / f"{safe_name}_d{diff_str}.pkl"


def load_or_build_canon(
    category: str,
    subcategory: str | None = None,
    difficulties: list[int] = DIFFICULTIES,
    force_rebuild: bool = False,
) -> tuple[list[CanonEntry], int]:
    """Load canon from pickle cache, or build from raw tossup cache.

    Returns (entries, total_tossups).
    """
    cache = _canon_cache_path(category, subcategory, difficulties)

    if not force_rebuild and cache.exists():
        with open(cache, "rb") as f:
            data = pickle.load(f)
        return data["entries"], data["total_tossups"]

    # Need raw tossup data
    diff_str = "_".join(str(d) for d in sorted(difficulties))
    safe_name = _cache_label(category, subcategory)
    raw_cache = DATA_DIR / f"{safe_name}_d{diff_str}.json"

    if not raw_cache.exists():
        raise FileNotFoundError(
            f"No cached data for {subcategory or category}. Run the pipeline first."
        )

    with open(raw_cache) as f:
        tossups = json.load(f)

    all_clues = []
    for t in tossups:
        all_clues.extend(split_clues(t))

    grouped = group_clues_by_answer(all_clues)
    entries = build_canon(grouped)

    # Save to pickle cache
    CANON_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with open(cache, "wb") as f:
        pickle.dump({"entries": entries, "total_tossups": len(tossups)}, f)

    return entries, len(tossups)
