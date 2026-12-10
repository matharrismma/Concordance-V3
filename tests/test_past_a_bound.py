"""A TEXT PAST A BOUND OF THE PARSER WAS NOT CHECKED, IN EVERY MODE (2026-12-05, the owner's yes to "make numeric,
system and inequality mode answer INCOMPLETE for an expression too long or too deep to read, as equality mode
does").

The parser refuses a text past a bound on what reading it may cost: its length, the nodes or the depth of its tree,
the size of a power. Equality, solve, derivative, integral and limit mode read that refusal as not checkable.
Numeric, system and inequality mode read it as an error, which the composite calls SYSTEM_ERROR, "a failure on our
side". A worked chain read it as a false step. Measured before the change: 668 ones added up, with the right total
claimed, came back SYSTEM_ERROR in the first three and BROKEN in a chain, and a chain whose text held that sum
with a wrong total was confirmed, because the sum nobody read was skipped as prose.

What is pinned here:
  * a text past a bound is its own kind of refusal (BoundRefused), and a power past one is still a PowerRefused;
  * every mode reads it NOT_APPLICABLE with equality mode's words, the composite is INCOMPLETE, and no reply says
    "a failure on our side";
  * each bound is where it was: what is at it or under it is judged true and judged false as before;
  * a false equation or a false step beside a text nobody read is still found, in either order, and the text
    nobody read is not counted a false one;
  * a true step beside it does not confirm the chain, and a sum nobody read is not skipped as prose;
  * where Python's own parser gives out on the nesting, that is a bound too;
  * a text refused for any other reason reads in each mode as it did.
"""
from __future__ import annotations

import ast
import json

import pytest

from concordance_core import derivation
from concordance_core.config import EngineConfig
from concordance_core.derivation import verify_derivation, verify_step
from concordance_core.mcp import server as S
from concordance_core.verifiers import mathematics as M

C = EngineConfig()
REFUSAL = "cannot parse expression: "
OUR_FAILURE = "failure on our side"
LARGE, DEEP, LONG = "expression too large", "expression too deeply nested", "expression too long"
EXPONENT, POWER = "exponent too large", "power too large"


def ones(k):
    return " + ".join(["1"] * k)


def roots(k):
    return "sqrt(" * k + "1" + ")" * k


def brackets(k):
    return "(" * k + "1" + ")" * k


def amounts(chars):
    """A sum of 571 amounts written in exactly `chars` characters (3,994 and up), and its total. The total stays
    under a million, past which limit mode leaves a claim open by a rule of its own."""
    text = " + ".join(["1234"] * 571)
    text = text.replace(" + ", " +" + " " * (chars - len(text) + 1), 1)
    assert len(text) == chars
    return text, 1234 * 571


# what is past a bound: the text, its true value, the parser's reason, and whether the packet bound must be raised
# for the parser's own length bound to be the one that answers
PAST = {
    "668 ones": (ones(668), 668, LARGE, False),
    "58 nested roots": (roots(58), 1, DEEP, False),
    "a name and 99 ones": ("x" + " + 1" * 99, 0, DEEP, False),
    "201 brackets": (brackets(201), 1, DEEP, False),
    "3,800 signs": ("-" * 3800 + "1", 1, DEEP, False),
    "an exponent past the bound": ("2**20000 - 2**20000 + 5", 5, EXPONENT, False),
    "a written exponent past the bound": ("1e20000 - 1e20000 + 5", 5, EXPONENT, False),
    "a power past the bit bound": ("(7**9000)**9000 - (7**9000)**9000 + 5", 5, POWER, False),
    "4,001 characters": (amounts(4001)[0], amounts(4001)[1], LONG, True),
}
# what is at a bound or under it, and its true value
UNDER = {
    "667 ones": (ones(667), 667, False),
    "57 nested roots": (roots(57), 1, False),
    "200 brackets": (brackets(200), 1, False),
    "an exponent at the bound": ("2**10000 - 2**10000 + 5", 5, False),
    "4,000 characters": (amounts(4000)[0], amounts(4000)[1], True),
}
# what the parser refuses for another reason, which is no bound
OTHER = ["1 +", "2 +* 3", "2 # 3", "1/0 + 5", "print(2)", "x.y"]


def math(mode, **params):
    return {"mode": mode, "params": params}


