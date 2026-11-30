import re

from Quality.check import CheckContext, TranslationCheck, box_evidence, box_key

# Which writing system each target language should mostly use.
SCRIPTS = {
    "zh": ("Chinese characters", r"[一-鿿]"),
    "ja": ("Japanese characters", r"[぀-ヿ一-鿿]"),
    "ko": ("Hangul", r"[가-힯ᄀ-ᇿ]"),
    "ta": ("Tamil script", r"[஀-௿]"),
}
LATIN = r"[A-Za-z]"
# very common English words: if a box in another language is mostly these, it was probably left untranslated
ENGLISH_WORDS = {"the", "a", "an", "and", "is", "are", "you", "i", "it", "to", "of", "that", "this", "what",
                 "do", "did", "not", "my", "me", "we", "he", "she", "they", "was", "be", "have", "with",
                 "for", "on", "in", "just", "like", "hear", "knows", "once", "fine"}


# Boxes that still look like the original language.
class UntranslatedCheck(TranslationCheck):
    code = "untranslated"
    title = "Looks untranslated"
    explanation = ("For languages with their own script (Chinese, Japanese, Korean, Tamil), flags boxes that are "
                   "mostly Latin letters. When translating from English into a Latin-script language, flags boxes "
                   "where most words are common English words.")

    def run(self, ctx: CheckContext):
        if ctx.lang == ctx.original_lang:
            return []
        out = []
        for block in ctx.blocks:
            text = block["text"]
            letters = [c for c in text if c.isalpha()]
            if len(letters) < 3:
                continue
            if ctx.lang in SCRIPTS:
                name, pattern = SCRIPTS[ctx.lang]
                expected = len(re.findall(pattern, text))
                latin = len(re.findall(LATIN, text))
                if latin / len(letters) >= 0.6 and expected / len(letters) < 0.2:
                    out.append(self.finding(
                        f"{latin / len(letters):.0%} of the letters are Latin; expected mostly {name}.",
                        {**box_evidence(block), "latin_share": round(latin / len(letters), 2),
                         "expected_script": name}, block["page_id"], box_key(block)))
            elif ctx.original_lang == "en" and ctx.lang != "en":
                words = re.findall(r"[A-Za-z']+", text.lower())
                hits = [w for w in words if w in ENGLISH_WORDS]
                if len(words) >= 3 and len(hits) / len(words) >= 0.5:
                    out.append(self.finding(
                        f"{len(hits)} of {len(words)} words are common English words: {', '.join(hits[:6])}.",
                        {**box_evidence(block), "english_words": hits}, block["page_id"], box_key(block)))
        return out
