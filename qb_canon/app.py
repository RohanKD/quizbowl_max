"""Streamlit web GUI for the Quizbowl Canon Study Tool."""

import sys
from pathlib import Path

# Ensure project root is on sys.path (needed for Streamlit Cloud)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import random

import streamlit as st
from rapidfuzz import fuzz

from qb_canon.config import CATEGORY_HIERARCHY, DIFFICULTIES
from qb_canon.models import CanonEntry, ClueCluster

st.set_page_config(page_title="QB Canon", page_icon="🧠", layout="wide")

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
st.sidebar.title("QB Canon")

category = st.sidebar.selectbox("Category", list(CATEGORY_HIERARCHY.keys()))
subcategories = CATEGORY_HIERARCHY[category]
if subcategories:
    subcategory = st.sidebar.selectbox(
        "Subcategory", ["All " + category] + subcategories
    )
    if subcategory.startswith("All "):
        subcategory = None  # query at category level
else:
    subcategory = None

difficulties = st.sidebar.multiselect(
    "Difficulties", list(range(1, 11)), default=DIFFICULTIES
)
page = st.sidebar.radio("Page", ["Canon Browser", "Quiz"])

display_label = subcategory or category


# ---------------------------------------------------------------------------
# Load canon data
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner="Loading canon data...")
def load_canon(
    cat: str, sub: str | None, diffs: tuple[int, ...]
) -> tuple[list[dict], int] | None:
    from qb_canon.cluster import load_or_build_canon

    try:
        entries, total = load_or_build_canon(cat, sub, list(diffs))
        return [e.model_dump() for e in entries], total
    except FileNotFoundError:
        return None


# ---------------------------------------------------------------------------
# Fetch & Build
# ---------------------------------------------------------------------------
if st.sidebar.button("Fetch & Build", type="primary", use_container_width=True):
    from qb_canon.cluster import build_canon
    from qb_canon.ingest import fetch_tossups
    from qb_canon.parse import group_clues_by_answer, split_clues

    with st.sidebar.status("Running pipeline...", expanded=True) as status:
        st.write(f"Fetching {display_label} tossups...")
        tossups = fetch_tossups(
            category, subcategory, difficulties, use_cache=False
        )
        st.write(f"Fetched {len(tossups)} tossups")

        if tossups:
            st.write("Splitting clues & normalizing answers...")
            all_clues = []
            for t in tossups:
                all_clues.extend(split_clues(t))
            st.write(f"Extracted {len(all_clues)} clues")

            st.write("Grouping by answer...")
            grouped = group_clues_by_answer(all_clues)
            st.write(f"Found {len(grouped)} distinct answerlines")

            st.write("Clustering (this may take a minute)...")
            entries = build_canon(grouped)

            import pickle

            from qb_canon.config import CANON_CACHE_DIR

            CANON_CACHE_DIR.mkdir(parents=True, exist_ok=True)
            diff_str = "_".join(str(d) for d in sorted(difficulties))
            safe = (subcategory or category).lower().replace(" ", "_")
            cache_path = CANON_CACHE_DIR / f"{safe}_d{diff_str}.pkl"
            with open(cache_path, "wb") as f:
                pickle.dump({"entries": entries, "total_tossups": len(tossups)}, f)

            status.update(label="Done!", state="complete")
        else:
            status.update(label="No tossups found", state="error")

    load_canon.clear()
    st.rerun()


data = load_canon(category, subcategory, tuple(sorted(difficulties)))

# ---------------------------------------------------------------------------
# Canon Browser
# ---------------------------------------------------------------------------
if page == "Canon Browser":
    st.title(f"{display_label} Canon")

    if data is None:
        st.warning(
            f"No data for {display_label}. Click **Fetch & Build** in the sidebar."
        )
        st.stop()

    entries_raw, total_tossups = data
    entries = [CanonEntry.model_validate(e) for e in entries_raw]

    col1, col2 = st.columns(2)
    col1.metric("Tossups Analyzed", total_tossups)
    col2.metric("Distinct Answerlines", len(entries))

    search = st.text_input(
        "Search answerlines", placeholder="e.g. Grignard, polymer, SN2..."
    )

    max_appearances = max(e.total_appearances for e in entries)
    min_appearances = st.slider(
        "Minimum tossup appearances", 1, max_appearances, min(2, max_appearances)
    )

    filtered = entries
    if search:
        q = search.lower()
        filtered = [
            e
            for e in filtered
            if q in e.answer or any(q in v.lower() for v in e.answer_variants)
        ]
    filtered = [e for e in filtered if e.total_appearances >= min_appearances]

    st.caption(f"Showing {len(filtered)} of {len(entries)} answerlines")

    for entry in filtered:
        display = entry.answer_variants[0] if entry.answer_variants else entry.answer
        with st.expander(f"**{display}** — {entry.total_appearances} tossups"):
            if len(entry.answer_variants) > 1:
                st.caption(f"Also seen as: {', '.join(entry.answer_variants[1:])}")

            for cluster in entry.clusters:
                pos_color = {"EARLY": "🔴", "MID": "🟡", "GIVEAWAY": "🟢"}[
                    cluster.position_label
                ]
                st.markdown(
                    f"{pos_color} **{cluster.position_label}** · "
                    f"{cluster.frequency}x · {cluster.label}"
                )

