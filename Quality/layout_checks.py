from Quality.check import CheckContext, TranslationCheck, box_evidence, box_key


# Text set so small that it's hard to read on a phone.
class TinyTextCheck(TranslationCheck):
    code = "tiny_text"
    title = "Text may be too small"
    severity = "warning"
    MIN_PX = 11
    explanation = f"Flags boxes with a font size below {MIN_PX}px, which is hard to read on a phone."

    def run(self, ctx: CheckContext):
        return [self.finding(f"Font size is {b['font_size']:.0f}px; at least {self.MIN_PX}px reads better on phones.",
                             {**box_evidence(b), "min_px": self.MIN_PX}, b["page_id"], box_key(b))
                for b in ctx.blocks if float(b["font_size"]) < self.MIN_PX]


# A page with no text boxes. Often fine (wordless panels), so it's only a warning,
# and the false-alarm button is expected to get used here.
class PageWithoutTextCheck(TranslationCheck):
    code = "page_without_text"
    title = "Page has no text boxes"
    severity = "warning"
    explanation = "Flags pages with no text boxes at all, in case a speech bubble was missed. Wordless pages are fine."

    def run(self, ctx: CheckContext):
        covered = {b["page_id"] for b in ctx.blocks}
        return [self.finding(f"Page {p['position'] + 1} has no text boxes.", {"page_number": p["position"] + 1},
                             p["id"], f"page{p['id']}")
                for p in ctx.pages if p["id"] not in covered]
