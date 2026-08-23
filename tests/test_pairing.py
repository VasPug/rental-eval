from collections import Counter

from rental_eval.pairing import PairSelectionFactory


def test_balanced_selector_is_deterministic_connected_and_orientation_balanced():
    selector = PairSelectionFactory.create("balanced")
    first = selector.select(["a", "b", "c", "d", "e"], count=8, seed=11)
    second = selector.select(["e", "d", "c", "b", "a"], count=8, seed=11)

    assert first == second
    assert len({frozenset((pair.left_listing_id, pair.right_listing_id)) for pair in first}) == 8
    seen = {value for pair in first for value in (pair.left_listing_id, pair.right_listing_id)}
    assert seen == {"a", "b", "c", "d", "e"}
    left_counts = Counter(pair.left_listing_id for pair in first)
    right_counts = Counter(pair.right_listing_id for pair in first)
    assert max(abs(left_counts[item] - right_counts[item]) for item in seen) <= 2


def test_balanced_selector_rejects_more_than_unique_pairs():
    selector = PairSelectionFactory.create("balanced")
    try:
        selector.select(["a", "b", "c"], count=4, seed=1)
    except ValueError as exc:
        assert "unique pairs" in str(exc).lower()
    else:
        raise AssertionError("Expected comparison-count validation")


def test_balanced_selector_keeps_listing_exposure_near_regular():
    pairs = PairSelectionFactory.create("balanced").select(
        [str(index) for index in range(20)], count=40, seed=42
    )
    exposure = Counter(
        listing_id
        for pair in pairs
        for listing_id in (pair.left_listing_id, pair.right_listing_id)
    )

    assert max(exposure.values()) - min(exposure.values()) <= 1
