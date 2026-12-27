"""The page for marking replies by hand (scripts/make_marking_page.py)."""

from scripts.make_marking_page import build_page, choose, page_name


def run(guide, shown):
    return [{"id": f"q{i}", "turn": 1, "status": "ok" if i in shown else "withheld", "reply": f"{guide} {i}"} for i in range(6)]


def test_both_guides_answer_the_same_questions_in_a_mixed_order():
    picked = choose({"a": run("a", {0, 1, 2, 3}), "b": run("b", {1, 2, 3, 4})}, count=6, seed=1)
    by_guide = {g: {r["id"] for name, r in picked if name == g} for g in "ab"}
    assert by_guide["a"] == by_guide["b"] == {"q1", "q2", "q3"}, "only questions where both replies were shown"


def test_the_page_shows_text_as_text_and_never_names_the_guide():
    page = build_page([{"person": ["<b>help</b>"], "reply": "One.\n\nTwo.", "verses": [("Bhagavad Gita 2.47", "To work alone")]},
                       {"person": ["hi"], "reply": "Hello.", "verses": []}], "test")
    assert "&lt;b&gt;help" in page and "<b>help" not in page
    assert "<p>One.</p><p>Two.</p>" in page and "Bhagavad Gita 2.47" in page and "cites no verse" in page
    assert "Qwen" not in page and page.count("<article") == 2


def test_another_page_never_opens_with_the_marks_of_this_one():
    first, second = [{"person": ["hi"], "reply": "Hello.", "verses": []}], [{"person": ["hi"], "reply": "Good day.", "verses": []}]
    assert page_name(first) == page_name(list(first)) != page_name(second)
    assert f'data-page="{page_name(first)}"' in build_page(first, page_name(first))
