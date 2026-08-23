from __future__ import annotations

import itertools
import random
from abc import ABC, abstractmethod
from typing import List, Sequence, Tuple

from .models import PairAssignment


class PairSelector(ABC):
    @abstractmethod
    def select(self, listing_ids: Sequence[str], count: int, seed: int) -> List[PairAssignment]:
        raise NotImplementedError


class BalancedPairSelector(PairSelector):
    def select(self, listing_ids: Sequence[str], count: int, seed: int) -> List[PairAssignment]:
        ids = sorted(set(listing_ids))
        possible = len(ids) * (len(ids) - 1) // 2
        if len(ids) < 2:
            raise ValueError("At least two listings are required")
        if count > possible:
            raise ValueError(f"Requested {count} comparisons but only {possible} unique pairs exist")

        rng = random.Random(seed)
        visit_order = list(ids)
        rng.shuffle(visit_order)
        edges: List[Tuple[str, str]] = []
        for index in range(len(visit_order) - 1):
            edges.append(tuple(sorted((visit_order[index], visit_order[index + 1]))))

        degree = {identifier: 0 for identifier in ids}
        for first, second in edges:
            degree[first] += 1
            degree[second] += 1
        remaining = [pair for pair in itertools.combinations(ids, 2) if pair not in edges]
        tie_breaker = {pair: rng.random() for pair in remaining}
        chosen = list(edges)
        while len(chosen) < count:
            best = min(
                remaining,
                key=lambda pair: (
                    max(degree[pair[0]], degree[pair[1]]),
                    degree[pair[0]] + degree[pair[1]],
                    tie_breaker[pair],
                ),
            )
            remaining.remove(best)
            chosen.append(best)
            degree[best[0]] += 1
            degree[best[1]] += 1

        side_balance = {identifier: 0 for identifier in ids}
        assignments: List[PairAssignment] = []
        for sequence, (first, second) in enumerate(chosen):
            normal_cost = abs(side_balance[first] + 1) + abs(side_balance[second] - 1)
            swapped_cost = abs(side_balance[first] - 1) + abs(side_balance[second] + 1)
            if swapped_cost < normal_cost or (swapped_cost == normal_cost and rng.random() < 0.5):
                left, right = second, first
            else:
                left, right = first, second
            side_balance[left] += 1
            side_balance[right] -= 1
            assignments.append(
                PairAssignment(sequence=sequence, left_listing_id=left, right_listing_id=right)
            )
        return assignments


class PairSelectionFactory:
    @staticmethod
    def create(name: str) -> PairSelector:
        if name.casefold() == "balanced":
            return BalancedPairSelector()
        raise ValueError(f"Unknown pair-selection strategy: {name}")
