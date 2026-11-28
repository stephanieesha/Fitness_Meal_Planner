"""
Deleting an entry on the weight page: the page asks first, names the entry it is about to remove, sends the
delete only when the answer is yes, and then shows the list the server holds. A refusal or a server that cannot
be reached is explained next to the history, and the entry stays listed.
"""

import re

from weight_page_harness import entry, needs_node, run_weight_page

ENTRIES = [entry(1, 20, 66.2), entry(2, 10, 65.4), entry(3, 2, 64.8)]


def server_no_longer_has(*entry_ids):
    """The step that makes the stub server forget entries, as the real server does once a delete has gone through."""
    return f"server.entries = server.entries.filter((e) => !{list(entry_ids)}.includes(e.id));"


def table_dates(history_html: str) -> list:
    return re.findall(r"<td>(\d{4}-\d{2}-\d{2})</td>", history_html)


ALL_DATES_NEWEST_FIRST = [e["logged_date"] for e in reversed(ENTRIES)]


@needs_node
def test_each_rows_delete_button_is_for_its_own_entry():
    page = run_weight_page(ENTRIES)

    rows = re.findall(r"<td>(\d{4}-\d{2}-\d{2})</td>.*?onclick=\"deleteEntry\((\d+)\)\"", page["history"], re.S)

    assert dict(rows) == {e["logged_date"]: str(e["id"]) for e in ENTRIES}


@needs_node
def test_delete_asks_first_naming_the_weight_and_the_date_of_that_entry():
    page = run_weight_page(ENTRIES, steps=[server_no_longer_has(2) + "await deleteEntry(2);"])

    assert page["error"] is None, page["error"]
    assert len(page["dialogs"]) == 1
    question = page["dialogs"][0]
    assert "65.4 kg" in question and ENTRIES[1]["logged_date"] in question
    assert "66.2" not in question and "64.8" not in question
    assert ENTRIES[0]["logged_date"] not in question and ENTRIES[2]["logged_date"] not in question
    assert "cannot be undone" in question


@needs_node
def test_saying_no_changes_nothing_at_all():
    page = run_weight_page(
        ENTRIES,
        steps=["showHistoryError('An old message');", "await deleteEntry(2);"],
        ids=["historyError"],
        confirm=False,
    )

    assert page["error"] is None, page["error"]
    assert len(page["dialogs"]) == 1
    assert page["requests"] == []
    assert table_dates(page["history"]) == ALL_DATES_NEWEST_FIRST
    assert "An old message" in page["elements"]["historyError"]["html"]


@needs_node
def test_saying_yes_sends_the_delete_for_that_entry_and_shows_the_list_the_server_now_has():
    page = run_weight_page(ENTRIES, steps=[server_no_longer_has(2) + "await deleteEntry(2);"])

    assert page["requests"] == [{"method": "DELETE", "url": "/api/weight/2", "body": None}]
    assert table_dates(page["history"]) == [ENTRIES[2]["logged_date"], ENTRIES[0]["logged_date"]]


@needs_node
def test_deleting_the_newest_entry_changes_the_current_weight_shown():
    page = run_weight_page(ENTRIES, steps=[server_no_longer_has(3) + "await deleteEntry(3);"])

    assert "65.4 kg" in page["current"]
    assert "64.8" not in page["current"]
    assert page["chartLabels"] == [ENTRIES[0]["logged_date"], ENTRIES[1]["logged_date"]]


@needs_node
def test_deleting_the_last_entry_brings_back_the_empty_message_and_takes_the_chart_down():
    page = run_weight_page([entry(1, 3, 70.0)], steps=[server_no_longer_has(1) + "await deleteEntry(1);"])

    assert "No weight logged yet." in page["current"]
    assert "Your entries will be listed here" in page["history"]
    assert page["hidden"] == {"rangeRow": True, "chartWrap": True}
    assert page["charts"] == 1 and page["destroyed"] == 1