# every mode that reads a text, by the place the text stands in; (text, claimed value) -> spec
PLACES = {
    "equality": lambda t, v: math("equality", expr_a=t, expr_b=str(v), variables=["x"]),
    "solve": lambda t, v: math("solve", equation="y = " + t, variable="y", claimed_solutions=[str(v)]),
    "derivative": lambda t, v: math("derivative", function=t, claimed_derivative="0"),
    "integral": lambda t, v: math("integral", integrand="0", claimed_antiderivative=t),
    "limit": lambda t, v: math("limit", function=t, point="0", claimed_limit=str(v)),
    "numeric": lambda t, v: math("numeric", numeric_expr=t, claimed_value=v),
    "inequality, left": lambda t, v: math("inequality", lhs=t, rhs=str(v - 1), op=">"),
    "inequality, right": lambda t, v: math("inequality", lhs=str(v + 1), rhs=t, op=">"),
    "system, an equation": lambda t, v: math("system", equations=["y = " + t], claimed_solution={"y": str(v)}),
    "system, the claimed value": lambda t, v: math("system", equations=["y = " + str(v)], claimed_solution={"y": t}),
    "chain, a step": lambda t, v: math("calc_chain", calc_steps=[f"{t} = {v}"]),
    "chain, an annotated step": lambda t, v: math("calc_chain", solution_text=f"Add them up: <<{t}={v}>>{v}."),
    "chain, the answer": lambda t, v: math("calc_chain", calc_steps=[f"{v} + 0 = {v}"], claimed_answer=t),
}
NEW = ["numeric", "inequality, left", "inequality, right", "system, an equation", "system, the claimed value",
       "chain, a step", "chain, an annotated step", "chain, the answer"]
# what a place says before the parser's reason, where it says anything
LEAD = {"chain, a step": "step 1: ", "chain, an annotated step": "step 1: ", "chain, the answer": "final answer: "}
# what each of those read a refusal as before, and still reads one that is no bound
AS_IT_WAS = {"numeric": "ERROR", "inequality, left": "ERROR", "inequality, right": "ERROR",
             "system, an equation": "ERROR", "system, the claimed value": "ERROR", "chain, a step": "MISMATCH",
             "chain, an annotated step": "MISMATCH", "chain, the answer": "MISMATCH"}


@pytest.fixture
def bound(monkeypatch):
    """The packet bound as shipped, or raised as an operator may raise it."""
    def set_to(raised):
        monkeypatch.setattr(derivation, "_MAX_SPEC_CHARS", 20000 if raised else 4000)
    set_to(False)
    return set_to


def step(spec, sid="m", **more):
    return dict({"id": sid, "domain": "mathematics", "spec": spec}, **more)


def read(spec):
    got = verify_step("mathematics", spec)
    return got["status"], got["detail"]


def wrong(value):
    """A value no window calls equal to the true one."""
    return value + 7 + value // 1000


def refused(text, **kw):
    with pytest.raises(M.ExpressionRefused) as caught:
        M.parse_expression(text, **kw)
    return caught.value


# ---------------------------------------------------------------- the kind


def test_a_text_past_a_bound_is_its_own_kind_and_every_mode_still_catches_it():
    assert issubclass(M.BoundRefused, M.ExpressionRefused) and issubclass(M.BoundRefused, ValueError)
    assert issubclass(M.BoundRefused, M._PARSE_ERRORS)
    assert issubclass(M.PowerBoundRefused, M.PowerRefused) and issubclass(M.PowerBoundRefused, M.BoundRefused)
    for other in (M.NoMeaningRefused, M.UnboundRefused, M.PowerRefused, M.ExpressionRefused):
        assert not issubclass(other, M.BoundRefused)
    assert not issubclass(M.BoundRefused, (M.NoMeaningRefused, M.PowerRefused))


@pytest.mark.parametrize("case", sorted(PAST))
def test_the_parser_refuses_what_is_past_a_bound_as_that_kind_with_its_reason(case):
    text, _value, reason, _raised = PAST[case]
    e = refused(text)
    assert isinstance(e, M.BoundRefused) and str(e) == reason
    assert type(e) is (M.PowerBoundRefused if reason == POWER or case == "an exponent past the bound" else M.BoundRefused)


@pytest.mark.parametrize("text", OTHER + ["2**2**3", "_x + 1", "sin(x, y=1)", "µ + 1"])
def test_a_text_refused_for_another_reason_is_not_that_kind(text):
    assert not isinstance(refused(text), M.BoundRefused)


def test_a_power_on_what_is_no_mathematical_value_is_a_power_refused_and_no_bound():
    assert M.parse_expression("7") == 7                 # sympy is loaded
    with pytest.raises(M.PowerRefused) as caught:
        M._power_bits("seven", M.parse_expression("2"))
    assert not isinstance(caught.value, M.BoundRefused)


