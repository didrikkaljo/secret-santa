"""Personas set up before the evening, the family duel, the handicap, and the superpowers."""

from __future__ import annotations

import json
import random

import pytest

from game import duel, personas, phone_duel, powers, public_view, rules, settings
from game.errors import RuleError
from tests.helpers import BANKS, TurnsInArrivalOrder, all_unwrapped, decide_steal, holders, assert_line_is_consistent

FAMILY = {
    "personas": [
        {"id": "anna", "name": "Anna", "good_at": ["Matte"], "cant_pick": ["maths"]},
        {"id": "bo", "name": "Bo", "bad_at": ["Sång"]},
        {"id": "cy", "name": "Cy"},
    ],
    "about_us": [
        {"id": "japan", "question": "Vem av oss har bott i Japan?", "answer": "anna"},
        {"id": "horse", "question": "Vem av oss har en häst?", "answer": "cy"},
    ],
}


def family_banks(tmp_path, family=FAMILY):
    path = tmp_path / "personas.json"
    path.write_text(json.dumps(family), encoding="utf-8")
    return personas.add_to_banks(BANKS, personas.load(path))


def family_game(banks):
    """Anna, Bo and Cy join as their personas, and every gift is unwrapped."""
    state, ids = rules.new_game(), []
    for persona in banks["personas"]:
        state, player_id = rules.join(state, persona["name"], "selfie.jpg", personas.public(persona))
        ids.append(player_id)
    state = rules.start(state, TurnsInArrivalOrder())
    for player_id in ids:
        state = rules.unwrap_gift(state, player_id, "gift.jpg")
    return state, ids


def give_power(state, player_id, kind):
    state["players"][player_id]["power"] = {"kind": kind, "used": False}
    return state


def use(state, player_id, kind, banks=BANKS, now=100.0, **args):
    return powers.use(state, player_id, kind, args, banks, random.Random(3), now)


def steal_waiting_for_the_pick(state, stealer, gift):
    return rules.start_steal(state, stealer, gift, random.Random(1), now=0.0)


AFTER_THE_TAKEOVER = 100.0


# --- personas -----------------------------------------------------------------


def test_without_a_personas_file_there_are_no_personas(tmp_path):
    assert personas.load(tmp_path / "personas.json")["personas"] == []


def test_a_family_question_must_point_at_a_persona(tmp_path):
    broken = {"personas": [{"id": "anna", "name": "Anna"}], "about_us": [{"id": "q", "question": "Vem?", "answer": "zed"}]}
    with pytest.raises(personas.PersonaFileError, match="not a persona id"):
        family_banks(tmp_path, broken)


def test_a_handicap_must_name_a_real_duel(tmp_path):
    broken = {"personas": [{"id": "anna", "name": "Anna", "cant_pick": ["karaoke"]}]}
    with pytest.raises(personas.PersonaFileError, match="unknown duel"):
        family_banks(tmp_path, broken)


def test_the_facts_reach_the_big_screen_and_must_be_sentences(tmp_path):
    with_facts = {"personas": [{"id": "anna", "name": "Anna", "facts": ["Singel (guldmunk)", "  ", "Älskar slask"]}]}
    anna = personas.public(family_banks(tmp_path, with_facts)["personas"][0])
    assert anna["facts"] == ["Singel (guldmunk)", "Älskar slask"]
    broken = {"personas": [{"id": "anna", "name": "Anna", "facts": "Singel"}]}
    with pytest.raises(personas.PersonaFileError, match="facts"):
        family_banks(tmp_path, broken)


def test_a_personas_lines_reach_the_screens_and_a_persona_without_any_has_none(tmp_path):
    with_lines = {"personas": [{"id": "anna", "name": "Anna", "lines": [" Du förlorar. ", ""]}, {"id": "bo", "name": "Bo"}]}
    anna, bo = family_banks(tmp_path, with_lines)["personas"]
    assert personas.public(anna)["lines"] == ["Du förlorar."]
    assert personas.public(bo)["lines"] == []
    state, player_id = rules.join(rules.new_game(), "Anna", "selfie.jpg", personas.public(anna))
    assert public_view.public_view(state)["players"][0]["persona"]["lines"] == ["Du förlorar."]


