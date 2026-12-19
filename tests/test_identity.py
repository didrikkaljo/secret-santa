import pytest

from game import identity, tasks
from game.errors import RuleError


def test_a_token_leads_back_to_its_player():
    ident, token = identity.issue_token(identity.new_identity(), "p1")
    assert identity.player_for_token(ident, token) == "p1"
    assert identity.player_for_token(ident, "made-up") is None
    assert identity.player_for_token(ident, None) is None


def test_a_rejoin_code_moves_the_player_to_the_new_device_and_kills_the_old_token():
    ident, old_token = identity.issue_token(identity.new_identity(), "p1")
    ident, other_players_token = identity.issue_token(ident, "p2")
    ident, code = identity.issue_rejoin_code(ident, "p1")
    ident, player_id, new_token = identity.redeem_rejoin_code(ident, code)
    assert player_id == "p1"
    assert identity.player_for_token(ident, new_token) == "p1"
    assert identity.player_for_token(ident, old_token) is None
    assert identity.player_for_token(ident, other_players_token) == "p2"


def test_a_rejoin_code_works_once():
    ident, code = identity.issue_rejoin_code(identity.new_identity(), "p1")
    ident, _, _ = identity.redeem_rejoin_code(ident, code)
    with pytest.raises(RuleError, match="fungerar inte"):
        identity.redeem_rejoin_code(ident, code)


def test_a_new_rejoin_code_replaces_the_player_s_earlier_one():
    ident, first = identity.issue_rejoin_code(identity.new_identity(), "p1")
    ident, second = identity.issue_rejoin_code(ident, "p1")
    with pytest.raises(RuleError, match="fungerar inte"):
        identity.redeem_rejoin_code(ident, first)
    assert identity.redeem_rejoin_code(ident, second)[1] == "p1"


def test_a_forgotten_player_has_no_token_and_no_code():
    ident, token = identity.issue_token(identity.new_identity(), "p1")
    ident, code = identity.issue_rejoin_code(ident, "p1")
    ident = identity.forget_player(ident, "p1")
    assert identity.player_for_token(ident, token) is None
    with pytest.raises(RuleError):
        identity.redeem_rejoin_code(ident, code)


def test_tokens_and_codes_are_not_guessable_repeats():
    ident = identity.new_identity()
    tokens = set()
    for _ in range(50):
        ident, token = identity.issue_token(ident, "p1")
        tokens.add(token)
    assert len(tokens) == 50 and all(len(token) >= 24 for token in tokens)


def test_the_real_banks_load_with_the_four_original_tasks_first():
    banks = tasks.load_banks()
    assert [task["id"] for task in banks["tasks"]][:4] == ["dance_off", "song", "catwalk", "animal"]
    assert len(banks["animals"]) == len(set(banks["animals"])) >= 10
    assert len(banks["trivia"]) >= 50 and len(banks["guesstimates"]) >= 50
    assert all(len(q["wrong"]) == 3 and q["answer"] not in q["wrong"] for q in banks["trivia"])
    assert all(question["question"] and question["answer"] for question in banks["trivia"])
    assert all(question["unit"] and question["answer"] > 0 for question in banks["guesstimates"])
    assert len({question["id"] for question in banks["trivia"]}) == len(banks["trivia"])
