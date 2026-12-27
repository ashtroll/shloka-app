"""Make a page for marking guide replies by hand: each reply beside the verses it cites, good or bad, with a reason.

Two runs of evaluate_chat.py on the same questions are mixed without saying which guide wrote what:

  python scripts/make_marking_page.py evals/runs/chat__questions_direct.jsonl evals/runs/chat__questions_thinking.jsonl

Writes md/replies_to_mark.html (open it in a browser) and md/replies_key_<page>.json (which guide wrote which; look only
after marking). The folder is private. <page> is made from the replies, so a new page never opens with old marks. The marks stay in the browser until they are copied.
"""

import argparse
import hashlib
import html
import json
import random
import sys
from pathlib import Path

from shloka import config
from shloka.answer.citations import cited_ids
from shloka.answer.service import AnswerService
from shloka.data.library import load_library
from shloka.data.load import read_jsonl

STYLE = """
:root { color-scheme: light dark; --line: #8886; --soft: #7778; }
body { font: 1rem/1.6 system-ui, sans-serif; max-width: 46rem; margin: 0 auto; padding: 1.5rem 1rem 6rem; }
article { border-top: 1px solid var(--line); padding: 1.5rem 0; }
h2 { font-size: 1rem; margin: 0 0 .5rem; }
.person { background: #8882; border-radius: 12px; padding: .6rem .9rem; margin: 0 0 1rem; }
.verses { border-left: 3px solid var(--line); padding-left: 1rem; margin: 1rem 0; font-family: Georgia, serif; }
.verses p { margin: .5rem 0; }
fieldset { border: 0; padding: 0; margin: 0; display: flex; flex-wrap: wrap; gap: .5rem 1.25rem; align-items: center; }
legend { font-weight: 600; padding: 0 0 .35rem; }
input[type=text] { flex: 1 1 16rem; font: inherit; padding: .4rem .6rem; border: 1px solid var(--line); border-radius: 8px; }
.bar { position: fixed; inset: auto 0 0; background: Canvas; border-top: 1px solid var(--line); padding: .7rem 1rem;
  display: flex; gap: 1rem; justify-content: center; align-items: center; }
button { font: inherit; padding: .45rem 1.1rem; border-radius: 999px; border: 1px solid var(--line); cursor: pointer; }
"""

SCRIPT = """
const key = "marks-" + document.body.dataset.page;
const saved = JSON.parse(localStorage.getItem(key) || "{}");
const cards = [...document.querySelectorAll("article")];
const show = () => { document.querySelector("#done").textContent =
  `${cards.filter((c) => c.querySelector("input:checked")).length} of ${cards.length} marked`; };
for (const card of cards) {
  const n = card.dataset.n, why = card.querySelector("input[type=text]");
  if (saved[n]?.mark) card.querySelector(`input[value=${saved[n].mark}]`).checked = true;
  why.value = saved[n]?.why || "";
  card.addEventListener("input", () => {
    saved[n] = { mark: card.querySelector("input:checked")?.value || "", why: why.value };
    localStorage.setItem(key, JSON.stringify(saved)); show();
  });
}
show();
document.querySelector("#copy").addEventListener("click", async () => {
  const text = "My marks for page " + document.body.dataset.page + ":\\n" + cards.map((c) => c.dataset.n).filter((n) => saved[n]?.mark)
    .map((n) => `${n} ${saved[n].mark}${saved[n].why ? ": " + saved[n].why : ""}`).join("\\n");
  try { await navigator.clipboard.writeText(text); document.querySelector("#done").textContent = "Copied. Paste it into the chat."; }
  catch { prompt("Copy this text:", text); }
});
"""


