"""One page per life situation (/topics/<slug>), so people searching for "Bhagavad Gita on anger"
land on the verses directly. Server-rendered HTML: works without JavaScript and can be indexed.

Rules for the verse lists: Krishna's words only; nothing from safety.bias.SENSITIVE_VERSES; every
verse must have a usable English translation (checked in tests/test_topics.py). The pages show
verses only, no generated text, and the intro line says what the page contains, not what it means.
"""

import re
from dataclasses import dataclass
from html import escape


@dataclass(frozen=True)
class TopicPage:
    slug: str
    title: str
    verses: tuple[str, ...]


TOPIC_PAGES = (
    TopicPage("anger", "Anger", ("BG2.62", "BG2.63", "BG16.21", "BG2.56", "BG5.26")),
    TopicPage("grief", "Grief and loss", ("BG2.13", "BG2.20", "BG2.22", "BG2.27", "BG2.14")),
    TopicPage("worry-about-results", "Worry about results", ("BG2.47", "BG2.48", "BG2.38", "BG2.50", "BG18.66")),
    TopicPage("restless-mind", "A restless mind", ("BG6.5", "BG6.6", "BG6.26", "BG6.35", "BG6.17")),
    TopicPage("envy", "Envy and comparison", ("BG12.13", "BG12.14", "BG12.15", "BG2.71", "BG3.35")),
    TopicPage("duty", "Duty and hard choices", ("BG3.35", "BG3.8", "BG3.19", "BG2.47", "BG2.38")),
    TopicPage("feeling-alone", "Feeling alone", ("BG6.30", "BG9.22", "BG9.29", "BG18.65", "BG13.28")),
    TopicPage("fear", "Fear", ("BG2.20", "BG4.10", "BG2.40", "BG18.66")),
    TopicPage("cravings", "Desire and cravings", ("BG3.37", "BG3.39", "BG2.64", "BG2.70", "BG6.17")),
)
TOPICS_BY_SLUG = {t.slug: t for t in TOPIC_PAGES}

_DIGITS = str.maketrans("0123456789", "०१२३४५६७८९")


def _sanskrit(card: dict) -> str:
    body = re.sub(r"\|\|[^|]*\|\|\s*$", "", card["sanskrit"]).replace("||", "॥").replace("|", "।").strip()
    number = f"{card['chapter']}.{card['verse']}".translate(_DIGITS)
    return f'<p class="sanskrit" lang="sa">{escape(body)} <span class="marker">॥ {number} ॥</span></p>'


def _verse(card: dict) -> str:
    ref = f"Bhagavad Gita {card['chapter']}.{card['verse']}"
    translit = re.sub(r"\|\|[^|]*\|\|\s*$", "", card["transliteration"]).strip()
    t = card["translation"]
    return (
        f'<article class="verse" id="{escape(card["verse_id"])}">'
        f'<p class="speaker">{ref}, spoken by Krishna</p>'
        f"{_sanskrit(card)}"
        f'<p class="transliteration" lang="sa-Latn">{escape(translit)}</p>'
        f'<p class="translation">{escape(t["text"])}</p>'
        f'<p class="translator">Translation: {escape(t["translator"])}</p>'
        f'<p class="translator"><a href="/#/verse/{escape(card["verse_id"])}">Read this verse in context</a></p>'
        "</article>"
    )


def _page(title: str, description: str, canonical: str, body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(title)}</title>
  <meta name="description" content="{escape(description)}">
  <link rel="canonical" href="{escape(canonical)}">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Literata:ital,opsz,wght@0,7..72,400;0,7..72,600;1,7..72,400&family=Tiro+Devanagari+Sanskrit:ital@0;1&display=swap">
  <link rel="stylesheet" href="/styles.css">
</head>
<body>
  <a class="skip" href="#main">Skip to content</a>
  <header class="site">
    <a class="wordmark" href="/" lang="sa">श्लोक <span lang="en">Shloka</span></a>
  </header>
  <main id="main" tabindex="-1">
{body}
  </main>
  <footer class="site">
    <p>Verses from the Bhagavad Gita, in Sanskrit with an English translation. Shloka is not a guru and not a substitute for medical or mental-health care.</p>
  </footer>
</body>
</html>
"""


def render_topic(topic: TopicPage, cards: list[dict], base_url: str = "") -> str:
    body = (
        f'    <section class="topic"><h1>What the Bhagavad Gita says about {escape(topic.title.lower())}</h1>\n'
        f'    <p class="lede">Verses where Krishna speaks to this, in Sanskrit with an English translation.</p>\n'
        + "\n".join("    " + _verse(c) for c in cards)
        + '\n    <p class="topic-ask"><a href="/">Describe what you\'re going through in your own words</a></p>'
        + f'\n    <nav class="topic-list" aria-label="Other topics">{_topic_links(exclude=topic.slug)}</nav></section>'
    )
    return _page(
        f"Bhagavad Gita on {topic.title.lower()}: verses | Shloka",
        f"Bhagavad Gita verses where Krishna speaks about {topic.title.lower()}, in Sanskrit with English translation.",
        f"{base_url}/topics/{topic.slug}",
        body,
    )


def render_topic_index(base_url: str = "") -> str:
    body = (
        '    <section class="topic"><h1>Bhagavad Gita verses by topic</h1>\n'
        f'    <nav class="topic-list" aria-label="Topics">{_topic_links()}</nav></section>'
    )
    return _page("Bhagavad Gita verses by topic | Shloka",
                 "Bhagavad Gita verses grouped by what you're going through: anger, grief, worry, fear and more.",
                 f"{base_url}/topics/", body)


def _topic_links(exclude: str | None = None) -> str:
    items = "".join(f'<li><a href="/topics/{t.slug}">{escape(t.title)}</a></li>'
                    for t in TOPIC_PAGES if t.slug != exclude)
    return f"<ul>{items}</ul>"


def render_sitemap(base_url: str) -> str:
    urls = [f"{base_url}/", f"{base_url}/topics/"] + [f"{base_url}/topics/{t.slug}" for t in TOPIC_PAGES]
    entries = "".join(f"<url><loc>{escape(u)}</loc></url>" for u in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</urlset>'
