import hashlib
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


# One problem a check found, with the evidence a person needs to judge it.
@dataclass
class Finding:
    code: str
    message: str
    evidence: dict
    page_id: int | None = None
    severity: str = "error"
    key: str = ""   # what makes this "the same problem" next time (e.g. the box and its text)

    def fingerprint(self) -> str:
        raw = json.dumps([self.code, self.page_id, self.key], ensure_ascii=False)
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


# Everything a check may look at for one translation.
@dataclass
class CheckContext:
    translation: dict
    original_lang: str
    pages: list[dict]                 # id, position, image_url, cleaned_url
    blocks: list[dict]                # page_id, x, y, w, h, text, font_size
    glossary: list[dict] = field(default_factory=list)
    measurements: list[dict] = field(default_factory=list)   # overflow numbers measured in the browser
    upload_dir: str = ""

    @property
    def lang(self) -> str:
        return self.translation["lang"]


def box_key(block: dict) -> str:
    return f"{round(block['x'])},{round(block['y'])}:{block['text'][:60]}"


def box_evidence(block: dict) -> dict:
    return {"box": {k: round(float(block[k]), 2) for k in ("x", "y", "w", "h")}, "text": block["text"],
            "font_size": block.get("font_size")}


# Interface for the automatic checks (like the meal rules in Smart Grocer).
# Every check MUST explain itself: each Finding carries its evidence and a plain message.
class TranslationCheck(ABC):
    code = ""
    title = ""
    severity = "error"
    explanation = ""   # shown next to every flag: what the check looks for and how
    needs_browser = False   # True if it only works with measurements sent by the editor

    @abstractmethod
    def run(self, ctx: CheckContext) -> list[Finding]:
        pass

    def finding(self, message: str, evidence: dict, page_id: int | None = None, key: str = "") -> Finding:
        return Finding(self.code, message, evidence, page_id, self.severity, key)
