"""
How each test result counts. The same rules as the ELST workbook's summary card and trackers.

A project edits its own result values (QaResultValue, in the QA settings); a Scheme is that list, and says what each
stored key counts as. BUILTIN is the scheme of a project that has not changed anything.
"""

from plane.db.models.qa import QaResult

PASSED = "passed"
FAILED = "failed"
BLOCKED = "blocked"
EXECUTED = "executed"
NOT_RUN = "not_run"

# the result values every project starts with: key, label, description, counts as, tone, shortcut
BUILTIN_VALUES = [
    (QaResult.PASSED, "Passed", "Worked as expected", PASSED, "green", "p"),
    (QaResult.PASSED_REMARK, "Passed/Remark", "Passed, with a note worth reading", PASSED, "green", "r"),
    (QaResult.FAILED, "Failed", "Differs from the expected result", FAILED, "red", "f"),
    (QaResult.BLOCKED_TEST_DATA, "Blocked/T", "Missing or wrong test data", BLOCKED, "amber", "t"),
    (QaResult.BLOCKED_CORE, "Blocked/C", "A core (back-end) problem", BLOCKED, "amber", "c"),
    (QaResult.BLOCKED_FAILED_CASE, "Blocked/F", "An issue already reported", BLOCKED, "amber", "b"),
    (QaResult.BLOCKED_NOT_IMPLEMENTED, "Blocked/N", "Not implemented yet", BLOCKED, "amber", "n"),
    (QaResult.DEFERRED, "Deferred", "Moved to a later round on purpose", EXECUTED, "gray", "d"),
    (QaResult.NOT_APPLICABLE, "N/A", "Does not apply to this release", EXECUTED, "gray", "a"),
    (QaResult.NOT_EXECUTED, "Not run", "Not run yet", NOT_RUN, "gray", "u"),
]

# values that cannot be deleted nor count as something else: new runs, the defect list and the import rely on them
PROTECTED = {QaResult.PASSED, QaResult.FAILED, QaResult.NOT_EXECUTED}

# the severities every workspace starts with, the categories a case can have
BUILTIN_CATEGORIES = [("critical", "Critical"), ("major", "Major"), ("minor", "Minor"), ("ui", "UI")]

# other spellings the workbook uses, lower-cased, for the import
_ALIASES = {
    "": QaResult.NOT_EXECUTED,
    "not run": QaResult.NOT_EXECUTED,
    "not executed": QaResult.NOT_EXECUTED,
    "passed with remark": QaResult.PASSED_REMARK,
}


def _normal(text):
    key = " ".join(str(text or "").split()).lower()
    return key.replace(" / ", "/").replace("/ ", "/").replace(" /", "/")


class Scheme:
    """
    A workspace's QA vocabulary for runs, import and export. values: its result values in order, as
    [(key, label, counts_as)]; descriptions maps a result key to its text; categories: its severities in order, as
    [(key, name)] (a case's category is one of them).
    """

    def __init__(self, values, descriptions=None, categories=None):
        self.descriptions = dict(descriptions or {})
        self.categories = list(categories or BUILTIN_CATEGORIES)
        self.values = [(key, label, counts_as) for key, label, counts_as in values]
        self.counts_as = {key: counts_as for key, _, counts_as in self.values}
        self.labels = {key: label for key, label, _ in self.values}
        self._parse = {alias: key for alias, key in _ALIASES.items() if key in self.counts_as}
        for key, label, _ in self.values:
            self._parse[_normal(label)] = key
        # the built-in labels still read when a project renamed them (Passed/Remark in an old workbook)
        for key, label, *_ in BUILTIN_VALUES:
            if key in self.counts_as:
                self._parse.setdefault(_normal(label), key)
        self._parse.setdefault("not executed", QaResult.NOT_EXECUTED)

    def kind(self, key):
        return self.counts_as.get(key, NOT_RUN)

    def keys(self, kind):
        return [key for key, _, counts_as in self.values if counts_as == kind]

    def category_label(self, key):
        return dict(self.categories).get(key, "")

    def parse_category(self, text):
        """The severity key for a workbook cell (its name or key, case ignored), or empty."""
        text = " ".join(str(text or "").split()).lower()
        for key, name in self.categories:
            if text in (key.lower(), name.lower()):
                return key
        return ""

    def label(self, key):
        return self.labels.get(key, "")

    def parse(self, text):
        """The result key for a workbook cell, or None when the text is not a known result."""
        return self._parse.get(_normal(text))


BUILTIN = Scheme(
    ((key, label, counts_as) for key, label, _, counts_as, *_ in BUILTIN_VALUES),
    {key: description for key, _, description, *_ in BUILTIN_VALUES},
)


def parse_result_label(text, scheme=None):
    return (scheme or BUILTIN).parse(text)


def empty_counts():
    return {
        "total": 0,
        "executed": 0,
        "passed": 0,
        "failed": 0,
        "blocked": 0,
        "deferred": 0,
        "not_applicable": 0,
        "not_run": 0,
        "passed_remark": 0,
        # blocked results by their key (Blocked/T, Blocked/C ...)
        "blocked_reasons": {},
        # every result by its key
        "by_result": {},
    }


def add_result(counts, result, n=1, scheme=None):
    """Add n results of one value to a counts dict made by empty_counts."""
    kind = (scheme or BUILTIN).kind(result)
    counts["total"] += n
    counts["by_result"][result] = counts["by_result"].get(result, 0) + n
    if kind == PASSED:
        counts["passed"] += n
        counts["executed"] += n
        if result == QaResult.PASSED_REMARK:
            counts["passed_remark"] += n
    elif kind == FAILED:
        counts["failed"] += n
        counts["executed"] += n
    elif kind == BLOCKED:
        counts["blocked"] += n
        counts["blocked_reasons"][result] = counts["blocked_reasons"].get(result, 0) + n
    elif kind == EXECUTED:
        counts["executed"] += n
        if result == QaResult.DEFERRED:
            counts["deferred"] += n
        elif result == QaResult.NOT_APPLICABLE:
            counts["not_applicable"] += n
    else:
        counts["not_run"] += n
    return counts


def finish_counts(counts):
    """Add the rates: executed out of all cases, passed out of executed."""
    total, executed = counts["total"], counts["executed"]
    counts["executed_pct"] = round(executed * 100 / total, 1) if total else 0.0
    counts["pass_rate"] = round(counts["passed"] * 100 / executed, 1) if executed else 0.0
    return counts
