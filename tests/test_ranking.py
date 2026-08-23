from rental_eval.ranking import Judgment, RankingFactory, pairwise_agreement


def test_bradley_terry_recovers_top_five_and_ignores_abstentions():
    item_ids = ["a", "b", "c", "d", "e", "f"]
    judgments = []
    for winner_index, winner in enumerate(item_ids):
        for loser in item_ids[winner_index + 1 :]:
            judgments.append(Judgment(winner_id=winner, loser_id=loser, participant_id="p1"))
    judgments.append(Judgment(winner_id=None, loser_id=None, participant_id="p2"))

    result = RankingFactory.create("bradley_terry").rank(item_ids, judgments)

    assert [row.listing_id for row in result.rows[:5]] == ["a", "b", "c", "d", "e"]
    assert result.abstention_count == 1
    assert result.judgment_count == 15


def test_personal_ranking_uses_only_that_participants_choices():
    judgments = [
        Judgment(winner_id="a", loser_id="b", participant_id="alice"),
        Judgment(winner_id="b", loser_id="a", participant_id="bob"),
    ]
    ranker = RankingFactory.create("bradley_terry")

    alice = ranker.rank(["a", "b"], judgments, participant_id="alice")
    bob = ranker.rank(["a", "b"], judgments, participant_id="bob")

    assert alice.rows[0].listing_id == "a"
    assert bob.rows[0].listing_id == "b"


def test_clustered_bootstrap_is_reproducible_and_adds_intervals():
    judgments = [
        Judgment(winner_id="a", loser_id="b", participant_id="p1"),
        Judgment(winner_id="a", loser_id="b", participant_id="p2"),
        Judgment(winner_id="b", loser_id="a", participant_id="p3"),
    ]
    ranker = RankingFactory.create("bradley_terry")

    first = ranker.rank(["a", "b"], judgments, bootstrap_samples=20, seed=17)
    second = ranker.rank(["a", "b"], judgments, bootstrap_samples=20, seed=17)

    assert first == second
    assert all(row.ci_low is not None and row.ci_high is not None for row in first.rows)
    assert all(row.ci_low <= row.score <= row.ci_high for row in first.rows)


def test_pairwise_agreement_reports_majority_share_for_repeated_pairs():
    judgments = [
        Judgment(winner_id="a", loser_id="b", participant_id="p1"),
        Judgment(winner_id="a", loser_id="b", participant_id="p2"),
        Judgment(winner_id="b", loser_id="a", participant_id="p3"),
        Judgment(winner_id=None, loser_id=None, participant_id="p4"),
    ]

    assert pairwise_agreement(judgments) == 2 / 3
