"""Strict conversion of already validated Fugle start-time bars to V0.3 end times.
No API calls, data storage or certification. Inputs must be genuine, normalized bars.
"""
from math import isfinite


def to_end_time(bars, timeframe):
    """Accept (minute, O, H, L, C, shares) rows for a complete regular session."""
    if timeframe not in (1, 5):
        raise ValueError("timeframe must be 1 or 5")
    expected = list(range(540, 805, timeframe)) + [810]
    if [b[0] for b in bars] != expected:
        raise ValueError("incomplete, duplicate or out-of-order session")
    out = []
    for m, o, h, l, c, v in bars:
        if not all(type(x) in (int, float) and isfinite(x) for x in (o, h, l, c, v)) or not (0 < l <= min(o, c) <= max(o, c) <= h) or v <= 0 or int(v) != v:
            raise ValueError("invalid OHLCV")
        end = m if m == 810 else m + timeframe
        out.append((end, o, h, l, c, int(v)))
    return out


def self_test():
    # Synthetic fixtures only; never persist or count these as market data.
    for tf, count, first in ((1, 266, 541), (5, 54, 545)):
        bars = [(m, 100, 101, 99, 100, 1000) for m in list(range(540, 805, tf)) + [810]]
        result = to_end_time(bars, tf)
        assert len(result) == count and result[0][0] == first
        assert result[-2][0] == 805 and result[-1][0] == 810
        assert [b[1:] for b in result] == [b[1:] for b in bars]
        for bad in (bars[1:], bars[:-1], bars[:20]+bars[21:], bars[::-1], bars+[bars[-1]], bars[:-1]+[(805,100,101,99,100,1000)], [(540,100,101,99,100,0)]+bars[1:]):
            try:
                to_end_time(bad, tf)
            except ValueError:
                pass
            else:
                raise AssertionError("invalid fixture accepted")
    return True


if __name__ == "__main__":
    assert self_test()
    print("PASS: 1m/5m end-time mapping and 14 invalid-session tests; synthetic only")
