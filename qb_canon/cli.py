"""CLI interface for qb_canon."""

import click
from rich.console import Console

from qb_canon.config import CATEGORIES, DIFFICULTIES, SUBCATEGORIES

console = Console()

ALL_CHOICES = CATEGORIES + SUBCATEGORIES


@click.group()
def cli():
    """Quizbowl Canon Study Tool."""
    pass


@cli.command()
@click.option(
    "-s",
    "--subject",
    required=True,
    type=click.Choice(ALL_CHOICES, case_sensitive=False),
    help="Category or subcategory to analyze.",
)
@click.option(
    "-d",
    "--difficulties",
    default=",".join(str(d) for d in DIFFICULTIES),
    help="Comma-separated difficulty levels (default: 8,9).",
)
@click.option(
    "--from-dump",
    type=click.Path(exists=True),
    default=None,
    help="Path to a QB Reader JSON dump file.",
)
@click.option(
    "--no-cache",
    is_flag=True,
    help="Skip cached API responses.",
)
def run(subject: str, difficulties: str, from_dump: str | None, no_cache: bool):
    """Run the full pipeline: fetch → parse → cluster → report."""
    from qb_canon.cluster import build_canon
    from qb_canon.ingest import fetch_tossups, load_from_dump
    from qb_canon.parse import group_clues_by_answer, split_clues
    from qb_canon.report import generate_report

    diff_list = [int(d.strip()) for d in difficulties.split(",")]

    # Determine if subject is a category or subcategory
    if subject in CATEGORIES:
        category, subcategory = subject, None
    else:
        category = None
        for cat, subs in __import__("qb_canon.config", fromlist=["CATEGORY_HIERARCHY"]).CATEGORY_HIERARCHY.items():
            if subject in subs:
                category = cat
                break
        subcategory = subject

    # 1. Fetch
    if from_dump:
        console.print(f"Loading from dump: {from_dump}")
        tossups = load_from_dump(from_dump, subcategory or subject, diff_list)
    else:
        tossups = fetch_tossups(category, subcategory, diff_list, use_cache=not no_cache)

    console.print(f"Fetched [bold]{len(tossups)}[/bold] tossups for {subject}")

    if not tossups:
        console.print("[red]No tossups found. Check subject and difficulties.[/red]")
        return

    # 2. Parse
    all_clues = []
    for t in tossups:
        all_clues.extend(split_clues(t))

    console.print(f"Extracted [bold]{len(all_clues)}[/bold] clues")

    # 3. Group by answer
    grouped = group_clues_by_answer(all_clues)
    console.print(f"Found [bold]{len(grouped)}[/bold] distinct answerlines")

    # 4. Cluster
    entries = build_canon(grouped)

    # 5. Report
    path = generate_report(subject, entries, len(tossups))
    console.print(f"\nReport written to [green]{path}[/green]")


@cli.command()
@click.option(
    "-s",
    "--subject",
    required=True,
    type=click.Choice(ALL_CHOICES, case_sensitive=False),
    help="Category or subcategory to quiz on.",
)
@click.option(
    "-n",
    "--num-questions",
    default=20,
    help="Number of questions per session (default: 20).",
)
@click.option(
    "--min-freq",
    default=2,
    help="Minimum cluster frequency to include (default: 2).",
)
def quiz(subject: str, num_questions: int, min_freq: int):
    """Interactive quiz mode — drill canonical clues."""
    from qb_canon.quiz import run_quiz

    run_quiz(subject, num_questions, min_freq)
