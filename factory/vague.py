"""Tell a specific statement from a general phrase. It cannot tell whether a statement is true."""

import re

FILLER = frozenset("""
a an the this that these those it its is are was were be been being has have had do does did not no and or but if
when then than so of in on at to for from by with without as into about between there here which who what where all
any some every each both other another same such very more most less can could may might must should would will shall
never always often sometimes again instead only also just still now already yet e.g i.e etc

add adds added adding make makes use uses used using ensure ensures handle handles handled handling improve improves
fix fixes fixed change changes changed update updates updated correct corrects corrected correctly proper properly
appropriate appropriately consider needed necessary required requires better good bad match matches matched mismatch
mismatched wrong incorrect incorrectly invalid valid unexpected expected unhandled missing broken different certain
various specific general possible potential potentially properly happens happen occurs occur works work

result results output outputs input inputs value values behavior behaviour case cases edge boundary condition
conditions scenario scenarios situation situations state error errors exception exceptions failure failures fail fails
failed failing issue issues problem problems bug bugs code function functions method file files line lines test tests
testing tested assertion assertions assert asserts check checks logic implementation system thing things something
anything data requirement requirements criterion criteria handler module class branch path call caller block parameter
argument variable field prevent prevents avoid avoids regression regressions coverage cover covers
""".split())

UNSURE = re.compile(r"\b(?:may|might|could) (?:\w+ )?(?:fail|break|pass)\b"
                    r"|\bpass(?:es)? or fails?\b|\bfails? or pass(?:es)?\b", re.I)
PHRASES = re.compile(
    UNSURE.pattern + r"|\bmismatch|\ba match\b|\b(?:wrong|incorrect|unexpected|invalid) (?:result|value|output|outcome|behaviou?r)"
    r"|\b(?:edge|boundary)[ -](?:case|input|value|condition)s?\b"
    r"|\bhandl(?:e|es|ing) (?:the |this |all |any )?(?:failure|error|exception|case)s?\b|\berror handling\b"
    r"|\badd (?:an? |the |more |some )?(?:\w+ )?(?:assertion|test|check)s?\b|\bas needed\b|\bwhere appropriate\b", re.I)

# A path is one name. A quoted sign such as '@', or one that stands alone, is a value.
TOKEN = re.compile(r"''|\"\"|'[^\w\s']{1,3}'|\"[^\w\s\"]{1,3}\"|\[\]|\{\}|\d+(?:\.\d+)?|[<>=!]=|[<>]"
                   r"|(?<!\S)(?![-–—.,;:?!/()]+(?!\S))[^\w\s]{1,3}(?!\S)"
                   r"|[^\W\d][\w.-]*(?:/[\w.-]+)+|[^\W\d][\w.]*(?:-[\w.]+)*\(?")


def is_name(token):
    """A name of code or a file. It locates something but does not say what happens."""
    if "/" in token and token[0] not in "'\"":
        return True
    if token[0].isdigit() or token[0] in "'\"" or re.search(r"(?:Error|Exception|Timeout|Interrupt)$", token):
        return False
    return bool(re.search(r"[_.(]|[a-z][A-Z]", token))


def vague(text, *, short=False):
    """True if nothing is left after removing general words. A name alone does not make a phrase specific."""
    if short and not re.search(r"\w", text):
        # A sign such as @ can be the exact value.
        return not text.strip(" .?!…-–—")
    # A quoted text is an exact value, even if it looks like a name of code.
    literal = short and re.fullmatch(r"'[^']+'|\"[^\"]+\"", text.strip())
    names, details = 0, 0
    for token in TOKEN.findall(text):
        token = token.rstrip(".")
        if all(part in FILLER for part in token.rstrip("(").casefold().split("-")):
            continue
        if is_name(token) and not literal:
            names += 1
        else:
            details += 1
    if PHRASES.search(text):
        return details < 2
    return not details or names + details < (1 if short else 2)
