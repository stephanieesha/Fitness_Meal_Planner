"""
What the weight page shows before anything has been logged: one clear message in place of a blank chart,
and no claim that nothing is logged while the page is still waiting for the server.
"""

import re

from weight_page_harness import WEIGHT_PAGE, entry, needs_node, run_weight_page

NO_WEIGHT_YET = "No weight logged yet."
LISTED_HERE = "Your entries will be listed here"

LOG_A_WEIGHT = """
  document.getElementById('weightInput').value = '70.5';
  await logWeight();
"""


@needs_node
def test_with_nothing_logged_the_page_says_so_instead_of_showing_a_blank_chart():
    page = run_weight_page([])

    assert page["error"] is None, page["error"]
    assert NO_WEIGHT_YET in page["current"]
    assert "press Save" in page["current"]
    assert LISTED_HERE in page["history"]
    assert page["hidden"] == {"rangeRow": True, "chartWrap": True}
    assert page["charts"] == 0


@needs_node
def test_with_entries_the_chart_and_its_range_buttons_are_shown_and_no_message_is_given():
    page = run_weight_page([entry(1, 10, 65.5), entry(2, 2, 64.8)])

    assert page["error"] is None, page["error"]
    assert page["hidden"] == {"rangeRow": False, "chartWrap": False}
    assert page["charts"] >= 1
    assert "64.8 kg" in page["current"]
    assert NO_WEIGHT_YET not in page["current"]
    assert LISTED_HERE not in page["history"]


@needs_node
def test_nothing_is_said_about_an_empty_history_while_the_page_is_still_waiting_for_the_server():
    page = run_weight_page([], pending=True)

    assert page["error"] is None, page["error"]
    assert page["current"] == "" and page["history"] == ""
    assert page["hidden"] == {"rangeRow": None, "chartWrap": None}
    assert page["charts"] == 0


@needs_node
def test_the_message_goes_away_and_the_chart_appears_once_the_first_weight_is_saved():
    page = run_weight_page([], steps=[
        "server.entries = [" + "{ id: 1, weight_kg: 70.5, logged_date: document.getElementById('dateInput').value }" + "];" + LOG_A_WEIGHT,
    ])

    assert page["error"] is None, page["error"]
    assert "70.5 kg" in page["current"]
    assert NO_WEIGHT_YET not in page["current"]
    assert LISTED_HERE not in page["history"] and "70.5 kg" in page["history"]
    assert page["hidden"] == {"rangeRow": False, "chartWrap": False}
    assert page["charts"] == 1


@needs_node
def test_when_the_last_entry_goes_the_chart_is_taken_down_and_the_message_comes_back():
    page = run_weight_page([entry(1, 3, 70.0)], steps=["server.entries = []; await loadHistory();"])

    assert page["error"] is None, page["error"]
    assert NO_WEIGHT_YET in page["current"]
    assert LISTED_HERE in page["history"]
    assert page["hidden"] == {"rangeRow": True, "chartWrap": True}
    assert page["charts"] == 1 and page["destroyed"] == 1


@needs_node
def test_the_range_buttons_still_work_when_there_is_nothing_to_plot():
    page = run_weight_page([], steps=["setRange('week'); setRange('year'); setRange('month');"])

    assert page["error"] is None, page["error"]
    assert page["hidden"] == {"rangeRow": True, "chartWrap": True}
    assert page["charts"] == 0


@needs_node
def test_switching_the_range_redraws_the_chart_once_and_keeps_it_visible():
    page = run_weight_page([entry(1, 3, 70.0)], steps=["setRange('week');"])

    assert page["error"] is None, page["error"]
    assert page["charts"] == 2 and page["destroyed"] == 1
    assert page["hidden"] == {"rangeRow": False, "chartWrap": False}


def test_the_page_has_the_elements_and_the_style_the_empty_state_relies_on():
    # The stub page answers for any id, so a renamed element would only show up in a real browser.
    html = WEIGHT_PAGE.read_text(encoding="utf-8")

    assert 'id="rangeRow"' in html and 'id="chartWrap"' in html
    assert re.search(r"\.hidden\s*\{[^}]*display:\s*none", html)
