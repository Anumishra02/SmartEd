"""Conservative, optional checks for structured scientific answer claims."""
from __future__ import annotations

import ast
from fractions import Fraction
import math
import re

from .rag_metrics import evaluate_rag_answer

NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,15}")
UNITS = {
    "1": (1, (0, 0, 0, 0)), "kg": (1, (1, 0, 0, 0)), "g": (0.001, (1, 0, 0, 0)),
    "m": (1, (0, 1, 0, 0)), "cm": (0.01, (0, 1, 0, 0)), "mm": (0.001, (0, 1, 0, 0)),
    "km": (1000, (0, 1, 0, 0)), "s": (1, (0, 0, 1, 0)), "min": (60, (0, 0, 1, 0)),
    "h": (3600, (0, 0, 1, 0)), "A": (1, (0, 0, 0, 1)), "N": (1, (1, 1, -2, 0)),
    "Pa": (1, (1, -1, -2, 0)), "J": (1, (1, 2, -2, 0)), "W": (1, (1, 2, -3, 0)),
    "Hz": (1, (0, 0, -1, 0)), "C": (1, (0, 0, 1, 1)), "V": (1, (1, 2, -3, -1)),
    "ohm": (1, (1, 2, -3, -2)),
}
FACTOR = re.compile(r"([A-Za-z]+|1)(?:\^(-?[0-9]+))?")
SMILES = re.compile(r"[A-Za-z0-9@+\-\[\]().=#$%:/\\*]{1,120}")


def verify_structure(actual: str, expected: str) -> dict:
    """Compare bounded SMILES inputs for canonical molecular identity."""
    inconclusive = {"method": "canonical_smiles", "status": "inconclusive"}
    if not all(isinstance(value, str) and SMILES.fullmatch(value) for value in (actual, expected)):
        return inconclusive
    try:
        from rdkit import Chem

        molecules = [Chem.MolFromSmiles(value) for value in (actual, expected)]
        if any(molecule is None for molecule in molecules):
            return inconclusive
        left, right = [Chem.MolToSmiles(molecule, isomericSmiles=True) for molecule in molecules]
    except (ImportError, ValueError, RuntimeError):
        return inconclusive
    return {"method": "canonical_smiles", "status": "match" if left == right else "mismatch"}


def _expression(text, sympy):
    """Construct expressions from whitelisted AST nodes and bounded operations."""
    text = text.strip().replace("−", "-").replace("^", "**")
    if not text or len(text) > 160 or not re.fullmatch(r"[A-Za-z0-9_ +*/().-]+", text):
        raise ValueError("Unsupported mathematical notation")
    tree = ast.parse(text, mode="eval")
    if sum(1 for _ in ast.walk(tree)) > 40:
        raise ValueError("Expression is too complex")

    def build(node):
        def bounded(value, degree):
            if value.is_Rational and max(abs(int(value.p)).bit_length(), int(value.q).bit_length()) > 4096:
                raise ValueError("Numeric coefficient is too large")
            return value, degree

        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            if not math.isfinite(node.value) or abs(node.value) > 10**12 or "e" in str(node.value).lower():
                raise ValueError("Numeric literal is outside the supported range")
            return sympy.Rational(str(node.value)), 0
        if isinstance(node, ast.Name) and NAME.fullmatch(node.id) and not node.id.startswith("_"):
            return sympy.Symbol(node.id, real=True), 1
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            value, degree = build(node.operand)
            return (-value if isinstance(node.op, ast.USub) else value), degree
        if not isinstance(node, ast.BinOp):
            raise ValueError("Only arithmetic and named variables are supported")
        left, dl = build(node.left)
        right, dr = build(node.right)
        if isinstance(node.op, (ast.Add, ast.Sub)):
            return bounded(left + right if isinstance(node.op, ast.Add) else left - right, max(dl, dr))
        if isinstance(node.op, ast.Mult) and dl + dr <= 10:
            return bounded(left * right, dl + dr)
        if isinstance(node.op, ast.Div) and dr == 0 and right.is_Rational and right:
            return bounded(left / right, dl)
        if (isinstance(node.op, ast.Pow) and isinstance(node.right, ast.Constant)
                and type(node.right.value) is int and 0 <= right <= 8 and dl * int(right) <= 10
                and (left != 0 or right != 0)):
            return bounded(left**int(right), dl * int(right))
        raise ValueError("Unsupported exponent or denominator")

    return build(tree.body)[0]


