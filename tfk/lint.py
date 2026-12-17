"""`q lint`: catch a reference with stray whitespace around it in a text field.

In the flow format, a text field can pull a value from an earlier step with
a reference written {{step_id.field}}. A builder UI shows the reference as a
chip, so a space typed before or after it is invisible there. At run time
the space is sent with the value, and an exact-match lookup on the other
side finds nothing.

The check reads every text field in `params` and `label`. A field fails when
it contains a reference and its value has leading or trailing whitespace.
"""

import json
import re

from .result import COULD_NOT_CHECK, FAIL, PASS

REF_RE = re.compile(r"\{\{([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)\}\}")


def _show(value):
    return json.dumps(value)


def check_data(data):
    """Return (state, findings, ref_count) for one parsed artifact."""
    steps = data.get("steps") if isinstance(data, dict) else None
    if not isinstance(steps, list):
        return COULD_NOT_CHECK, ["no 'steps' list, so this is not a flow artifact. Fix the file."], None
    findings, refs = [], 0
    for step in steps:
        if not isinstance(step, dict):
            continue
        sid = step.get("id", "?")
        fields = [("label", step.get("label"))]
        params = step.get("params", {})
        if isinstance(params, dict):
            fields += [(f"params.{k}", v) for k, v in params.items()]
        for name, value in fields:
            if not isinstance(value, str) or not REF_RE.search(value):
                continue
            refs += 1
            if value != value.strip():
                where = []
                if value != value.lstrip():
                    where.append("leading")
                if value != value.rstrip():
                    where.append("trailing")
                findings.append(
                    f"step {sid}, {name}: {' and '.join(where)} whitespace around a reference: {_show(value)}. "
                    f"Use {_show(value.strip())}."
                )
    if refs == 0:
        return COULD_NOT_CHECK, ["no {{step.field}} references in any text field, so there is nothing to check."], 0
    return (FAIL if findings else PASS), findings, refs


def check_file(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return COULD_NOT_CHECK, [f"{path} does not exist. Check the path."], None
    except json.JSONDecodeError as exc:
        return COULD_NOT_CHECK, [f"{path} is not valid JSON (line {exc.lineno}). Fix the syntax."], None
    except UnicodeDecodeError:
        return COULD_NOT_CHECK, [f"{path} is not UTF-8 text. Save it as UTF-8."], None
    except OSError as exc:
        return COULD_NOT_CHECK, [f"{path} could not be read ({exc.strerror}). Check the path."], None
    return check_data(data)


def overall(results):
    """Fold per-file (state, refs) into one verdict.

    fail when any file failed. could-not-check when any file was unreadable (refs is None),
    or when no file had a reference at all. Otherwise pass: a file with no references
    does not drag the verdict down while another file was checked and passed."""
    states = [s for s, _ in results]
    if FAIL in states:
        return FAIL
    if any(refs is None for _, refs in results):
        return COULD_NOT_CHECK
    return PASS if any(refs for _, refs in results) else COULD_NOT_CHECK
