"""Answer feedback ("Did these verses help?"), appended to a JSON-lines file.

Privacy: no question text, no IP address, no time of day; only the date, the answer type,
the verse ids shown, the guidance topic (if any) and yes/no.
"""

import datetime
import json
import threading
from pathlib import Path

from pydantic import BaseModel, Field

MAX_VERSES = 10


class FeedbackRequest(BaseModel):
    helpful: bool
    verse_ids: list[str] = Field(default_factory=list, max_length=MAX_VERSES)
    answer_type: str = Field(default="answer", max_length=20)
    guidance_topic: str | None = Field(default=None, max_length=40)


class FeedbackLog:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()

    def record(self, item: FeedbackRequest, known_verses: set[str]) -> None:
        row = {
            "date": datetime.datetime.now(datetime.UTC).date().isoformat(),
            "helpful": item.helpful,
            "answer_type": item.answer_type,
            "verse_ids": [v for v in item.verse_ids if v in known_verses],
            "guidance_topic": item.guidance_topic,
        }
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(row) + "\n")
