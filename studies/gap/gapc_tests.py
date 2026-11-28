"""Unit tests for the continuation simulator. Run: py gapc_tests.py"""
import numpy as np

import gap_lib as g
import gapc_lib as c


def bars(o, h, l, cl, start=0):
    n = len(o)
    return dict(o=np.array(o, float), h=np.array(h, float), l=np.array(l, float), c=np.array(cl, float),
                utc=np.int64(start) + np.arange(n, dtype=np.int64) * g.MIN)


def close(a, b):
    assert abs(a - b) < 1e-9, (a, b)


def test_sim():
    # gap-up continuation: L=90 (stop), open 100, M=110 (target), long
    b = bars([100, 102, 105, 109], [101, 104, 111, 112], [99, 101, 104, 108], [101, 103, 109, 111])
    pts, how, i = g.sim(b, 1, 0, 4, 90, 110)
    close(pts, 10); assert how == "target" and i == 2
    # stop and target inside same bar -> stop first
    b = bars([100, 100], [100.5, 111], [99.5, 89], [100, 100])
    pts, how, i = g.sim(b, 1, 0, 2, 90, 110)
    close(pts, -10); assert how == "stop" and i == 1
    # open gaps through stop -> exit at open (worse than stop)
    b = bars([100, 85], [100.5, 86], [99.5, 84], [100, 85])
    pts, how, _ = g.sim(b, 1, 0, 2, 90, 110)
    close(pts, -15); assert how == "stop"
    # open gaps through target -> exit at open (better)
    b = bars([100, 115], [100.5, 116], [99.5, 114], [100, 115])
    pts, how, _ = g.sim(b, 1, 0, 2, 90, 110)
    close(pts, 15); assert how == "target"
    # short continuation (gap-down): L=110 stop above, open 100, M=90
    b = bars([100, 97, 92], [101, 98, 93], [98, 95, 89], [99, 96, 90])
    pts, how, _ = g.sim(b, -1, 0, 3, 110, 90)
    close(pts, 10); assert how == "target"
    b = bars([100, 105], [101, 111], [99, 104], [100, 108])
    pts, how, _ = g.sim(b, -1, 0, 2, 110, 90)
    close(pts, -10); assert how == "stop"
    b = bars([100, 113], [101, 114], [99, 112], [100, 113])
    pts, how, _ = g.sim(b, -1, 0, 2, 110, 90)
    close(pts, -13); assert how == "stop"
    # no target, time exit at last bar close
    b = bars([100, 101, 103], [101, 102, 104], [99, 100, 102], [101, 102, 103.5])
    pts, how, i = g.sim(b, 1, 0, 3, 90, np.inf)
    close(pts, 3.5); assert how == "time" and i == 2
    pts, how, i = g.sim(b, -1, 0, 3, 120, -np.inf)
    close(pts, -3.5); assert how == "time"


def test_cut60():
    b = bars(np.ones(200), np.ones(200), np.ones(200), np.ones(200))
    assert c.cut_60(b["utc"], 10, 200) == 70          # bars 10..69 start before open+60
    assert c.cut_60(b["utc"], 10, 50) == 50           # never beyond window
    # missing minutes: drop bars 30..44
    keep = np.r_[0:30, 45:200]
    u = b["utc"][keep]
    e = c.cut_60(u, 10, len(u))
    assert (u[e - 1] - u[10]) < 60 * g.MIN <= (u[e] - u[10])


def test_cont_event():
    # gap-up: L=90, open=100, G=+10, M=110; path rises to 111 at bar 30
    n = 120
    o = np.full(n, 100.0); h = o + 0.5; l = o - 0.5; cl = o.copy()
    h[30] = 111; cl[30:] = 110.5; o[31:] = 110.5; h[31:] = 111; l[31:] = 110
    pre = bars([90], [90], [90], [90], start=-1 * int(g.MIN))
    b = bars(np.r_[pre["o"], o], np.r_[pre["h"], h], np.r_[pre["l"], l], np.r_[pre["c"], cl], start=-int(g.MIN))
    res = c.cont_event(b, 1, n + 1, 90.0, 100.0, 10.0)
    close(res["C1_MIRROR"][0], 10); assert res["C1_MIRROR"][1] == "target"
    close(res["C2_MIRROR_1H"][0], 10)
    close(res["C3_HOLD_1H"][0], 110.5 - 100); assert res["C3_HOLD_1H"][1] == "time"
    close(res["C4_RUN"][0], 110.5 - 100)


if __name__ == "__main__":
    test_sim(); test_cut60(); test_cont_event()
    print("all gapc tests passed")