def test_a_personas_lines_must_be_a_list_of_sentences(tmp_path):
    with pytest.raises(personas.PersonaFileError, match="lines"):
        family_banks(tmp_path, {"personas": [{"id": "anna", "name": "Anna", "lines": "Du förlorar."}]})


def test_a_player_who_joins_as_a_persona_goes_by_the_personas_name(tmp_path):
    anna = personas.public(family_banks(tmp_path)["personas"][0])
    for sent_by_the_phone in ("Annsan", ""):
        state, player_id = rules.join(rules.new_game(), sent_by_the_phone, "selfie.jpg", anna)
        assert state["players"][player_id]["name"] == anna["name"]


def test_without_personas_a_player_goes_by_the_name_they_typed():
    state, player_id = rules.join(rules.new_game(), "  Annsan  ", "selfie.jpg")
    assert state["players"][player_id]["name"] == "Annsan"
    with pytest.raises(RuleError, match="Skriv ett namn"):
        rules.join(rules.new_game(), " ", "selfie.jpg")


def test_a_persona_can_only_be_taken_once(tmp_path):
    banks = family_banks(tmp_path)
    anna = personas.public(banks["personas"][0])
    state, _ = rules.join(rules.new_game(), "Annsan", "selfie.jpg", anna)
    with pytest.raises(RuleError, match="redan med"):
        rules.join(state, "Någon annan", "selfie.jpg", anna)


def test_the_handicap_stops_a_player_picking_the_duel_they_are_best_at(tmp_path):
    banks = family_banks(tmp_path)
    state, (anna, bo, _) = family_game(banks)
    state = steal_waiting_for_the_pick(state, bo, 1)
    with pytest.raises(RuleError, match="för lätt för dig"):
        phone_duel.pick_duel(state, anna, duel.MATHS, banks, random.Random(1), AFTER_THE_TAKEOVER)
    phone_duel.pick_duel(state, anna, duel.TRIVIA, banks, random.Random(1), AFTER_THE_TAKEOVER)


def test_a_family_question_has_a_player_as_its_answer_and_avoids_the_duelists(tmp_path):
    banks = family_banks(tmp_path)
    state, (anna, bo, cy) = family_game(banks)
    state = steal_waiting_for_the_pick(state, bo, 1)
    state = phone_duel.pick_duel(state, anna, duel.ABOUT_US, banks, random.Random(1), AFTER_THE_TAKEOVER)
    asked = state["steal"]["duel"]["round"]
    assert asked["question"] == "Vem av oss har en häst?"  # Anna duels, so not the question about her
    assert asked["answer"] == "Cy" and "Cy" in asked["options"]
    state = phone_duel.answer(state, anna, "Cy", now=1.0)
    state = phone_duel.answer(state, bo, "Anna", now=2.0)
    assert state["steal"]["duel"]["round"]["winner"] == anna


def test_the_family_duel_needs_questions_about_someone_who_is_playing(tmp_path):
    banks = family_banks(tmp_path, {"personas": FAMILY["personas"], "about_us": []})
    state, (anna, bo, _) = family_game(banks)
    state = steal_waiting_for_the_pick(state, bo, 1)
    with pytest.raises(RuleError, match="inga familjefrågor"):
        phone_duel.pick_duel(state, anna, duel.ABOUT_US, banks, random.Random(1), AFTER_THE_TAKEOVER)


# --- dealing and secrecy --------------------------------------------------------


def test_every_player_gets_a_different_power_at_the_start():
    state, _ = rules.new_game(), None
    for name in ["A", "B", "C", "D", "E", "F"]:
        state, _ = rules.join(state, name, "selfie.jpg")
    started = powers.start_with_powers(state, random.Random(5))
    dealt = [player["power"]["kind"] for player in started["players"].values()]
    assert len(set(dealt)) == 6 and all(kind in powers.POWERS for kind in dealt)


def test_only_its_owner_sees_which_power_they_hold():
    state, (ada, bo, _) = all_unwrapped(3)
    state = give_power(state, ada, powers.SWAP)
    assert "swap" not in json.dumps(public_view.public_view(state))
    assert "swap" not in json.dumps(public_view.player_view(state, bo))
    assert public_view.player_view(state, ada)["you"]["power"]["title"] == "Byteshandel"