@pytest.mark.parametrize("case", sorted(UNDER))
def test_the_parser_reads_what_is_at_a_bound_or_under_it(case):
    text, value, _raised = UNDER[case]
    assert M.parse_expression(text) == value


# ---------------------------------------------------------------- Python's own parser


def test_where_pythons_parser_gives_out_on_the_nesting_that_is_a_bound(monkeypatch):
    real = ast.parse

    def gives_out(source, *args, **kwargs):
        if source == "1 + 1":
            raise RecursionError("maximum recursion depth exceeded during ast construction")
        if source == "1 + 2":
            raise SyntaxError("too many nested parentheses")
        if source == "1 + 3":
            raise SyntaxError("invalid syntax")
        if source == "1 + 4":
            raise MemoryError()
        return real(source, *args, **kwargs)

    monkeypatch.setattr(M._ast, "parse", gives_out)
    for text in ("1 + 1", "1 + 2"):
        e = refused(text)
        assert type(e) is M.BoundRefused and str(e) == DEEP
    assert M.parse_expression("1 + 5") == 6
    for text, name in (("1 + 3", "SyntaxError"), ("1 + 4", "MemoryError")):
        e = refused(text)
        assert type(e) is M.ExpressionRefused and str(e) == f"expression is not read as mathematics: {name}"


def test_python_says_so_past_200_open_brackets_and_reads_200():
    with pytest.raises(SyntaxError, match=M._PYTHON_NESTING):
        ast.parse(brackets(201), mode="eval")
    assert M._python_tree(brackets(200)).body.value == 1
    with pytest.raises(M.BoundRefused, match=DEEP):
        M._python_tree(brackets(201))
    with pytest.raises(SyntaxError) as caught:
        M._python_tree("1 +")
    assert not isinstance(caught.value, M.BoundRefused) and M._PYTHON_NESTING not in str(caught.value)


# ---------------------------------------------------------------- every mode reads it not checkable


@pytest.mark.parametrize("place", sorted(PLACES))
@pytest.mark.parametrize("case", sorted(PAST))
def test_every_mode_reads_a_text_past_a_bound_as_not_checkable_in_equality_modes_words(bound, case, place):
    text, value, reason, raised = PAST[case]
    bound(raised)
    assert read(PLACES[place](text, value)) == ("NOT_APPLICABLE", REFUSAL + LEAD.get(place, "") + reason)


@pytest.mark.parametrize("place", NEW)
@pytest.mark.parametrize("case", sorted(PAST))
def test_a_wrong_value_claimed_of_it_reads_the_same_since_nothing_read_it(bound, case, place):
    text, value, reason, raised = PAST[case]
    bound(raised)
    assert read(PLACES[place](text, wrong(value))) == ("NOT_APPLICABLE", REFUSAL + LEAD.get(place, "") + reason)


@pytest.mark.parametrize("place", sorted(PLACES))
@pytest.mark.parametrize("case", sorted(UNDER))
def test_each_bound_is_where_it_was_and_what_is_under_it_is_judged_true(bound, case, place):
    text, value, raised = UNDER[case]
    bound(raised)
    assert read(PLACES[place](text, value))[0] == "CONFIRMED"


@pytest.mark.parametrize("place", ["equality", "solve", "limit", "numeric", "system, an equation",
                                   "system, the claimed value", "chain, a step", "chain, an annotated step",
                                   "chain, the answer"])
@pytest.mark.parametrize("case", sorted(UNDER))
def test_and_judged_false(bound, case, place):
    text, value, raised = UNDER[case]
    bound(raised)
    assert read(PLACES[place](text, wrong(value)))[0] == "MISMATCH"


@pytest.mark.parametrize("case", sorted(UNDER))
def test_and_an_inequality_under_it_is_judged_false(bound, case):
    text, value, raised = UNDER[case]
    bound(raised)
    assert read(math("inequality", lhs=text, rhs=str(value + 1), op=">"))[0] == "MISMATCH"
    assert read(math("inequality", lhs=str(value - 1), rhs=text, op=">"))[0] == "MISMATCH"


@pytest.mark.parametrize("place", NEW)
@pytest.mark.parametrize("text", OTHER)
def test_a_text_refused_for_another_reason_reads_in_each_mode_as_it_did(bound, place, text):
    status, detail = read(PLACES[place](text, 5))
    assert status == AS_IT_WAS[place] and not detail.startswith(REFUSAL)


