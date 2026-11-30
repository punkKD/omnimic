# The translation pipeline, in order. Clean is optional (it can be skipped).
STAGES = ["clean", "translate", "typeset", "proofread", "qc"]

# stages where the text boxes can be edited
BLOCK_STAGES = {"translate", "typeset", "proofread"}

# a crew must cover these to win a claim (clean is optional)
REQUIRED_STAGES = ["translate", "typeset", "proofread", "qc"]

# translation statuses in which the crew can still work on it
OPEN_STATUSES = ("draft", "rejected")
