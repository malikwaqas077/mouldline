import pytest

from mouldline.cell import FAULTS, SOURCE, simulate
from mouldline.plc.st import Machine, StError
from mouldline.rules import check


def prog(decl, body):
    return f"PROGRAM t\nVAR_INPUT i : BOOL; n : INT; END_VAR\nVAR_OUTPUT o : BOOL; x : INT; END_VAR\nVAR {decl} END_VAR\n{body}\nEND_PROGRAM"


@pytest.mark.parametrize("text, n, want", [("n / 2", 7, 3), ("n / 2", -7, -3), ("n MOD 3", -7, -1), ("n + 32767", 1, -32768), ("2 + 3 * n", 4, 14), ("(2 + 3) * n", 4, 20), ("-n + 1", 4, -3)])
def test_whole_number_sums(text, n, want):
    m = Machine(prog("a : BOOL;", f"x := {text};"))
    assert m.scan(10, n=n)["x"] == want


def test_and_binds_tighter_than_or():
    assert Machine(prog("a : BOOL;", "o := TRUE OR FALSE AND FALSE;")).scan(10)["o"] is True


def test_timer_and_edge():
    m = Machine(prog("t : TON; r : R_TRIG;", "t(IN := i, PT := T#100ms); r(CLK := i); IF r.Q THEN x := x + 1; END_IF; o := t.Q;"))
    seen = [m.scan(50, i=True) for _ in range(4)]
    assert [s["o"] for s in seen] == [False, False, True, True]
    assert seen[-1]["x"] == 1
    assert m.scan(50, i=False)["o"] is False


@pytest.mark.parametrize("decl, body, says", [
    ("a : BOOL;", "y := 1;", "not declared"), ("a : BOOL;", "x := TRUE;", "INT, but the value is BOOL"), ("a : BOOL;", "o := n;", "BOOL, but the value is INT"),
    ("a : BOOL;", "i := TRUE;", "an input"), ("a : BOOL;", "IF n THEN o := TRUE; END_IF;", "must be a BOOL"), ("MOVE : INT;", "", "keeps for itself"),
    ("a : STRING;", "", "not supported"), ("a : BOOL;", "WHILE TRUE DO x := 1; END_WHILE;", "not declared"), ("a : BOOL;", "x := 99999;", "does not fit"),
    ("a : BOOL;", "x := " + "(" * 60 + "1" + ")" * 60 + ";", "too many brackets"), ("a : BOOL;", "x := 1", "expected ;"), ("a : BOOL;", "x := $;", "cannot read")])
def test_mistakes_are_named_with_their_line(decl, body, says):
    with pytest.raises(StError, match=says) as e:
        Machine(prog(decl, body))
    assert "Line " in str(e.value)


def test_division_by_zero_is_reported():
    with pytest.raises(StError, match="zero"):
        Machine(prog("a : BOOL;", "x := 1 / n;")).scan(10, n=0)


def test_cell_paints_good_parts_and_rejects_bad_ones():
    r = simulate(150, seed=3, bad_share=0.5)
    assert r["good"] and r["bad"]
    for p in r["parts"]:
        assert (p["end"] == "painted") == (p["verdict"] == "good")
        assert p.get("painted", 0) == (1 if p["end"] == "painted" else 0)


@pytest.mark.parametrize("fault", list(FAULTS))
def test_cell_recovers_from_every_fault(fault):
    r = simulate(110, faults=[(2 if fault in ("camera", "exit") else 6 if fault == "sensor" else 14, 10, fault)], bad_share=0)
    assert r["good"] >= 2
    named = [e["alarm"] for e in r["events"] if e.get("state") == 9]
    assert named == ([] if fault == "exit" else [{"estop": 1, "guard": 2, "air": 3, "fan": 4, "robot": 5, "sensor": 6, "camera": 7, "paint": 9}[fault]])


def test_program_keeps_every_rule():
    r = check(SOURCE, 40_000)
    assert [x["id"] for x in r["rules"] if x["broken"]] == []
    assert r["seen"] == [0, 1, 2, 3, 4, 5, 6, 9]


@pytest.mark.parametrize("edits, broken", [
    ([("PartOk := VisionGood;", "PartOk := TRUE;")], "bad"),
    ([("State = CLEAR AND ExitClear);", "State = CLEAR AND ExitClear OR State = PAINT);")], "together"),
    ([("ELSIF NOT GuardOk THEN Alarm := 2;", ""), ("OR NOT GuardOk;", ";"), ("AND EStopOk AND GuardOk;", "AND EStopOk;")], "trip"),
    ([("IF ResetEdge.Q AND EStopOk", "IF EStopOk")], "latch")])
def test_checker_finds_unsafe_edits(edits, broken):
    s = SOURCE
    for a, b in edits:
        assert a in s
        s = s.replace(a, b)
    assert broken in [x["id"] for x in check(s)["rules"] if x["broken"]]


def test_one_lost_guard_check_is_covered_by_the_others():
    assert not any(x["broken"] for x in check(SOURCE.replace("ELSIF NOT GuardOk THEN Alarm := 2;", ""))["rules"])


def test_robot_that_never_finishes_is_stopped():
    r = simulate(110, paint_time=1000, bad_share=0)
    assert [e["alarm"] for e in r["events"] if e.get("state") == 9] == [8]
