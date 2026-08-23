from rental_eval.derivations import distance_miles


def test_distance_miles_is_zero_at_workplace_and_uses_geodesic_distance():
    assert distance_miles(32.7767, -96.7970, 32.7767, -96.7970) == 0.0
    assert distance_miles(33.7767, -96.7970, 32.7767, -96.7970) == 69.1

