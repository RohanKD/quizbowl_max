"""Generate markdown canon reports."""

from pathlib import Path

from qb_canon.config import REPORTS_DIR
from qb_canon.models import CanonEntry


def generate_report(
    subcategory: str,
    entries: list[CanonEntry],
    total_tossups: int,
    output_dir: Path = REPORTS_DIR,
) -> Path:
    """Generate a markdown report for a subcategory."""
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_name = subcategory.lower().replace(" ", "_")
    path = output_dir / f"{safe_name}_canon.md"

    lines: list[str] = []
    lines.append(f"# {subcategory} Canon\n")
    lines.append(f"**Tossups analyzed:** {total_tossups}  ")
    lines.append(f"**Distinct answerlines:** {len(entries)}\n")
    lines.append("---\n")

    for entry in entries:
        # Title with answer and appearance count
        display_answer = entry.answer_variants[0] if entry.answer_variants else entry.answer
        lines.append(f"## {display_answer} ({entry.total_appearances} tossups)\n")

        if len(entry.answer_variants) > 1:
            lines.append(
                f"*Also seen as: {', '.join(entry.answer_variants[1:])}*\n"
            )

        # Cluster table
        lines.append("| # | Freq | Position | Clue |")
        lines.append("|---|------|----------|------|")

        for i, cluster in enumerate(entry.clusters, 1):
            # Escape pipe characters in the clue text
            label = cluster.label.replace("|", "\\|")
            lines.append(
                f"| {i} | {cluster.frequency} | {cluster.position_label} | {label} |"
            )

        lines.append("")  # blank line

    content = "\n".join(lines)
    path.write_text(content)
    return path
