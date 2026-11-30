from Quality.check import CheckContext, TranslationCheck, box_evidence, box_key


# Names and terms spelled differently from the series glossary (e.g. Aria as 艾丽娅 instead of 艾莉亚).
class GlossaryCheck(TranslationCheck):
    code = "glossary"
    title = "Doesn't match the glossary"
    explanation = ("The crew and creator keep a glossary of agreed names and terms. This flags any box that "
                   "uses one of the spellings listed as wrong for a term.")

    def run(self, ctx: CheckContext):
        out = []
        for term in ctx.glossary:
            variants = [v.strip() for v in term["wrong_variants"].split(",") if v.strip()]
            for block in ctx.blocks:
                text = block["text"]
                for v in variants:
                    if v.lower() in text.lower():
                        out.append(self.finding(
                            f"Uses “{v}” for {term['source_term']}; the glossary says “{term['translation']}”.",
                            {**box_evidence(block), "found": v, "expected": term["translation"],
                             "source_term": term["source_term"]},
                            block["page_id"], f"{box_key(block)}|{v}"))
        return out
