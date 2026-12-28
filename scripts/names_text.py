"""THE way a list is said to the student: the first n items, then "and N more" (E2E 20/12 #5). Never a bare "..." after a list: a cut
label turned it into "... ..." and a sentence after it into "....". Every student-facing list that used to end in " ..." calls names_list.
The UI has the same rule in ui/js/core.js namesList."""


def names_list(items, n=4, sep=", "):
    """"U2, J1, C1, C2 and 7 more". Items are said as text, empty ones dropped; an item's own trailing period is dropped so a sentence that
    goes on after the list never reads "..". n < 1 is taken as 1."""
    items = [str(x).strip().rstrip(".") for x in items or [] if str(x).strip()]
    n = max(1, int(n or 1))
    if len(items) <= n:
        return sep.join(items)
    return sep.join(items[:n]) + f" and {len(items) - n} more"


def sentence(text):
    """Text that ends in exactly one period: "a and 3 more" -> "a and 3 more.", "done." stays "done.", "done.." -> "done."."""
    t = str(text or "").rstrip()
    while t.endswith(".."):
        t = t[:-1]
    return t if not t or t.endswith((".", "!", "?", ":")) else t + "."
