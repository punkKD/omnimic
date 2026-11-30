# A write broke a database rule, e.g. a username that's already taken or a second live
# claim for the same series and language. Managers catch it and explain it to the user.
class ConstraintError(Exception):
    pass