def test_a_power_is_used_once_and_then_announced():
    state, (ada, bo, cy) = all_unwrapped(3)
    state = use(give_power(state, ada, powers.SWAP), ada, powers.SWAP, players=[bo, cy])
    assert state["last_power"]["player"] == ada and state["last_power"]["title"] == "Byteshandel"
    assert public_view.public_view(state)["players"][0]["power_used"]
    with pytest.raises(RuleError, match="redan använt"):
        use(state, ada, powers.SWAP, players=[bo, cy])


def test_you_cannot_use_a_power_you_do_not_hold():
    state, (ada, bo, cy) = all_unwrapped(3)
    state = give_power(state, ada, powers.FREEZE)
    with pytest.raises(RuleError, match="Den superkraften har du inte"):
        use(state, ada, powers.SHUFFLE)


# --- skydd ----------------------------------------------------------------------------


def test_the_shield_stops_a_steal_before_its_duel_and_the_attempt_stays_spent():
    state, (ada, bo, _) = all_unwrapped(3)
    state = steal_waiting_for_the_pick(give_power(state, ada, powers.SHIELD), bo, 1)
    shielded = use(state, ada, powers.SHIELD)
    assert shielded["steal"] is None and shielded["gifts"]["1"]["holder"] == ada
    assert shielded["last_steal"]["shielded"] and shielded["players"][bo]["steal_attempts_left"] == 1


def test_the_shield_only_protects_your_own_gift_and_only_before_the_duel():
    state, (ada, bo, cy) = all_unwrapped(3)
    state = steal_waiting_for_the_pick(give_power(give_power(state, ada, powers.SHIELD), cy, powers.SHIELD), bo, 1)
    with pytest.raises(RuleError, match="eget paket"):
        use(state, cy, powers.SHIELD)
    started = phone_duel.pick_duel(state, ada, duel.STAGE, BANKS, random.Random(1), AFTER_THE_TAKEOVER)
    with pytest.raises(RuleError, match="redan börjat"):
        use(started, ada, powers.SHIELD)


def test_a_frozen_gift_cannot_be_stolen_for_the_next_two_steals():
    state, (ada, bo, cy) = all_unwrapped(3)
    state = use(give_power(state, ada, powers.FREEZE), ada, powers.FREEZE, gift=3)
    with pytest.raises(RuleError, match="fryst"):
        steal_waiting_for_the_pick(state, bo, 3)
    state = decide_steal(steal_waiting_for_the_pick(state, bo, 1), ada)
    with pytest.raises(RuleError, match="fryst"):
        steal_waiting_for_the_pick(state, bo, 3)
    state = decide_steal(steal_waiting_for_the_pick(state, cy, 1), ada)
    steal_waiting_for_the_pick(state, ada, 3)  # thawed


# --- duellfusk ------------------------------------------------------------------------


def trivia_round(state, stealer, gift, owner):
    state = steal_waiting_for_the_pick(state, stealer, gift)
    return phone_duel.pick_duel(state, owner, duel.TRIVIA, BANKS, random.Random(1), AFTER_THE_TAKEOVER)


def test_the_cheat_sheet_strikes_out_two_wrong_options_for_its_user_only():
    state, (ada, bo, _) = all_unwrapped(3)
    state = use(trivia_round(give_power(state, bo, powers.CHEAT_SHEET), bo, 1, ada), bo, powers.CHEAT_SHEET)
    current = state["steal"]["duel"]["round"]
    struck = public_view.player_view(state, bo)["you"]["struck_out"]
    assert len(struck) == 2 and current["answer"] not in struck and set(struck) <= set(current["options"])
    assert public_view.player_view(state, ada)["you"]["struck_out"] == []
    assert public_view.public_view(state)["steal"]["duel"]["round"]["cheated"] == [bo]


def test_the_cheat_sheet_needs_a_multiple_choice_question_in_your_own_duel():
    state, (ada, bo, cy) = all_unwrapped(3)
    state = give_power(give_power(state, cy, powers.CHEAT_SHEET), bo, powers.CHEAT_SHEET)
    with pytest.raises(RuleError, match="egen duell"):
        use(trivia_round(state, bo, 1, ada), cy, powers.CHEAT_SHEET)
    maths = phone_duel.pick_duel(steal_waiting_for_the_pick(state, bo, 1), ada, duel.MATHS, BANKS, random.Random(1), AFTER_THE_TAKEOVER)
    with pytest.raises(RuleError, match="flervalsfrågor"):
        use(maths, bo, powers.CHEAT_SHEET)


