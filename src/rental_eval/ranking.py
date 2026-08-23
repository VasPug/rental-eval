from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from pydantic import BaseModel
from scipy.optimize import minimize


@dataclass(frozen=True)
class Judgment:
    winner_id: Optional[str]
    loser_id: Optional[str]
    participant_id: str


class RankingRow(BaseModel):
    listing_id: str
    rank: int
    score: float
    ci_low: Optional[float] = None
    ci_high: Optional[float] = None


class RankingResult(BaseModel):
    rows: List[RankingRow]
    judgment_count: int
    abstention_count: int


class RankingAggregator(ABC):
    @abstractmethod
    def rank(
        self,
        listing_ids: Sequence[str],
        judgments: Sequence[Judgment],
        participant_id: Optional[str] = None,
        bootstrap_samples: int = 0,
        seed: int = 42,
    ) -> RankingResult:
        raise NotImplementedError


class BradleyTerryAggregator(RankingAggregator):
    def rank(
        self,
        listing_ids: Sequence[str],
        judgments: Sequence[Judgment],
        participant_id: Optional[str] = None,
        bootstrap_samples: int = 0,
        seed: int = 42,
    ) -> RankingResult:
        ids = sorted(set(listing_ids))
        index = {identifier: position for position, identifier in enumerate(ids)}
        scoped = [row for row in judgments if participant_id is None or row.participant_id == participant_id]
        decisive = [
            row
            for row in scoped
            if row.winner_id in index and row.loser_id in index and row.winner_id != row.loser_id
        ]
        abstentions = len(scoped) - len(decisive)

        fitted = self._fit(ids, decisive)
        intervals = {}
        participant_ids = sorted({row.participant_id for row in scoped})
        if bootstrap_samples > 0 and participant_id is None and participant_ids:
            rng = np.random.default_rng(seed)
            grouped = {
                identifier: [row for row in scoped if row.participant_id == identifier]
                for identifier in participant_ids
            }
            samples = []
            for _ in range(bootstrap_samples):
                selected = rng.choice(participant_ids, size=len(participant_ids), replace=True)
                sample_rows = [row for identifier in selected for row in grouped[str(identifier)]]
                sample_decisive = [
                    row
                    for row in sample_rows
                    if row.winner_id in index
                    and row.loser_id in index
                    and row.winner_id != row.loser_id
                ]
                samples.append(self._fit(ids, sample_decisive))
            matrix = np.asarray(samples)
            for position, identifier in enumerate(ids):
                low, high = np.quantile(matrix[:, position], [0.025, 0.975])
                intervals[identifier] = (float(low), float(high))
        ordered = sorted(zip(ids, fitted), key=lambda item: (-item[1], item[0]))
        rows = [
            RankingRow(
                listing_id=identifier,
                rank=rank,
                score=round(float(score), 6),
                ci_low=(round(intervals[identifier][0], 6) if identifier in intervals else None),
                ci_high=(round(intervals[identifier][1], 6) if identifier in intervals else None),
            )
            for rank, (identifier, score) in enumerate(ordered, start=1)
        ]
        return RankingResult(
            rows=rows,
            judgment_count=len(decisive),
            abstention_count=abstentions,
        )

    @staticmethod
    def _fit(ids: Sequence[str], judgments: Sequence[Judgment]) -> np.ndarray:
        index = {identifier: position for position, identifier in enumerate(ids)}

        def objective(scores: np.ndarray) -> float:
            loss = 0.01 * float(np.dot(scores, scores))
            for row in judgments:
                difference = scores[index[row.winner_id]] - scores[index[row.loser_id]]
                loss += float(np.logaddexp(0.0, -difference))
            return loss

        result = minimize(objective, np.zeros(len(ids)), method="BFGS")
        if not result.success:
            raise RuntimeError(f"Bradley-Terry optimization failed: {result.message}")
        fitted = result.x
        fitted -= np.mean(fitted)
        return fitted


class RankingFactory:
    @staticmethod
    def create(name: str) -> RankingAggregator:
        if name.casefold() == "bradley_terry":
            return BradleyTerryAggregator()
        raise ValueError(f"Unknown ranking strategy: {name}")


def pairwise_agreement(judgments: Sequence[Judgment]) -> Optional[float]:
    """Return the weighted majority share for pairs judged by multiple people."""
    grouped: Dict[Tuple[str, str], Counter] = {}
    for row in judgments:
        if row.winner_id is None or row.loser_id is None:
            continue
        pair = tuple(sorted((row.winner_id, row.loser_id)))
        grouped.setdefault(pair, Counter())[row.winner_id] += 1
    repeated = [counts for counts in grouped.values() if sum(counts.values()) > 1]
    if not repeated:
        return None
    majority = sum(max(counts.values()) for counts in repeated)
    total = sum(sum(counts.values()) for counts in repeated)
    return majority / total
