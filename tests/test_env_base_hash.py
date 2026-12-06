# Copyright Sierra

from tau_bench.envs.base import consistent_hash, to_hashable


def data_hash(data):
    return consistent_hash(to_hashable(data))


def test_integral_float_hashes_like_int():
    gold = {"payment_history": [{"payment_id": "credit_card_1", "amount": 250}]}
    agent = {"payment_history": [{"payment_id": "credit_card_1", "amount": 250.0}]}
    assert gold == agent
    assert data_hash(gold) == data_hash(agent)


def test_integral_float_in_nested_structures():
    assert data_hash({"a": [1, 2.0, {"b": 3.0}]}) == data_hash(
        {"a": [1, 2, {"b": 3}]}
    )
    assert data_hash({250.0}) == data_hash({250})


def test_distinct_values_still_hash_differently():
    assert data_hash({"amount": 250}) != data_hash({"amount": 251})
    assert data_hash({"amount": 250}) != data_hash({"amount": 250.5})
    assert data_hash({"amount": 250.5}) == data_hash({"amount": 250.50})
    assert data_hash({"amount": 250}) != data_hash({"amount": "250"})