# ---------------------------------------------------------------- the composite, and the tool


@pytest.mark.parametrize("place", NEW)
@pytest.mark.parametrize("case", ["668 ones", "58 nested roots", "an exponent past the bound"])
def test_the_composite_is_incomplete_and_no_failure_of_ours(bound, case, place):
    text, value, reason, _raised = PAST[case]
    out = verify_derivation([step(PLACES[place](text, value))])
    assert out["verdict"] == "INCOMPLETE" and "means" not in out
    assert out["gap_at"] == "m" and out["error_at"] is None and out["broken_at"] is None
    assert "a gap, not a verdict" in out["read"]
    (entry,) = out["trail"]
    assert entry["status"] == "NOT_APPLICABLE" and entry["detail"] == REFUSAL + LEAD.get(place, "") + reason


@pytest.mark.parametrize("text", OTHER)
def test_an_error_for_another_reason_is_still_called_our_failure(bound, text):
    out = verify_derivation([step(PLACES["numeric"](text, 5))])
    assert out["verdict"] == "SYSTEM_ERROR" and OUR_FAILURE in out["means"] and out["error_at"] == "m"


def test_beside_a_true_step_it_is_incomplete_and_beside_a_false_one_broken(bound):
    past = step(PLACES["numeric"](ones(668), 668))
    true = verify_derivation([past, step(math("numeric", numeric_expr="2 + 2", claimed_value=4), "n")])
    assert true["verdict"] == "INCOMPLETE" and "means" not in true
    assert [t["status"] for t in true["trail"]] == ["NOT_APPLICABLE", "CONFIRMED"]
    false = verify_derivation([step(math("numeric", numeric_expr="2 + 2", claimed_value=5), "n"), past])
    assert false["verdict"] == "BROKEN" and false["broken_at"] == "n" and false["error_at"] is None


@pytest.mark.parametrize("place", NEW)
def test_the_verify_tool_says_incomplete_and_never_our_failure(bound, place):
    spec = PLACES[place](ones(668), 668)
    by_mode = S._call_tool("verify", dict(spec, seal=False), C)
    by_steps = S._call_tool("verify", {"steps": [step(spec)], "seal": False}, C)
    for reply in (by_mode, by_steps):
        assert reply["verdict"] == "INCOMPLETE"
        assert OUR_FAILURE not in json.dumps(reply)


# ---------------------------------------------------------------- a system: a false equation is still found


def system(*equations, **solution):
    return math("system", equations=list(equations), claimed_solution=solution)


@pytest.mark.parametrize("case", sorted(PAST))
def test_a_false_equation_beside_one_nobody_read_is_found_in_either_order(bound, case):
    text, value, _reason, raised = PAST[case]
    bound(raised)
    for equations in (["y = " + text, "z = 3"], ["z = 3", "y = " + text]):
        assert read(system(*equations, y=str(value), z="4")) == ("MISMATCH", "solution fails: z = 3")


def test_a_true_equation_beside_one_nobody_read_does_not_confirm_the_system(bound):
    for equations in (["y = " + ones(668), "z = 3"], ["z = 3", "y = " + ones(668)]):
        assert read(system(*equations, y="668", z="3")) == ("NOT_APPLICABLE", REFUSAL + LARGE)


def test_an_equation_that_is_no_mathematics_is_still_an_error_beside_one_nobody_read(bound):
    status, detail = read(system("y = " + ones(668), "z = 3 +", y="668", z="3"))
    assert status == "ERROR" and detail.startswith("unparseable equation: 'z = 3 +'")


def test_a_claimed_value_nobody_read_leaves_nothing_to_substitute(bound):
    assert read(system("y = 668", "z = 3", y=ones(668), z="4")) == ("NOT_APPLICABLE", REFUSAL + LARGE)


# ---------------------------------------------------------------- a worked chain


def chain(*steps, **more):
    return math("calc_chain", calc_steps=list(steps), **more)


LONG_STEP = f"{ones(668)} = 668"


def test_a_step_nobody_read_is_not_counted_a_false_step(bound):
    assert read(chain(LONG_STEP)) == ("NOT_APPLICABLE", REFUSAL + "step 1: " + LARGE)
    assert read(chain("2 + 2 = 4", LONG_STEP)) == ("NOT_APPLICABLE", REFUSAL + "step 2: " + LARGE)
    assert read(chain(LONG_STEP, "2 + 2 = 4")) == ("NOT_APPLICABLE", REFUSAL + "step 1: " + LARGE)