def test_a_rematch_replays_a_lost_duel_once_before_the_gifts_move():
    state, (ada, bo, _) = all_unwrapped(3)
    state = steal_waiting_for_the_pick(give_power(state, bo, powers.REMATCH), bo, 1)
    state = phone_duel.pick_duel(state, ada, duel.STAGE, BANKS, random.Random(1), AFTER_THE_TAKEOVER)
    state = phone_duel.vote(state, "p3", ada)  # the only voter: the vote is over at once
    assert state["steal"]["duel"]["winner"] == ada
    with pytest.raises(RuleError, match="vann ju"):
        use(give_power(state, ada, powers.REMATCH), ada, powers.REMATCH)
    replayed = use(state, bo, powers.REMATCH)
    assert duel.duel_is_running(replayed["steal"]) and replayed["steal"]["duel"]["votes"] == {}
    assert replayed["steal"]["rematched"]


def test_the_challengers_pick_lets_the_stealer_choose_the_duel():
    state, (ada, bo, _) = all_unwrapped(3)
    state = use(steal_waiting_for_the_pick(give_power(state, bo, powers.CHALLENGERS_PICK), bo, 1), bo, powers.CHALLENGERS_PICK)
    with pytest.raises(RuleError, match="Utmanaren väljer"):
        phone_duel.pick_duel(state, ada, duel.STAGE, BANKS, random.Random(1), AFTER_THE_TAKEOVER)
    picked = phone_duel.pick_duel(state, bo, duel.REACTION, BANKS, random.Random(1), AFTER_THE_TAKEOVER)
    assert picked["steal"]["duel"]["kind"] == duel.REACTION


# --- kaos -----------------------------------------------------------------------------


def test_christmas_chaos_shuffles_the_gifts_but_not_the_locked_ones():
    state, (ada, bo, cy) = all_unwrapped(3)
    state["gifts"]["3"]["times_stolen"] = settings.DEFAULTS["steals_before_a_gift_locks"]
    shuffled = use(give_power(state, ada, powers.SHUFFLE), ada, powers.SHUFFLE)
    assert shuffled["gifts"]["3"]["holder"] == cy
    assert {shuffled["gifts"]["1"]["holder"], shuffled["gifts"]["2"]["holder"]} == {ada, bo}
    assert holders(shuffled) != holders(state)
    assert_line_is_consistent(shuffled)


def test_a_swap_trades_the_gifts_of_two_other_players():
    state, (ada, bo, cy) = all_unwrapped(3)
    state = give_power(state, ada, powers.SWAP)
    with pytest.raises(RuleError, match="två andra"):
        use(state, ada, powers.SWAP, players=[ada, bo])
    swapped = use(state, ada, powers.SWAP, players=[bo, cy])
    assert holders(swapped) == {1: ada, 2: cy, 3: bo}
    assert_line_is_consistent(swapped)


def test_chaos_waits_for_a_running_steal():
    state, (ada, bo, cy) = all_unwrapped(3)
    state = steal_waiting_for_the_pick(give_power(state, cy, powers.SHUFFLE), bo, 1)
    with pytest.raises(RuleError, match="Vänta tills stölden"):
        use(state, cy, powers.SHUFFLE)


def test_a_rematch_waits_for_its_own_result_pause(tmp_path):
    """The referee counts the result pause again after a rematch, instead of moving the gifts at once."""
    from game.live import LiveGame

    clock = [0.0]
    live = LiveGame(BANKS, tmp_path, clock=lambda: clock[0], rng=TurnsInArrivalOrder(2), result_pause=8.0)
    ids = []
    for name in ["Ada", "Bo", "Cy"]:
        live.state, player_id = rules.join(live.state, name, "s.jpg")
        ids.append(player_id)
    ada, bo, cy = ids
    live.state = rules.start(live.state, TurnsInArrivalOrder())
    for player_id in ids:
        live.state = rules.unwrap_gift(live.state, player_id, "g.jpg")
    live.state = give_power(live.state, bo, powers.REMATCH)
    live.steal(bo, 1)
    clock[0] = 10.0
    live.pick_duel(ada, duel.STAGE)
    live.vote(cy, ada)
    live.tick()
    clock[0] = 15.0
    live.use_power(bo, powers.REMATCH, {})
    live.vote(cy, ada)
    live.tick()
    clock[0] = 20.0
    live.tick()
    assert live.state["steal"] is not None  # 5 seconds after the rematch's result: still on the screens
    clock[0] = 24.0
    live.tick()
    assert live.state["steal"] is None


