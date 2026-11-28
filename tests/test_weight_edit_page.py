"""
Editing an entry on the weight page: Edit turns one row into a small form, Save sends the change, Cancel puts the
row back, and a refusal is shown as text next to the history without losing what was typed.
"""

import json
import re

import pytest

from weight_page_harness import WEIGHT_PAGE, entry, needs_node, run_weight_page

ENTRIES = [entry(1, 20, 66.2), entry(2, 10, 65.4), entry(3, 2, 64.8)]


def type_into_row(entry_id, weight, logged_date):
    return (
        f"document.getElementById('editWeight-{entry_id}').value = {weight!r};"
        f"document.getElementById('editDate-{entry_id}').value = {logged_date!r};"
    )


def table_dates(history_html: str) -> list:
    return re.findall(r"<td>(\d{4}-\d{2}-\d{2})</td>", history_html)


@needs_node
def test_edit_opens_a_form_on_that_row_only_with_the_current_values():
    page = run_weight_page(ENTRIES, steps=["startEdit(2);"])

    assert page["error"] is None, page["error"]
    html = page["history"]
    assert html.count("<input") == 2
    assert f'id="editDate-2" value="{ENTRIES[1]["logged_date"]}"' in html
    assert 'id="editWeight-2" value="65.4"' in html
    assert 'onclick="saveEdit(2)"' in html and 'onclick="cancelEdit()"' in html
    assert table_dates(html) == [ENTRIES[2]["logged_date"], ENTRIES[0]["logged_date"]]
    assert html.count('onclick="startEdit(') == 2 and html.count('onclick="deleteEntry(') == 2


@needs_node
def test_the_edit_form_does_not_allow_a_date_after_today_or_before_1900():
    page = run_weight_page(ENTRIES, steps=["startEdit(2);"])

    match = re.search(r'id="editDate-2"[^>]*', page["history"])
    assert match
    assert 'min="1900-01-01"' in match.group(0)
    assert re.search(r'max="\d{4}-\d{2}-\d{2}"', match.group(0))


@needs_node
def test_without_editing_every_row_has_edit_and_delete_buttons_and_no_form():
    page = run_weight_page(ENTRIES)

    assert page["history"].count('onclick="startEdit(') == 3
    assert page["history"].count('onclick="deleteEntry(') == 3
    assert "<input" not in page["history"]


@needs_node
def test_each_rows_edit_button_is_for_its_own_entry():
    page = run_weight_page(ENTRIES)

    rows = re.findall(r"<td>(\d{4}-\d{2}-\d{2})</td>.*?onclick=\"startEdit\((\d+)\)\"", page["history"], re.S)

    assert dict(rows) == {e["logged_date"]: str(e["id"]) for e in ENTRIES}


@needs_node
def test_cancel_puts_the_row_back_and_asks_the_server_for_nothing():
    page = run_weight_page(ENTRIES, steps=["startEdit(2);", "cancelEdit();"])

    assert page["error"] is None, page["error"]
    assert "<input" not in page["history"]
    assert table_dates(page["history"]) == [e["logged_date"] for e in reversed(ENTRIES)]
    assert page["requests"] == []


@needs_node
def test_save_sends_the_new_weight_and_date_for_that_entry_then_shows_the_updated_history():
    new_date = ENTRIES[1]["logged_date"]
    saved = {"id": 2, "weight_kg": 65.9, "logged_date": new_date}
    after = json.dumps([ENTRIES[0], saved, ENTRIES[2]])
    page = run_weight_page(
        ENTRIES,
        steps=[
            "startEdit(2);",
            type_into_row(2, "65.9", new_date) + f"server.entries = {after};" + "await saveEdit(2);",
        ],
        replies={"PUT": {"status": 200, "body": saved}},
    )

    assert page["error"] is None, page["error"]
    assert page["requests"] == [{"method": "PUT", "url": "/api/weight/2", "body": {"weight_kg": "65.9", "logged_date": new_date}}]
    assert "<input" not in page["history"]
    assert "65.9 kg" in page["history"] and "65.4 kg" not in page["history"]


@needs_node
def test_a_saved_edit_clears_an_old_message():
    new_date = ENTRIES[1]["logged_date"]
    page = run_weight_page(
        ENTRIES,
        steps=[
            "startEdit(2);",
            type_into_row(2, "", new_date) + "await saveEdit(2);",
            type_into_row(2, "65.9", new_date) + "await saveEdit(2);",
        ],
        ids=["historyError"],
    )

    assert page["elements"]["historyError"]["html"] == ""
    assert len(page["requests"]) == 1


