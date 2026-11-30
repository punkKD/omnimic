import os
import uuid

from Quality.check import CheckContext, TranslationCheck

try:
    from PIL import Image, ImageChops
except ImportError:   # Pillow missing: the check simply doesn't run
    Image = None


# A cleaned page should only differ from the original where the text was. This compares
# the two pixel by pixel, ignores everything under the text boxes, and saves a picture of
# whatever else changed (in red) as the evidence.
class ArtChangedCheck(TranslationCheck):
    code = "art_changed"
    title = "Cleaning changed the art"
    explanation = ("Compares each cleaned page with the original, ignoring the areas under the text boxes "
                   "(plus a small margin). Anything else that changed is painted red in the evidence image. "
                   "Only works for PNG/JPG/WebP pages.")
    PIXEL_THRESHOLD = 40        # how different (0-255) a pixel must be to count as changed
    CHANGED_SHARE = 0.005       # flag if more than 0.5% of the art outside the boxes changed
    MARGIN = 3.0                # % of the page added around each box
    RASTER = {".png", ".jpg", ".jpeg", ".webp"}

    def run(self, ctx: CheckContext):
        if Image is None or not ctx.upload_dir:
            return []
        out = []
        for page in ctx.pages:
            cleaned, original = page.get("cleaned_url"), page.get("original_url")
            if not cleaned or not original:
                continue
            paths = [self.__local(ctx, u) for u in (original, cleaned)]
            if not all(paths):
                continue
            finding = self.__compare(ctx, page, *paths)
            if finding:
                out.append(finding)
        return out

    def __local(self, ctx: CheckContext, url: str) -> str | None:
        name = url.rsplit("/", 1)[-1]
        path = os.path.join(ctx.upload_dir, name)
        return path if os.path.splitext(name)[1].lower() in self.RASTER and os.path.exists(path) else None

    def __compare(self, ctx, page, original_path, cleaned_path):
        original = Image.open(original_path).convert("RGB")
        cleaned = Image.open(cleaned_path).convert("RGB").resize(original.size)
        diff = ImageChops.difference(original, cleaned).convert("L").point(lambda v: 255 if v > self.PIXEL_THRESHOLD else 0)
        mask = Image.new("L", original.size, 255)   # 255 = art we care about
        w, h = original.size
        for b in (b for b in ctx.blocks if b["page_id"] == page["id"]):
            x0 = max(0, (b["x"] - self.MARGIN) / 100 * w); y0 = max(0, (b["y"] - self.MARGIN) / 100 * h)
            x1 = min(w, (b["x"] + b["w"] + self.MARGIN) / 100 * w); y1 = min(h, (b["y"] + b["h"] + self.MARGIN) / 100 * h)
            mask.paste(0, (int(x0), int(y0), int(x1), int(y1)))
        changed = ImageChops.multiply(diff, mask)
        total = w * h
        art_pixels = total - mask.histogram()[0]          # histogram()[0] = pixels that are 0 (masked out)
        changed_pixels = total - changed.histogram()[0]
        share = changed_pixels / art_pixels if art_pixels else 0
        if share <= self.CHANGED_SHARE:
            return None
        evidence_img = Image.blend(original, Image.new("RGB", original.size, (40, 40, 40)), 0.4)
        evidence_img.paste((255, 40, 40), mask=changed)
        name = f"evidence_{uuid.uuid4().hex}.png"
        os.makedirs(ctx.upload_dir, exist_ok=True)
        evidence_img.save(os.path.join(ctx.upload_dir, name))
        return self.finding(
            f"{share:.1%} of the art outside the text boxes changed during cleaning (red in the evidence image).",
            {"changed_share": round(share, 4), "changed_pixels": changed_pixels,
             "evidence_image": f"/static/uploads/{name}", "page_number": page["position"] + 1},
            page["id"], f"art{page['id']}:{page['cleaned_url']}")
