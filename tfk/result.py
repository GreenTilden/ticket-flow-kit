"""Three-state results and the exit codes every command shares.

A check never reports a pass because it had nothing to look at. When the
input is missing or unreadable, the answer is COULD_NOT_CHECK, not PASS.
"""

EXIT_OK = 0          # the command ran; any check it made passed
EXIT_FAIL = 1        # a check ran and found a problem (or a refusal, like `q close`)
EXIT_USAGE = 2       # bad arguments or bad input files; fix the input and re-run
EXIT_UNCHECKED = 3   # the check could not run, so it neither passed nor failed

PASS = "pass"
FAIL = "fail"
COULD_NOT_CHECK = "could-not-check"

EXIT_FOR = {PASS: EXIT_OK, FAIL: EXIT_FAIL, COULD_NOT_CHECK: EXIT_UNCHECKED}


class UsageError(Exception):
    """Bad input. The message names the cause and the next action."""
