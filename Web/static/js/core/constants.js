// Labels and fixed lists used across screens.
export const GENRES = ["fantasy", "romance", "action", "comedy", "drama", "slice of life", "horror", "sci-fi", "other"];
export const STAGE_INFO = {
  clean: { label: "Clean", tip: "Optional. Upload text-free versions of the pages, or skip — the text boxes cover the bubbles anyway." },
  translate: { label: "Translate", tip: "Drag across each speech bubble to cover it, then type the translation." },
  typeset: { label: "Typeset", tip: "Make it look right: resize boxes (delete and redraw) and use A− / A+ so the text fits." },
  proofread: { label: "Proofread", tip: "Read every box. Fix spelling, grammar and tone." },
  qc: { label: "Quality check", tip: "Final look as a reader would see it. Pass it, or send it back to an earlier stage." },
};
export const RATING_TAGS = { confusing: "Confusing", typos: "Typos", unnatural: "Unnatural", hard_to_read: "Hard to read", missing_text: "Missing text" };
export const MODE_LABEL = { team: "Teams only", individuals: "Individuals only", either: "Teams or individuals" };
export const STAGES_ORDER = ["clean", "translate", "typeset", "proofread", "qc"];
