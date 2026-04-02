"""Interactive CLI quiz mode for drilling canonical clues."""

import json
import random

from rapidfuzz import fuzz
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from qb_canon.config import DATA_DIR, DIFFICULTIES
from qb_canon.models import CanonEntry

console = Console()


def _load_canon(subcategory: str) -> list[CanonEntry]:
    """Load canon entries by re-running parse+cluster on cached data."""
    from qb_canon.cluster import build_canon
    from qb_canon.parse import group_clues_by_answer, split_clues

    diff_str = "_".join(str(d) for d in sorted(DIFFICULTIES))
    safe_name = subcategory.lower().replace(" ", "_")
    cache = DATA_DIR / f"{safe_name}_d{diff_str}.json"

    if not cache.exists():
        console.print(
            f"[red]No cached data for {subcategory}. Run `qb-canon run -s {subcategory}` first.[/red]"
        )
        raise SystemExit(1)

    with open(cache) as f:
        tossups = json.load(f)

    all_clues = []
    for t in tossups:
        all_clues.extend(split_clues(t))

    grouped = group_clues_by_answer(all_clues)
    return build_canon(grouped)


def _check_answer(guess: str, entry: CanonEntry) -> bool:
    """Check if a guess matches the answer using fuzzy matching."""
    guess_lower = guess.strip().lower()

    # Check against normalized answer
    if fuzz.token_sort_ratio(guess_lower, entry.answer) >= 80:
        return True

    # Check against all variants
    for variant in entry.answer_variants:
        if fuzz.token_sort_ratio(guess_lower, variant.lower()) >= 80:
            return True

    return False


def run_quiz(subcategory: str, num_questions: int = 20, min_freq: int = 2):
    """Run an interactive quiz session."""
    console.print(f"\n[bold]Loading {subcategory} canon...[/bold]\n")
    entries = _load_canon(subcategory)

    # Filter to entries with clusters above min frequency
    quiz_pool = []
    for entry in entries:
        for cluster in entry.clusters:
            if cluster.frequency >= min_freq:
                quiz_pool.append((entry, cluster))

    if not quiz_pool:
        console.print("[red]No clue clusters meet the minimum frequency threshold.[/red]")
        return

    random.shuffle(quiz_pool)
    quiz_pool = quiz_pool[:num_questions]

    correct = 0
    total = 0
    missed: list[tuple[str, str]] = []  # (clue, answer)

    console.print(
        Panel(
            f"[bold]{subcategory} Canon Quiz[/bold]\n"
            f"{len(quiz_pool)} questions | min frequency: {min_freq}\n"
            "Type your answer, or 'q' to quit.",
            style="blue",
        )
    )

    for i, (entry, cluster) in enumerate(quiz_pool, 1):
        # Pick a random clue from the cluster
        clue = random.choice(cluster.clues)

        console.print(f"\n[dim]Question {i}/{len(quiz_pool)}[/dim]")
        console.print(
            f"[bold]{cluster.position_label}[/bold] clue "
            f"(appears in {cluster.frequency} tossups):\n"
        )
        console.print(f"  [italic]{clue.text}[/italic]\n")

        try:
            guess = console.input("[bold]Answer: [/bold]")
        except (EOFError, KeyboardInterrupt):
            console.print("\n")
            break

        if guess.strip().lower() == "q":
            break

        total += 1

        if _check_answer(guess, entry):
            correct += 1
            console.print("[green]Correct![/green]", end=" ")
        else:
            display = entry.answer_variants[0] if entry.answer_variants else entry.answer
            console.print(f"[red]Incorrect.[/red] Answer: [bold]{display}[/bold]", end=" ")
            missed.append((clue.text, display))

        # Show other top clues for this answer
        other_clusters = [c for c in entry.clusters if c is not cluster][:3]
        if other_clusters:
            console.print("[dim]Other common clues for this answer:[/dim]")
            for oc in other_clusters:
                console.print(f"  [dim]- ({oc.position_label}, {oc.frequency}x) {oc.label}[/dim]")

    # Session summary
    if total > 0:
        pct = correct / total * 100
        console.print(
            Panel(
                f"[bold]Session Results[/bold]\n"
                f"Score: {correct}/{total} ({pct:.0f}%)",
                style="green" if pct >= 70 else "yellow" if pct >= 50 else "red",
            )
        )

        if missed:
            table = Table(title="Missed Answers", show_lines=True)
            table.add_column("Clue", style="italic", max_width=60)
            table.add_column("Answer", style="bold")
            for clue_text, answer in missed:
                table.add_row(clue_text, answer)
            console.print(table)