def test_a_false_step_beside_it_is_found_in_either_order_and_named_alone(bound):
    assert read(chain("2 + 2 = 5", LONG_STEP)) == ("MISMATCH", "step 1: 2 + 2 != 5")
    assert read(chain(LONG_STEP, "2 + 2 = 5")) == ("MISMATCH", "step 2: 2 + 2 != 5")
    assert read(chain(LONG_STEP, "2 + 2 = 4", claimed_answer=5)) == ("MISMATCH", "final answer 5 != last step 4")


def test_an_answer_nobody_read_is_not_counted_a_wrong_answer(bound):
    assert read(chain("5 + 0 = 5", claimed_answer="2**20000 - 2**20000 + 5")) == (
        "NOT_APPLICABLE", REFUSAL + "final answer: " + EXPONENT)
    assert read(chain("5 + 1 = 5", claimed_answer="2**20000 - 2**20000 + 5")) == ("MISMATCH", "step 1: 5 + 1 != 5")


def test_a_step_with_no_meaning_is_still_counted_a_false_step(bound):
    assert read(chain("1/0 + 5 = 5")) == ("MISMATCH", "step 1: unparseable (1/0 + 5=5)")
    assert read(chain("1/0 + 5 = 5", LONG_STEP)) == ("MISMATCH", "step 1: unparseable (1/0 + 5=5)")
    assert read(chain("2 + 2 = 4", claimed_answer="1 +")) == ("MISMATCH", "final answer 1 + not comparable")


def test_a_sum_nobody_read_is_not_skipped_as_prose(bound):
    """Measured before the change: both of these were CONFIRMED, "all 1 steps verified; final answer 4"."""
    for total in (668, 669):
        text = f"The total is {ones(668)} = {total}. Then <<2+2=4>>4. #### 4"
        assert read(math("calc_chain", solution_text=text)) == ("NOT_APPLICABLE", REFUSAL + "step 1: " + LARGE)


def test_a_sum_under_the_bound_written_inline_is_read_and_judged(bound):
    right = f"The total is {ones(667)} = 667. Then <<2+2=4>>4. #### 4"
    assert read(math("calc_chain", solution_text=right)) == ("CONFIRMED", "all 2 steps verified; final answer 4")
    wrong = f"The total is {ones(667)} = 668. Then <<2+2=4>>4. #### 4"
    assert read(math("calc_chain", solution_text=wrong))[0] == "MISMATCH"


def test_what_is_prose_and_what_is_not():
    assert M._inline_is_prose(ones(668), "668", []) is False        # past a bound: kept, and read as not checkable
    assert M._inline_is_prose(ones(667), "667", []) is False        # arithmetic
    assert M._inline_is_prose("1/0", "5", []) is False              # no meaning: kept, and read as unparseable
    assert M._inline_is_prose("1 +", "5", []) is True               # no mathematics: prose
    assert M._inline_is_prose("2*n", "5", []) is True               # a symbol: no pure number


# ---------------------------------------------------------------- a packet of several claims


def packet(**claims):
    return {"MATH_VERIFY": claims}


def test_a_passing_claim_beside_a_text_nobody_read_cannot_lift_the_packet(bound):
    claims = packet(numeric_expr=ones(668), claimed_value=668, expr_a="2 + 2", expr_b="4")
    results = M.run(claims)
    assert [(r.name, r.status) for r in results] == [("mathematics.numeric", "NOT_APPLICABLE")]
    assert results[0].detail == REFUSAL + LARGE
    out = verify_derivation([step(claims)])
    assert out["verdict"] == "INCOMPLETE" and "means" not in out


def test_a_false_claim_beside_it_in_the_packet_is_still_broken(bound):
    out = verify_derivation([step(packet(numeric_expr=ones(668), claimed_value=668, expr_a="2 + 2", expr_b="5"))])
    assert out["verdict"] == "BROKEN"


@pytest.mark.parametrize("claims", [
    packet(numeric_expr=ones(668), claimed_value=668),
    packet(lhs=ones(668), rhs="5", op=">"),
    packet(equations=["y = " + ones(668)], claimed_solution={"y": "668"}),
    packet(calc_steps=[LONG_STEP]),
])
def test_alone_in_a_packet_it_is_incomplete(bound, claims):
    out = verify_derivation([step(claims)])
    assert out["verdict"] == "INCOMPLETE" and "means" not in out and out["error_at"] is None