@needs_node
@pytest.mark.parametrize("weight, logged_date, message", [
    pytest.param("", "2026-11-01", "Enter both a weight and a date.", id="no-weight"),
    pytest.param("65", "", "Enter both a weight and a date.", id="no-date"),
    pytest.param("abc", "2026-11-01", "Weight must be a number.", id="not-a-number"),
    pytest.param("19.9", "2026-11-01", "Weight must be between 20 and 500 kg.", id="too-light"),
    pytest.param("500.1", "2026-11-01", "Weight must be between 20 and 500 kg.", id="too-heavy"),
    pytest.param("65", "1899-12-31", "Date must be 1900-01-01 or later.", id="before-1900"),
    pytest.param("65", "2999-01-01", "Date cannot be in the future.", id="future-date"),
])
def test_a_bad_edit_is_refused_by_the_page_without_sending_it_and_the_form_stays_open(weight, logged_date, message):
    page = run_weight_page(
        ENTRIES,
        steps=["startEdit(2);", type_into_row(2, weight, logged_date) + "await saveEdit(2);"],
        ids=["historyError"],
    )

    assert message in page["elements"]["historyError"]["html"]
    assert page["requests"] == []
    assert 'id="editWeight-2"' in page["history"]


@needs_node
def test_a_message_from_the_server_is_shown_as_text_not_as_markup_and_the_form_stays_open():
    page = run_weight_page(
        ENTRIES,
        steps=["startEdit(2);", type_into_row(2, "65.9", ENTRIES[1]["logged_date"]) + "await saveEdit(2);"],
        ids=["historyError"],
        replies={"PUT": {"status": 409, "body": {"error": "<img src=x onerror=alert(1)>"}}},
    )

    shown = page["elements"]["historyError"]["html"]
    assert "&lt;img" in shown and "<img" not in shown
    assert 'id="editWeight-2"' in page["history"]


@needs_node
def test_an_entry_that_is_gone_closes_the_form_and_the_list_is_refreshed():
    page = run_weight_page(
        ENTRIES,
        steps=[
            "startEdit(2);",
            "server.entries = server.entries.filter((e) => e.id !== 2);" + type_into_row(2, "65.9", ENTRIES[1]["logged_date"]) + "await saveEdit(2);",
        ],
        ids=["historyError"],
        replies={"PUT": {"status": 404, "body": {"error": "Weight entry not found"}}},
    )

    assert "Weight entry not found" in page["elements"]["historyError"]["html"]
    assert "<input" not in page["history"]
    assert table_dates(page["history"]) == [ENTRIES[2]["logged_date"], ENTRIES[0]["logged_date"]]


@needs_node
def test_a_server_that_cannot_be_reached_is_explained_and_the_form_stays_open():
    page = run_weight_page(
        ENTRIES,
        steps=["startEdit(2);", type_into_row(2, "65.9", ENTRIES[1]["logged_date"]) + "await saveEdit(2);"],
        ids=["historyError"],
        replies={"PUT": {"offline": True}},
    )

    assert "Could not reach the server." in page["elements"]["historyError"]["html"]
    assert 'id="editWeight-2"' in page["history"]


@needs_node
def test_an_answer_that_is_not_json_gets_a_plain_message_and_the_form_stays_open():
    page = run_weight_page(
        ENTRIES,
        steps=["startEdit(2);", type_into_row(2, "65.9", ENTRIES[1]["logged_date"]) + "await saveEdit(2);"],
        ids=["historyError"],
        replies={"PUT": {"status": 500, "nonJson": True}},
    )

    assert "Could not save this change." in page["elements"]["historyError"]["html"]
    assert 'id="editWeight-2"' in page["history"]


@needs_node
def test_starting_to_edit_another_row_moves_the_form_and_clears_the_old_message():
    page = run_weight_page(
        ENTRIES,
        steps=[
            "startEdit(2);",
            type_into_row(2, "abc", ENTRIES[1]["logged_date"]) + "await saveEdit(2);",
            "startEdit(3);",
        ],
        ids=["historyError"],
    )

    assert page["elements"]["historyError"]["html"] == ""
    assert 'id="editWeight-3"' in page["history"] and 'id="editWeight-2"' not in page["history"]
    assert page["history"].count("<input") == 2


@needs_node
def test_a_form_for_an_entry_that_has_disappeared_does_not_stay_open():
    page = run_weight_page(
        ENTRIES,
        steps=["startEdit(2);", "server.entries = server.entries.filter((e) => e.id !== 2); await loadHistory();"],
    )

    assert page["error"] is None, page["error"]
    assert "<input" not in page["history"]


def test_the_page_has_the_message_area_the_edit_form_reports_to():
    # The stub page answers for any id, so a renamed element would only show up in a real browser.
    assert 'id="historyError"' in WEIGHT_PAGE.read_text(encoding="utf-8")
