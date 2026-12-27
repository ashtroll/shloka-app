"""Download the sources for scripts/build_scriptures.py into data/raw/ (skips files already there).

    python scripts/download_scriptures.py

Sources (all by Indian translators; see md/LEGAL.md):
  Paramananda's Upanishads      Project Gutenberg 3283
  Vivekananda's Yoga Sutras     Wikisource, Complete Works vol. 1 (Raja-Yoga), four chapters
  M.N. Dutt's Ramayana          Hugging Face dataset rahular/itihasa
  Ramayana verse numbers        github.com/bhavykhatri/DharmicData (Sanskrit only is used)
"""

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from shloka import config

AGENT = {"User-Agent": "shloka-dataset-builder/0.1 (scripture study app)"}
WIKISOURCE_PAGES = {1: "Concentration: Its Spiritual Uses", 2: "Concentration: Its Practice", 3: "Powers",
                    4: "Independence"}
RAMAYANA_KANDAS = ("1_balakanda", "2_ayodhyakanda", "3_aranyakanda", "4_kishkindhakanda", "5_sundarakanda",
                   "6_yudhhakanda", "7_uttarakanda")


WAITS = (5, 15, 45, 90)  # seconds before each new try


def get(url: str) -> bytes:
    """The file at url. A server that is briefly busy (HTTP 429 or 5xx) or out of reach is asked again:
    one such moment used to stop the whole build."""
    for wait in (*WAITS, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=120) as response:
                return response.read()
        except OSError as error:  # includes HTTPError, URLError and timeouts
            for_good = isinstance(error, urllib.error.HTTPError) and error.code < 500 and error.code != 429
            if for_good or wait is None:
                raise
            print(f"{error}; trying again in {wait} s: {url}", flush=True)
            time.sleep(wait)


def fetch(url: str, path: Path) -> None:
    if path.exists() and path.stat().st_size:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(get(url))
    print(f"downloaded {path.relative_to(config.PROJECT_ROOT)}")


def wikisource(title: str, path: Path, first_revision: bool = False) -> None:
    if path.exists() and path.stat().st_size:
        return
    params = ({"action": "query", "prop": "revisions", "titles": title, "rvlimit": 1, "rvdir": "newer",
               "rvprop": "content", "rvslots": "main"} if first_revision else
              {"action": "parse", "page": title, "prop": "wikitext"})
    params.update(format="json", formatversion=2)
    url = "https://en.wikisource.org/w/api.php?" + urllib.parse.urlencode(params)
    data = json.loads(get(url))
    text = (data["query"]["pages"][0]["revisions"][0]["slots"]["main"]["content"] if first_revision
            else data["parse"]["wikitext"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"downloaded {path.relative_to(config.PROJECT_ROOT)}")
    time.sleep(3)  # Wikisource asks automated clients to go slowly


def main() -> int:
    raw = config.RAW_DIR
    fetch("https://www.gutenberg.org/cache/epub/3283/pg3283.txt", raw / "paramananda_upanishads" / "pg3283.txt")
    for n, page in WIKISOURCE_PAGES.items():
        title = f"The Complete Works of Swami Vivekananda/Volume 1/Raja-Yoga/Patanjali's Yoga Aphorisms - {page}"
        wikisource(title, raw / "vivekananda_yoga_sutras" / f"pada{n}.wiki")
        # The first transcription (2007), kept to check today's text against later edits.
        wikisource(title, raw / "vivekananda_yoga_sutras" / f"pada{n}.first.wiki", first_revision=True)
    for kanda in RAMAYANA_KANDAS:
        fetch(f"https://raw.githubusercontent.com/bhavykhatri/DharmicData/main/ValmikiRamayana/{kanda}.json",
              raw / "valmiki_ramayana" / f"{kanda}.json")
    fetch("https://raw.githubusercontent.com/rahular/itihasa/gh-pages/res/mahabharata.json",
          raw / "itihasa_original" / "mahabharata.json")
    for book in range(1, 19):
        fetch(f"https://raw.githubusercontent.com/bhavykhatri/DharmicData/main/Mahabharata/Critical%20Edition/MBh{book:02d}.json",
              raw / "mahabharata_ce" / f"MBh{book:02d}.json")
    from huggingface_hub import hf_hub_download
    for split in ("train", "dev", "test"):
        for lang in ("en", "sn"):
            hf_hub_download("rahular/itihasa", f"{split}.{lang}.csv", repo_type="dataset",
                            local_dir=raw / "itihasa")
    print("all sources present")
    return 0


if __name__ == "__main__":
    sys.exit(main())
