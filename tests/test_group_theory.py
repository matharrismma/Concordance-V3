"""Unit-pin the group theory verifier (2026-12-18): words of symmetry moves in Z<n> and D<n>, recomputed exactly."""
from __future__ import annotations

from concordance_core.derivation import verify_derivation
from concordance_core.verifiers import group_theory as G


def _st(r):
    return r.status


def test_dihedral_composition_uses_s_r_equals_r_inverse_s():
    # s r = r^-1 s = r^3 s in D4
    assert _st(G.verify_composition({"group": "D4", "word": "s r", "claimed_product": "r^3 s"})) == "CONFIRMED"
    assert _st(G.verify_composition({"group": "D4", "word": "s r", "claimed_product": "r s"})) == "MISMATCH"
    # r s r = s (r s r = r r^-1 s = s)
    assert _st(G.verify_composition({"group": "D4", "word": ["r", "s", "r"], "claimed_product": "s"})) == "CONFIRMED"
    assert _st(G.verify_composition({"group": "d4", "word": "r4", "claimed_product": "e"})) == "CONFIRMED"
    assert _st(G.verify_composition({"group": "D4", "word": "rrsrr", "claimed_product": "s"})) == "CONFIRMED"
    assert _st(G.verify_composition({"group": "D4", "word": "r^-1", "claimed_product": "r3"})) == "CONFIRMED"


def test_mismatch_carries_the_recomputed_normal_form():
    r = G.verify_composition({"group": "D4", "word": "s r", "claimed_product": "r s"})
    assert r.data["actual"] == "r^3 s" and r.data["claimed"] == "r s"


def test_cyclic_parity_and_generator_words():
    assert _st(G.verify_composition({"group": "Z2", "word": [1, 0, 1, 1], "claimed_product": 1})) == "CONFIRMED"
    assert _st(G.verify_composition({"group": "Z2", "word": [1, 0, 1, 1], "claimed_product": 0})) == "MISMATCH"
    assert _st(G.verify_composition({"group": "C5", "word": "g^3 g^4", "claimed_product": "g2"})) == "CONFIRMED"
    assert _st(G.verify_composition({"group": "Z12", "word": [7, 7, 7], "claimed_product": 9})) == "CONFIRMED"


def test_order_inverse_commute():
    assert _st(G.verify_order({"group": "D4", "element": "r", "claimed_order": 4})) == "CONFIRMED"
    assert _st(G.verify_order({"group": "D4", "element": "r2", "claimed_order": 4})) == "MISMATCH"
    assert _st(G.verify_order({"group": "D4", "element": "r s", "claimed_order": 2})) == "CONFIRMED"
    assert _st(G.verify_order({"group": "Z12", "element": 8, "claimed_order": 3})) == "CONFIRMED"
    assert _st(G.verify_order({"group": "D4", "element": "r", "claimed_order": 4.5})) == "MISMATCH"
    assert _st(G.verify_inverse({"group": "D4", "element": "r", "claimed_inverse": "r^3"})) == "CONFIRMED"
    assert _st(G.verify_inverse({"group": "D4", "element": "r s", "claimed_inverse": "r s"})) == "CONFIRMED"
    assert _st(G.verify_inverse({"group": "D4", "element": "r", "claimed_inverse": "r"})) == "MISMATCH"
    assert _st(G.verify_commute({"group": "D4", "word_a": "r", "word_b": "s", "claimed_commute": False})) == "CONFIRMED"
    assert _st(G.verify_commute({"group": "D4", "word_a": "r2", "word_b": "s", "claimed_commute": True})) == "CONFIRMED"
    assert _st(G.verify_commute({"group": "D4", "word_a": "r", "word_b": "s", "claimed_commute": "true"})) == "MISMATCH"


def test_dihedral_group_is_nonabelian_exactly_where_it_should_be():
    # brute force over D4: exactly 8*8 - (commuting pairs) do not commute; the centre is {e, r^2}
    g = G._Group("D", 4)
    els = [(k, j) for k in range(4) for j in range(2)]
    centre = [x for x in els if all(g.mul(x, y) == g.mul(y, x) for y in els)]
    assert centre == [(0, 0), (2, 0)]
    # associativity on every triple
    assert all(g.mul(g.mul(a, b), c) == g.mul(a, g.mul(b, c)) for a in els for b in els for c in els)


def test_malformed_input_is_an_error_not_a_verdict():
    assert _st(G.verify_composition({"group": "Q8", "word": "r", "claimed_product": "r"})) == "ERROR"
    assert _st(G.verify_composition({"group": "D4", "word": "r t", "claimed_product": "r"})) == "ERROR"
    assert _st(G.verify_composition({"group": "D4", "word": [1], "claimed_product": "r"})) == "ERROR"
    assert _st(G.verify_composition({"group": "Z2", "word": [True], "claimed_product": 1})) == "ERROR"
    assert _st(G.verify_composition({})) == "NOT_APPLICABLE"


def test_end_to_end_verdicts():
    def v(spec):
        return verify_derivation([{"id": "s", "domain": "group_theory", "spec": {"GROUP_VERIFY": spec}}])["verdict"]
    assert v({"group": "D4", "word": "s r", "claimed_product": "r^3 s"}) == "HOLDS"
    assert v({"group": "D4", "word": "s r", "claimed_product": "r s"}) == "BROKEN"


def test_every_word_up_to_length_ten_agrees_with_the_square_itself():
    """An independent model: D4 as permutations of the square's corners 0..3, r: v -> v+1, s: v -> -v, a word a·b
    acting as a(b(v)). Every word over {r, s} of length 1 to 10 (2,046 words) multiplies out, under the verifier, to
    the element whose permutation is the word's; and so does every claimed product the verifier calls equal."""
    import itertools
    n = 4
    move = {"r": lambda v: (v + 1) % n, "s": lambda v: (-v) % n}

    def perm_of_word(w):
        out = []
        for v in range(n):
            for m in reversed(w):
                v = move[m](v)
            out.append(v)
        return tuple(out)

    def perm_of_element(k, j):
        return tuple((k + (-v if j else v)) % n for v in range(n))

    g, words = G._Group("D", n), 0
    for length in range(1, 11):
        for w in itertools.product("rs", repeat=length):
            words += 1
            k, j = g.read(" ".join(w), "word")
            assert perm_of_element(k, j) == perm_of_word(w), w
            r = G.verify_composition({"group": "D4", "word": list(w), "claimed_product": g.show((k, j))})
            assert r.status == "CONFIRMED", w
    assert words == 2046


def test_a_long_word_is_read_and_a_longer_one_refused():
    w = "r s " * 50_000
    assert _st(G.verify_composition({"group": "D4", "word": w, "claimed_product": "e"})) == "CONFIRMED"
    assert _st(G.verify_composition({"group": "D4", "word": w + "r", "claimed_product": "r"})) == "ERROR"