def test_the_example_personas_file_loads():
    from pathlib import Path

    example = personas.load(Path(__file__).parent.parent / "personas.example.json")
    assert len(example["personas"]) == 3 and len(example["about_us"]) == 4


# --- passing, and questions whose answer is none of us ------------------------------


def test_a_lone_pass_counts_as_a_wrong_answer():
    state, (ada, bo, _) = all_unwrapped(3)
    state = trivia_round(state, bo, 1, ada)
    right = state["steal"]["duel"]["round"]["answer"]
    state = phone_duel.answer(state, ada, None, now=1.0, passing=True)
    state = phone_duel.answer(state, bo, right, now=2.0)
    assert state["steal"]["duel"]["round"]["winner"] == bo
    assert public_view.public_view(state)["steal"]["duel"]["round"]["passed"] == [ada]


def test_when_both_pass_the_question_is_swapped_and_the_round_does_not_count():
    state, (ada, bo, _) = all_unwrapped(3)
    state = trivia_round(state, bo, 1, ada)
    first_question = state["steal"]["duel"]["round"]["question"]
    state = phone_duel.answer(state, ada, None, now=1.0, passing=True)
    state = phone_duel.answer(state, bo, None, now=2.0, passing=True)
    assert state["steal"]["duel"]["rounds_played"] == 0 and state["steal"]["duel"]["score"] == {}
    state = phone_duel.next_round(state, ada, BANKS, random.Random(2), now=3.0)
    assert state["steal"]["duel"]["round"]["question"] != first_question


def test_only_questions_can_be_passed():
    state, (ada, bo, _) = all_unwrapped(3)
    state = steal_waiting_for_the_pick(state, bo, 1)
    state = phone_duel.pick_duel(state, ada, duel.REACTION, BANKS, random.Random(1), AFTER_THE_TAKEOVER)
    with pytest.raises(RuleError, match="bara att passa på frågor"):
        phone_duel.answer(state, ada, None, now=1.0, passing=True)


def test_none_of_us_is_always_an_option_and_can_be_the_answer(tmp_path):
    family = {"personas": FAMILY["personas"], "about_us": [{"id": "told", "question": "Vem av oss skvallrade?", "answer": "ingen"}]}
    banks = family_banks(tmp_path, family)
    state, (anna, bo, _) = family_game(banks)
    state = steal_waiting_for_the_pick(state, bo, 1)
    state = phone_duel.pick_duel(state, anna, duel.ABOUT_US, banks, random.Random(1), AFTER_THE_TAKEOVER)
    asked = state["steal"]["duel"]["round"]
    assert asked["answer"] == "Ingen av oss" and asked["options"][-1] == "Ingen av oss"
    assert len(asked["options"]) == len(set(asked["options"]))


# --- the two home-ground duels ---------------------------------------------------------


def test_the_nintendo_and_makeup_and_series_banks_are_well_formed():
    from game import tasks

    banks = tasks.load_banks()
    for bank in ("nintendo", "makeup_and_series"):
        questions = banks[bank]
        assert len(questions) >= 20 and len({q["id"] for q in questions}) == len(questions)
        for q in questions:
            options = [q["answer"], *q["wrong"]]
            assert len(q["wrong"]) == 3 and len(set(options)) == 4 and all(len(option) < 30 for option in options), q


def test_a_defender_can_pick_nintendo_or_makeup_and_series():
    from game import tasks

    banks = BANKS | {key: tasks.load_banks()[key] for key in ("nintendo", "makeup_and_series")}
    state, (ada, bo, _) = all_unwrapped(3)
    for category, bank in ((duel.NINTENDO, "nintendo"), (duel.MAKEUP_AND_SERIES, "makeup_and_series")):
        picked = phone_duel.pick_duel(steal_waiting_for_the_pick(state, bo, 1), ada, category, banks, random.Random(1), AFTER_THE_TAKEOVER)
        asked = picked["steal"]["duel"]["round"]
        assert asked["answer"] in asked["options"] and asked["question"] in {q["question"] for q in banks[bank]}