def verify_math(actual: str, expected: str) -> dict:
    try:
        import sympy

        if actual.count("=") != expected.count("=") or actual.count("=") > 1:
            return {"method": "symbolic", "status": "inconclusive"}
        if "=" in actual:
            def residual(equation):
                left, right = equation.split("=")
                return sympy.expand(_expression(left, sympy) - _expression(right, sympy))

            a, b = residual(actual), residual(expected)
            if a == 0 and b == 0:
                equivalent = True
            elif not a or not b:
                equivalent = False
            else:
                ratio = sympy.cancel(a / b)
                equivalent = bool(ratio.is_Rational and ratio != 0)
            # Non-proportional polynomials may still have the same solution set.
            variables = a.free_symbols | b.free_symbols
            linear = not variables or all(sympy.Poly(item, *sorted(variables, key=str)).total_degree() <= 1
                                          for item in (a, b))
            state = "verified" if equivalent else "mismatch" if linear else "inconclusive"
        else:
            state = "verified" if sympy.expand(_expression(actual, sympy) - _expression(expected, sympy)) == 0 else "mismatch"
    except (ImportError, ValueError, SyntaxError, TypeError, OverflowError, RecursionError):
        state = "inconclusive"
    return {"method": "symbolic", "status": state}


def parse_unit(text):
    text = text.strip().replace("·", "*").replace(" ", "")
    if not text or len(text) > 50 or text.count("/") > 1:
        raise ValueError("Unsupported unit syntax")
    scale = Fraction(1)
    dimensions = [0] * 4
    for index, group in enumerate(text.split("/")):
        for token in group.split("*"):
            match = FACTOR.fullmatch(token)
            if not match or match[1] not in UNITS or abs(int(match[2] or 1)) > 8:
                raise ValueError("Unsupported unit")
            power = int(match[2] or 1) * (-1 if index else 1)
            factor, units = UNITS[match[1]]
            scale *= Fraction(str(factor)) ** power
            dimensions = [a + b * power for a, b in zip(dimensions, units)]
    return scale, dimensions


def verify_quantity(actual, expected, *, actual_unit="1", expected_unit="1", rtol=1e-6, atol=1e-9):
    try:
        if any(isinstance(item, bool) for item in (actual, expected, rtol, atol)):
            raise ValueError("Boolean values are not measurements or tolerances")
        scale_a, dims_a = parse_unit(actual_unit)
        scale_b, dims_b = parse_unit(expected_unit)
        a, b = float(actual) * float(scale_a), float(expected) * float(scale_b)
        if not all(math.isfinite(item) for item in (a, b, rtol, atol)) or min(rtol, atol) < 0:
            raise ValueError("Invalid numeric value or tolerance")
    except (ValueError, TypeError, OverflowError):
        return {"method": "numeric_units", "status": "inconclusive"}
    if dims_a != dims_b:
        return {"method": "numeric_units", "status": "mismatch", "reason": "dimensions"}
    return {"method": "numeric_units", "status": "verified" if math.isclose(a, b, rel_tol=rtol, abs_tol=atol) else "mismatch"}


def verify_claims(record, available_evidence, *, origin):
    """Evaluate citation membership and independent claim support separately."""
    if origin not in {"human_review", "model_assisted"}:
        raise ValueError("Claim judgments need explicit provenance")
    metrics = evaluate_rag_answer(record)
    available = set(available_evidence)
    unsupported_links = 0
    sufficient = record["answer_status"] == "answered" and record["answerability"] == "answerable"
    for claim in record["claims"]:
        if not claim["is_factual"]:
            continue
        cited = set(claim.get("cited_evidence_ids", []))
        unsupported_links += len(cited - available)
        if claim["essential"]:
            gold = set(claim.get("gold_evidence_ids", []))
            sufficient &= bool(cited & gold & available) and claim["support_status"] == "supported"
    return metrics | {
        "method": origin, "citation_links_outside_context": unsupported_links,
        "evidence_status": "sufficient_for_reviewed_essential_claims"
        if sufficient and metrics["essential_claim_count"] and not unsupported_links and origin == "human_review"
        else "abstain",
    }
