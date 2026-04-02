"""Pydantic data models."""

from pydantic import BaseModel


class Clue(BaseModel):
    """A single clue sentence extracted from a tossup."""

    text: str
    position: float  # 0.0 (earliest/hardest) to 1.0 (latest/giveaway)
    source_question_id: str  # unique ID to track distinct source tossups
    answer_raw: str  # original answerline


class ClueCluster(BaseModel):
    """A group of semantically similar clues for the same answer."""

    label: str  # representative clue text
    clues: list[Clue]
    frequency: int  # number of distinct source questions
    avg_position: float  # average clue position (lower = harder)

    @property
    def position_label(self) -> str:
        if self.avg_position < 0.33:
            return "EARLY"
        elif self.avg_position < 0.66:
            return "MID"
        return "GIVEAWAY"


class CanonEntry(BaseModel):
    """All canonical clue clusters for a single answerline."""

    answer: str  # normalized answer
    answer_variants: list[str]  # all raw answerline forms seen
    total_appearances: int  # total tossups featuring this answer
    clusters: list[ClueCluster]
