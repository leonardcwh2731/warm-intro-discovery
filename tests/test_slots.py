from __future__ import annotations

from warm_intros.slots import blank_count, fill_slots, taken_urls

A = {"profile_url": "u/a", "playbook": "recommendation"}
B = {"profile_url": "u/b", "playbook": "ex_colleague"}
C = {"profile_url": "u/c", "playbook": "post_engagement"}


def test_only_blank_slots_are_filled_and_filled_ones_are_untouched():
    out = fill_slots([A, {}], [B, C])
    assert out == [A, B]


def test_interior_hole_survives_and_trailing_blanks_are_trimmed():
    assert fill_slots([{}, A], []) == [{}, A]
    assert fill_slots([A, {}], []) == [A]


def test_blank_count_is_the_search_target():
    assert blank_count([]) == 2
    assert blank_count([A]) == 1
    assert blank_count([A, B]) == 0


def test_taken_includes_picked_people_and_the_contact():
    assert taken_urls([A, {}], "u/contact") == {"u/a", "u/contact"}