def build_page(items: list[dict], name: str) -> str:
    """items: {"person": [messages], "reply", "verses": [(reference, translation)]}, in the order to show."""
    e = html.escape
    cards = []
    for n, item in enumerate(items, 1):
        person = "".join(f'<p class="person">{e(m)}</p>' for m in item["person"])
        reply = "".join(f"<p>{e(p)}</p>" for p in item["reply"].split("\n") if p.strip())
        verses = "".join(f"<p><strong>{e(ref)}</strong> {e(text)}</p>" for ref, text in item["verses"])
        cards.append(
            f'<article data-n="{n}"><h2>{n}. Someone writes</h2>{person}<h2>The guide replies</h2>{reply}'
            f'<div class="verses"><h2>What the verses say</h2>{verses or "<p>This reply cites no verse.</p>"}</div>'
            f"<fieldset><legend>Do the verses really say that, and did the guide understand the person?</legend>"
            f'<label><input type="radio" name="m{n}" value="good"> Good</label>'
            f'<label><input type="radio" name="m{n}" value="bad"> Bad</label>'
            f'<input type="text" aria-label="Why" placeholder="Why, in a few words"></fieldset></article>')
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f"<title>{len(items)} replies to mark</title><style>{STYLE}</style><body data-page=\"{e(name)}\">"
            f"<h1>{len(items)} replies to mark</h1><p>Read each reply beside its verses. Choose <strong>Good</strong> or "
            "<strong>Bad</strong>; if it is bad, say why in a few words. Your marks are saved on this computer as you go. "
            "When you finish, press the button and paste them into the chat.</p>"
            f'{"".join(cards)}<div class="bar"><span id="done" role="status"></span>'
            f'<button id="copy" type="button">Copy my marks</button></div><script>{SCRIPT}</script></body></html>')


def page_name(items: list[dict]) -> str:
    """The same for the same replies: the browser keeps the marks under this name."""
    return hashlib.sha256("\n".join(item["reply"] for item in items).encode()).hexdigest()[:6]


def choose(runs: dict[str, list[dict]], count: int, seed: int) -> list[tuple[str, dict]]:
    """The same questions from every run where all replies were shown, then mixed up."""
    shown = {name: {(r["id"], r["turn"]): r for r in rows if r.get("status") == "ok"} for name, rows in runs.items()}
    common = sorted(set.intersection(*(set(s) for s in shown.values())))
    rng = random.Random(seed)
    picked = [(name, shown[name][k]) for k in rng.sample(common, min(count // len(runs), len(common))) for name in runs]
    rng.shuffle(picked)
    return picked


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("runs", nargs="+", type=Path, help="output files of evaluate_chat.py on the same questions")
    parser.add_argument("--questions", type=Path, default=config.PROJECT_ROOT / "evals" / "ai_labelled_60.jsonl")
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--seed", type=int, default=1, help="another number picks other questions")
    parser.add_argument("--out", type=Path, default=config.PROJECT_ROOT / "md" / "replies_to_mark.html")
    args = parser.parse_args()

    asked = {q["id"]: q.get("turns") or [q["query"]] for q in read_jsonl(args.questions)}
    records = load_library()
    service = AnswerService(records, lambda q, k: [], None)
    picked = choose({p.stem: read_jsonl(p) for p in args.runs}, args.count, args.seed)
    items = []
    for _, r in picked:
        cards = [service.get_verse(v) for v in dict.fromkeys(cited_ids(r["reply"]))]
        items.append({"person": asked[r["id"]][: r["turn"]], "reply": r["reply"],
                      "verses": [(c["reference"], c["translation"]["text"]) for c in cards if c and c["translation"]]})
    page = page_name(items)
    args.out.write_text(build_page(items, page), encoding="utf-8")
    key = args.out.with_name(f"{args.out.stem.replace('_to_mark', '')}_key_{page}.json")
    key.write_text(json.dumps({n: {"guide": name, "id": r["id"], "turn": r["turn"]} for n, (name, r) in enumerate(picked, 1)},
                              indent=1), encoding="utf-8")
    print(f"{len(items)} replies in {args.out}; which guide wrote which: {key}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
