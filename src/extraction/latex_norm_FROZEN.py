import re


def nl(s):
    s = s.replace("\u2212", "-").replace("&", "").replace("\\colon", ":")
    s = re.sub(r"\\tag\s*\{[^}]*\}", "", s)                    # equation numbers
    s = re.sub(r"\\begin\{array\}\{\w\}|\\end\{array\}", "", s)
    s = re.sub(r"\\(left|right|displaystyle|quad|,|;|!)", "", s)
    s = re.sub(r"\\(mathrm|text|mathit|operatorname|boldsymbol)\s*\{([^}]*)\}", r"\2", s)
    s = s.replace("\\varepsilon", "\\epsilon")
    s = s.replace("\\overrightarrow", "\\vec").replace("\\overline", "\\vec")
    s = s.replace("\\dfrac", "\\frac").replace("\\tfrac", "\\frac")
    s = re.sub(r"\\ ", "", s)
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"^\([a-z]\)", "", s)
    s = re.sub(r"\{\{([^{}]*)\}\}", r"{\1}", s)
    return re.sub(r"\{(\w)\}", r"\1", s)


def expand(forms):
    """Candidates a tool offers: each formula, its line-break pieces, and neighbour pairs."""
    out = []
    for i, c in enumerate(forms):
        out.append(nl(c))
        out.extend(nl(p) for p in re.split(r"\\\\", c))
        if i + 1 < len(forms):
            out.append(nl(c + forms[i + 1]))     # a formula split across two lines
    return [x for x in out if x]