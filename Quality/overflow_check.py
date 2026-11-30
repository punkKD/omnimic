from Quality.check import CheckContext, TranslationCheck, box_evidence, box_key


# Text that doesn't fit its box. Measured in the browser, with the same fonts readers get,
# so the numbers match what a reader would actually see.
class OverflowCheck(TranslationCheck):
    code = "overflow"
    title = "Text doesn't fit its box"
    explanation = ("The editor draws each box at the reader's page width and measures how tall the text "
                   "really is. If it's taller than the box (by more than 2px), the end of the text is cut off.")
    TOLERANCE_PX = 2
    needs_browser = True

    def run(self, ctx: CheckContext):
        out = []
        by_id = {b["id"]: b for b in ctx.blocks}
        for m in ctx.measurements:
            block = by_id.get(m.get("block_id"))
            if not block:
                continue
            needed, available = float(m.get("needed_px", 0)), float(m.get("available_px", 0))
            if needed - available <= self.TOLERANCE_PX:
                continue
            line = float(m.get("line_px") or 0) or 1
            out.append(self.finding(
                f"Needs about {needed:.0f}px of height but the box is {available:.0f}px tall "
                f"({needed / line:.0f} lines vs room for {max(available // line, 0):.0f}) at {block['font_size']:.0f}px.",
                {**box_evidence(block), "needed_px": round(needed), "available_px": round(available),
                 "measured_width_px": m.get("page_width_px")},
                block["page_id"], box_key(block)))
        return out
