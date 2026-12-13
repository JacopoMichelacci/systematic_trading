"""Hotfix 1.1.1: headlines are remembered for one session, not for ever."""

from team.finale import FinaleStrategy

HEADLINE = {"symbol": "NFLX", "headline": "Netflix misses expectations"}


def read(strategy, now):
    strategy.event("NEWS", "", HEADLINE, now)
    return strategy.news.get("NFLX")


def test_a_repeated_headline_counts_again_in_a_new_session():
    strategy = FinaleStrategy(frozenset({"NFLX"}))
    assert read(strategy, 1.0) == (1.0, "sell")
    strategy.new_session()
    assert read(strategy, 2.0) == (2.0, "sell")


def test_a_repeat_after_a_reconnect_is_still_ignored():
    strategy = FinaleStrategy(frozenset({"NFLX"}))
    read(strategy, 1.0)
    strategy.clear_feed()
    assert read(strategy, 2.0) is None
