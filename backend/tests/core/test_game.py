"""Payouts, colours and VIP levels match game.js exactly; provably fair results check out."""

import hashlib
import hmac
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pytest

from app.schemas.settings import GameSettings
from app.services import fairness
from app.services.game import InvalidSelection, Multipliers, colors_of, parse_selection, payout_for, vip_of

REF = json.loads((Path(__file__).parent / "fixtures" / "game_js_payouts.json").read_text(encoding="utf-8"))
DEFAULTS = GameSettings()
MULT = Multipliers.from_settings(DEFAULTS)


@pytest.mark.parametrize("case", REF["payouts"], ids=lambda c: f"{c['selection']}-{c['result']}-{c['amount']}")
def test_payout_matches_game_js(case):
    pick = parse_selection(case["selection"])
    got = payout_for(pick, Decimal(str(case["amount"])), case["result"], DEFAULTS.fee, MULT)
    assert got == Decimal(str(case["payout"])), case


def test_colors_and_vip_match_game_js():
    assert [list(colors_of(n)) for n in range(10)] == REF["colors"]
    for case in REF["vip"]:
        assert vip_of(Decimal(str(case["staked"])), DEFAULTS.vip_levels) == case["level"]


@pytest.mark.parametrize("bad", ["green", "10", -1, 10, True, None, "", "tea"])
def test_bad_selections(bad):
    with pytest.raises(InvalidSelection):
        parse_selection(bad)


def test_multiplier_snapshot_round_trip():
    assert Multipliers.from_json(MULT.to_json()) == MULT


def test_fair_result_is_independently_checkable():
    seed = fairness.new_seed()
    assert fairness.seed_hash(seed) == hashlib.sha256(seed.encode()).hexdigest()
    digest = hmac.new(seed.encode(), b"sky:20261210001", hashlib.sha256).hexdigest()
    assert fairness.result_for(seed, "sky", "20261210001") == int(digest, 16) % 10


def test_results_are_spread_evenly():
    seed = fairness.new_seed()
    counts = Counter(fairness.result_for(seed, "sky", f"20261210{i:03d}x") for i in range(5000))
    assert set(counts) == set(range(10))
    assert all(380 < n < 620 for n in counts.values()), counts
