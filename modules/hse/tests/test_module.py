"""The Health, safety and environment module follows the contract (no database needed)."""

from modules._platform import testing


def test_follows_the_contract() -> None:
    testing.check_module("hse")
