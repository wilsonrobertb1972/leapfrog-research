import re, importlib
from pathlib import Path

src = Path("paper_trader.py").read_text()

def sub1(pattern, func, text):
    new, n = re.subn(pattern, func, text, flags=re.M)
    assert n == 1, "pattern matched %d times: %s" % (n, pattern)
    return new

CONFIG = '''
VARIANT       = "V1"          # BRK = original breakout (engine validation only), V1, V2, V3
TIME_STOP     = 10            # bars held before time exit
LOOKBACK      = 300           # bars fetched per symbol
MIN_BARS      = {"BRK": ENTRY_DAYS + 2, "V1": 201, "V2": 60, "V3": 21}
'''

FUNCS = '''def sma(closes, n):
    return float(np.mean(closes[-n:]))

def rsi_wilder(closes, n):
    d = np.diff(np.asarray(closes, dtype=float))
    if len(d) < n:
        return 50.0
    g = np.where(d > 0, d, 0.0)
    l = np.where(d < 0, -d, 0.0)
    ag = g[:n].mean()
    al = l[:n].mean()
    for i in range(n, len(d)):
        ag = (ag * (n - 1) + g[i]) / n
        al = (al * (n - 1) + l[i]) / n
    if al == 0:
        return 100.0 if ag > 0 else 50.0
    return 100.0 - 100.0 / (1.0 + ag / al)

def entry_flag(variant, closes, entry_high):
    c = closes[-1]
    if variant == "BRK":
        return c > entry_high
    if variant == "V1":
        return c > sma(closes, 200) and rsi_wilder(closes, 2) < 10
    if variant == "V2":
        return c <= 0.75 * entry_high and rsi_wilder(closes, 14) < 30
    if variant == "V3":
        w = np.asarray(closes[-20:], dtype=float)
        return c < w.mean() - 2.5 * w.std(ddof=1)
    raise ValueError(variant)

def exit_flag(variant, closes):
    c = closes[-1]
    if variant == "V1":
        return c > sma(closes, 5)
    if variant == "V2":
        return c > sma(closes, 10)
    if variant == "V3":
        return c > sma(closes, 20)
    return False

def run():'''

BLOCK = '''if reason is None and VARIANT != "BRK":
    held = sum(1 for b in bars[:-1] if str(b["date"]) >= pos["entry_date"])
    if exit_flag(VARIANT, closes_prev):
        reason = f"{VARIANT} reversion exit ({prev_close:.4f})"
    elif held >= TIME_STOP:
        reason = f"time stop ({held} bars)"
if reason:'''

def ins_block(m):
    ind = m.group(1)
    return "\n".join(ind + ln for ln in BLOCK.split("\n"))

def ins_exit_low(m):
    ind = m.group(1)
    return (ind + 'exit_low    = low_n(bars[:-1], EXIT_DAYS) if VARIANT == "BRK" else float("-inf")\n'
            + ind + 'closes_prev = [b["close"] for b in bars[:-1]]')

out = src
out = sub1(r'^STARTING_CAP\s*=\s*10_000\.0[ \t]*$', lambda m: m.group(0) + "\n" + CONFIG, out)
out = sub1(r'^STATE_FILE\s*=\s*Path\("paper_state\.json"\)', lambda m: 'STATE_FILE = Path("paper_state_dip.json")', out)
out = sub1(r'^LOG_FILE\s*=\s*Path\("paper_log\.csv"\)', lambda m: 'LOG_FILE   = Path("paper_log_dip.csv")', out)
out = sub1(r'^def run\(\):', lambda m: FUNCS, out)
out = sub1(r'^([ \t]*)exit_low\s*=\s*low_n\(bars\[:-1\], EXIT_DAYS\)[ \t]*$', ins_exit_low, out)
out = sub1(r'^([ \t]*)if reason:[ \t]*$', ins_block, out)
out = sub1(r'entry_signal\s*=\s*prev_close\s*>\s*entry_high', lambda m: 'entry_signal = entry_flag(VARIANT, closes_prev, entry_high)', out)
out = sub1(r'if len\(bars\) < ENTRY_DAYS \+ 2:', lambda m: 'if len(bars) < MIN_BARS[VARIANT]:', out)
out = sub1(r'fetch_bars\(symbol, info, limit=ENTRY_DAYS \+ 5\)', lambda m: 'fetch_bars(symbol, info, limit=LOOKBACK)', out)
out = sub1(r'f"\{ENTRY_DAYS\}d breakout \{prev_close:\.4f\} > \{entry_high:\.4f\}"',
           lambda m: 'f"{VARIANT} entry: close {prev_close:.4f}, 25d-high {entry_high:.4f}"', out)

compile(out, "paper_trader_dip.py", "exec")
Path("paper_trader_dip.py").write_text(out)

pd_ = importlib.import_module("paper_trader_dip")
assert pd_.rsi_wilder([1, 2, 3, 4, 5], 2) == 100.0
assert pd_.rsi_wilder([5, 4, 3, 2, 1], 2) == 0.0
assert pd_.VARIANT == "V1" and pd_.MIN_BARS["V1"] == 201
print("paper_trader_dip.py written; patch applied; indicator checks OK")