@needs_node
def test_a_refusal_from_the_server_is_shown_as_text_and_the_entry_stays_listed():
    page = run_weight_page(
        ENTRIES,
        steps=["await deleteEntry(2);"],
        ids=["historyError"],
        replies={"DELETE": {"status": 500, "body": {"error": "Could not delete <b>this</b>"}}},
    )

    message = page["elements"]["historyError"]["html"]
    assert "Could not delete &lt;b&gt;this&lt;/b&gt;" in message
    assert "<b>" not in message
    assert table_dates(page["history"]) == ALL_DATES_NEWEST_FIRST


@needs_node
def test_a_refused_delete_leaves_the_list_as_it_was():
    page = run_weight_page(
        ENTRIES,
        steps=[server_no_longer_has(1) + "await deleteEntry(2);"],
        replies={"DELETE": {"status": 500, "body": {"error": "Something went wrong"}}},
    )

    assert table_dates(page["history"]) == ALL_DATES_NEWEST_FIRST


@needs_node
def test_a_server_that_cannot_be_reached_is_explained_and_the_entry_stays_listed():
    page = run_weight_page(
        ENTRIES,
        steps=["await deleteEntry(2);"],
        ids=["historyError"],
        replies={"DELETE": {"offline": True}},
    )

    assert page["error"] is None, page["error"]
    assert "Could not reach the server." in page["elements"]["historyError"]["html"]
    assert table_dates(page["history"]) == ALL_DATES_NEWEST_FIRST


@needs_node
def test_an_answer_that_is_not_json_gets_a_plain_message_and_the_entry_stays_listed():
    page = run_weight_page(
        ENTRIES,
        steps=["await deleteEntry(2);"],
        ids=["historyError"],
        replies={"DELETE": {"status": 500, "nonJson": True}},
    )

    assert "Could not delete this entry." in page["elements"]["historyError"]["html"]
    assert table_dates(page["history"]) == ALL_DATES_NEWEST_FIRST


@needs_node
def test_an_entry_that_is_already_gone_is_reported_and_the_list_is_refreshed():
    page = run_weight_page(
        ENTRIES,
        steps=[server_no_longer_has(2) + "await deleteEntry(2);"],
        ids=["historyError"],
        replies={"DELETE": {"status": 404, "body": {"error": "Weight entry not found"}}},
    )

    assert "Weight entry not found" in page["elements"]["historyError"]["html"]
    assert table_dates(page["history"]) == [ENTRIES[2]["logged_date"], ENTRIES[0]["logged_date"]]


@needs_node
def test_an_old_message_is_cleared_when_the_next_delete_goes_ahead():
    page = run_weight_page(
        ENTRIES,
        steps=["showHistoryError('An old message');", server_no_longer_has(2) + "await deleteEntry(2);"],
        ids=["historyError"],
    )

    assert page["elements"]["historyError"]["html"] == ""


@needs_node
def test_deleting_the_entry_being_edited_closes_its_form():
    page = run_weight_page(ENTRIES, steps=["startEdit(2);", server_no_longer_has(2) + "await deleteEntry(2);"])

    assert 'id="editWeight-2"' not in page["history"]
    assert "<input" not in page["history"]
    assert table_dates(page["history"]) == [ENTRIES[2]["logged_date"], ENTRIES[0]["logged_date"]]


@needs_node
def test_deleting_another_entry_leaves_an_open_form_where_it_is():
    page = run_weight_page(ENTRIES, steps=["startEdit(2);", server_no_longer_has(3) + "await deleteEntry(3);"])

    assert 'id="editWeight-2"' in page["history"]
    assert table_dates(page["history"]) == [ENTRIES[0]["logged_date"]]


@needs_node
def test_the_question_has_a_plain_wording_for_an_entry_the_page_does_not_know():
    page = run_weight_page(ENTRIES, steps=["await deleteEntry(99);"])

    assert page["dialogs"] == ["Delete this entry? This cannot be undone."]
    assert page["requests"] == [{"method": "DELETE", "url": "/api/weight/99", "body": None}]