# ---------------------------------------------------------------------------
# Quiz
# ---------------------------------------------------------------------------
elif page == "Quiz":
    st.title(f"{display_label} Quiz")

    if data is None:
        st.warning(
            f"No data for {display_label}. Click **Fetch & Build** in the sidebar."
        )
        st.stop()

    entries_raw, total_tossups = data
    entries = [CanonEntry.model_validate(e) for e in entries_raw]

    col1, col2 = st.columns(2)
    num_q = col1.number_input("Questions", 5, 50, 20)
    min_freq = col2.number_input("Min cluster frequency", 1, 20, 2)

    # Session state defaults
    for key, default in [
        ("quiz_active", False),
        ("quiz_pool", []),
        ("quiz_idx", 0),
        ("quiz_score", 0),
        ("quiz_total", 0),
        ("quiz_missed", []),
        ("quiz_answered", False),
        ("quiz_last_correct", None),
        ("quiz_key", None),
    ]:
        if key not in st.session_state:
            st.session_state[key] = default

    quiz_key = f"{category}|{subcategory}|{tuple(sorted(difficulties))}"

    def start_quiz():
        pool = []
        for entry in entries:
            for cluster in entry.clusters:
                if cluster.frequency >= min_freq:
                    pool.append((entry.model_dump(), cluster.model_dump()))
        random.shuffle(pool)
        st.session_state.quiz_pool = pool[:num_q]
        st.session_state.quiz_idx = 0
        st.session_state.quiz_score = 0
        st.session_state.quiz_total = 0
        st.session_state.quiz_missed = []
        st.session_state.quiz_active = True
        st.session_state.quiz_answered = False
        st.session_state.quiz_last_correct = None
        st.session_state.quiz_key = quiz_key

    if st.button(
        "Start Quiz" if not st.session_state.quiz_active else "Restart Quiz",
        type="primary",
    ):
        start_quiz()
        st.rerun()

    if st.session_state.quiz_active and st.session_state.quiz_key != quiz_key:
        st.session_state.quiz_active = False

    if not st.session_state.quiz_active:
        st.info("Configure settings above and click **Start Quiz**.")
        st.stop()

    pool = st.session_state.quiz_pool
    idx = st.session_state.quiz_idx

    # Quiz complete
    if idx >= len(pool):
        total = st.session_state.quiz_total
        score = st.session_state.quiz_score
        pct = (score / total * 100) if total > 0 else 0

        if pct >= 70:
            st.success(f"**Score: {score}/{total} ({pct:.0f}%)**")
        elif pct >= 50:
            st.warning(f"**Score: {score}/{total} ({pct:.0f}%)**")
        else:
            st.error(f"**Score: {score}/{total} ({pct:.0f}%)**")

        if st.session_state.quiz_missed:
            st.subheader("Missed Answers")
            for clue_text, answer in st.session_state.quiz_missed:
                st.markdown(f"- *{clue_text}* → **{answer}**")
        st.stop()

    entry_raw, cluster_raw = pool[idx]
    entry = CanonEntry.model_validate(entry_raw)
    cluster = ClueCluster.model_validate(cluster_raw)

    rng = random.Random(idx + hash(quiz_key))
    clue = rng.choice(cluster.clues)

    pos_color = {"EARLY": "🔴", "MID": "🟡", "GIVEAWAY": "🟢"}[
        cluster.position_label
    ]

    st.progress(idx / len(pool))
    st.caption(
        f"Question {idx + 1}/{len(pool)} · "
        f"Score: {st.session_state.quiz_score}/{st.session_state.quiz_total}"
    )

    st.markdown(
        f"### {pos_color} {cluster.position_label} clue "
        f"({cluster.frequency} tossups)"
    )
    st.markdown(f"> *{clue.text}*")

    if not st.session_state.quiz_answered:
        with st.form("answer_form", clear_on_submit=False):
            guess = st.text_input("Your answer", key=f"guess_{idx}")
            submitted = st.form_submit_button("Submit", type="primary")

            if submitted and guess.strip():
                guess_lower = guess.strip().lower()
                is_correct = fuzz.token_sort_ratio(guess_lower, entry.answer) >= 80
                if not is_correct:
                    for variant in entry.answer_variants:
                        if fuzz.token_sort_ratio(guess_lower, variant.lower()) >= 80:
                            is_correct = True
                            break

                st.session_state.quiz_answered = True
                st.session_state.quiz_last_correct = is_correct
                st.session_state.quiz_total += 1
                if is_correct:
                    st.session_state.quiz_score += 1
                else:
                    display_ans = (
                        entry.answer_variants[0]
                        if entry.answer_variants
                        else entry.answer
                    )
                    st.session_state.quiz_missed.append((clue.text, display_ans))
                st.rerun()

    if st.session_state.quiz_answered:
        display_ans = (
            entry.answer_variants[0] if entry.answer_variants else entry.answer
        )

        if st.session_state.quiz_last_correct:
            st.success(f"Correct! **{display_ans}**")
        else:
            st.error(f"Incorrect. The answer is **{display_ans}**")

        other = [c for c in entry.clusters if c.label != cluster.label][:3]
        if other:
            st.markdown("**Other common clues for this answer:**")
            for oc in other:
                oc_color = {"EARLY": "🔴", "MID": "🟡", "GIVEAWAY": "🟢"}[
                    oc.position_label
                ]
                st.markdown(
                    f"- {oc_color} {oc.position_label} · {oc.frequency}x · {oc.label}"
                )

        if st.button("Next Question →", type="primary"):
            st.session_state.quiz_idx += 1
            st.session_state.quiz_answered = False
            st.session_state.quiz_last_correct = None
            st.rerun()
