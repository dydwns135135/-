"""ETF(예: SOXL·SOXS) 최근 흐름과 '큰 하락 뒤 저점에서 반등' 모양의 과거 성과를 확인한다. 주문 없음.
python -m stock.etfcheck SOXL SOXS        (네이버 해외 일봉 사용, GitHub Actions 에서 실행)

'저점에서 반등한 것처럼 보인다'는 결과를 알고 보는 판단이라, 같은 조건(60일 고점 대비 -20% 이상 아래이면서 20일 저점에서 +10% 이상 반등)이
과거에 몇 번 있었고 그 뒤 5·10·20거래일 수익률이 어땠는지 겹치지 않게 세어 비교한다(같은 종목의 전체 평균과 함께)."""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

HORIZONS = (5, 10, 20)
SPLIT_JUMP = 0.45       # 하루 변동이 이 값을 넘는 날만 분할·병합 후보로 살펴본다
BOUNCE, BELOW_HIGH = 0.10, 0.20


SPLIT_MAX = 100


def _tol(n: int) -> float:
    """정수 배에서 허용하는 오차. 2배는 실제 -50%·+100% 급변과 겹치기 쉬워 좁게, 큰 배율일수록 넓게(분할 당일의 실제 등락을 감안)."""
    return 0.04 if n == 2 else 0.08 if n == 3 else 0.12


def _split_factor(ratio: float):
    """하루 가격 비율이 정수 배에 가까우면 그 배율(역분할이면 n, 분할이면 1/n), 아니면 None. 3배 ETF의 실제 급등락(예: +60%)은 걸리지 않는다."""
    best = None
    for n in range(2, SPLIT_MAX + 1):
        err = abs(ratio / n - 1) if ratio > 1 else abs(ratio * n - 1)
        if err <= _tol(n) and (best is None or err < best[0]):
            best = (err, float(n) if ratio > 1 else 1.0 / n)
    return best[1] if best else None


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, list]:
    """하루 변동이 45%를 넘고 가격 비율이 정수 배에 가까운 날을 액면분할·병합으로 보고, 그 이전 가격을 보정해 전체 기간을 쓴다.
    반환: (보정된 표, [(날짜, 비율, 이전 가격에 곱한 값), ...]). 실제 큰 급등락은 건드리지 않는다."""
    c = df["close"]
    ratio = c / c.shift(1)
    events = []
    for d, r in ratio[(ratio - 1).abs() > SPLIT_JUMP].items():
        f = _split_factor(float(r))
        if f is not None:
            events.append((d, float(r), f))
    if not events:
        return df, []
    adj = pd.Series(1.0, index=df.index)
    for d, _, f in events:
        adj[df.index < d] *= f
    out = df.copy()
    for col in ("open", "high", "low", "close"):
        if col in out:
            out[col] = out[col] * adj
    return out, events


def snapshot(df: pd.DataFrame) -> dict:
    c = df["close"]
    ret = c.pct_change()
    hi60, lo20 = c.rolling(60).max(), c.rolling(20).min()
    ma20, ma60 = c.rolling(20).mean(), c.rolling(60).mean()
    return {"date": df.index[-1], "close": float(c.iloc[-1]),
            "r1": float(ret.iloc[-1]), "r5": float(c.iloc[-1] / c.iloc[-6] - 1), "r20": float(c.iloc[-1] / c.iloc[-21] - 1),
            "from_hi60": float(c.iloc[-1] / hi60.iloc[-1] - 1), "from_lo20": float(c.iloc[-1] / lo20.iloc[-1] - 1),
            "above20": bool(c.iloc[-1] > ma20.iloc[-1]), "above60": bool(c.iloc[-1] > ma60.iloc[-1]),
            "vol20": float(ret.tail(20).std() * np.sqrt(252)), "n": len(df)}


def bounce_events(df: pd.DataFrame, bounce: float = BOUNCE, below: float = BELOW_HIGH, gap: int = 10) -> pd.DataFrame:
    """조건을 처음 채운 날부터 gap 거래일 안의 재발생은 건너뛴다. 열: date, r5, r10, r20."""
    c = df["close"]
    hi60, lo20 = c.rolling(60).max(), c.rolling(20).min()
    cond = ((c / lo20 - 1) >= bounce) & ((c / hi60 - 1) <= -below)
    fwd = {h: c.shift(-h) / c - 1 for h in HORIZONS}
    rows, last = [], -10**9
    for i in np.flatnonzero(cond.fillna(False).to_numpy()):
        if i - last < gap:
            continue
        last = i
        rows.append({"date": df.index[i], **{f"r{h}": fwd[h].iloc[i] for h in HORIZONS}})
    return pd.DataFrame(rows, columns=["date"] + [f"r{h}" for h in HORIZONS])


def _fmt(s: pd.Series) -> str:
    s = s.dropna()
    if not len(s):
        return "표본 없음"
    return f"평균 {s.mean():+.1%} · 중앙값 {s.median():+.1%} · 이긴 비율 {(s > 0).mean():.0%} · 최악 {s.min():+.1%} (n={len(s)})"


def report(symbol: str, df: pd.DataFrame, events=None) -> str:
    s = snapshot(df)
    c = df["close"]
    lines = [f"[{symbol}] {df.index[0]:%Y-%m-%d} ~ {s['date']:%Y-%m-%d} ({s['n']}거래일)",
             f"종가 {s['close']:,.2f} · 하루 {s['r1']:+.1%} · 5일 {s['r5']:+.1%} · 20일 {s['r20']:+.1%}",
             f"60일 고점 대비 {s['from_hi60']:+.1%} · 20일 저점 대비 {s['from_lo20']:+.1%} · 20일선 {'위' if s['above20'] else '아래'} · 60일선 {'위' if s['above60'] else '아래'} · 20일 변동성(연율) {s['vol20']:.0%}",
             "최근 12거래일: " + ", ".join(f"{d:%m/%d} {v:+.1%}" for d, v in c.pct_change().tail(12).items())]
    if events:
        lines.append("분할·병합으로 보정한 날: " + ", ".join(f"{d:%Y-%m-%d}(가격 {r:.3g}배)" for d, r, _ in events) + "  ※ 실제 급락이 오인됐다면 알려주세요")
    ev = bounce_events(df)
    base = {h: (c.shift(-h) / c - 1) for h in HORIZONS}
    lines.append(f"\n조건: 60일 고점보다 {BELOW_HIGH:.0%} 이상 낮고, 20일 저점에서 {BOUNCE:.0%} 이상 반등한 날(겹치지 않게)")
    if ev.empty:
        lines.append("  과거에 같은 조건이 없었습니다.")
    else:
        lines.append(f"  발생 {len(ev)}번 (최근: " + ", ".join(f"{d:%Y-%m-%d}" for d in ev["date"].tail(3)) + ")")
        for h in HORIZONS:
            lines.append(f"  {h:>2}일 뒤  조건 충족: {_fmt(ev[f'r{h}'])}")
            lines.append(f"       전체 날짜 평균: {_fmt(base[h])}")
        cut = df.index[-1] - pd.Timedelta(days=3 * 365)
        recent = ev[ev["date"] >= cut]
        if len(recent):
            lines.append("  최근 3년만: " + " / ".join(f"{h}일 {recent[f'r{h}'].mean():+.1%}" for h in HORIZONS) + f" (n={len(recent)})")
    lines.append("읽는 법: 표본이 적고 3배 ETF는 변동이 커서 평균이 몇 번의 큰 반등·하락에 좌우됩니다. 조건 충족 평균이 '전체 날짜 평균'과 비슷하면 이 모양 자체에 특별한 힘이 없다는 뜻입니다.")
    return "\n".join(lines)


def main(argv=None):
    from stock.yahoo import fetch_naver_us
    syms = [a for a in (sys.argv[1:] if argv is None else argv) if not a.startswith("-")] or ["SOXL", "SOXS"]
    out = []
    for sym in syms:
        try:
            df = fetch_naver_us(sym, span=3800, keep=2700)
            df, events = clean(df)
            out.append(report(sym, df, events))
        except Exception as e:
            out.append(f"[{sym}] 데이터를 받지 못했습니다: {type(e).__name__} {str(e)[:160]}")
    text = "\n\n".join(out) + "\n\n※ 과거 결과이며 미래를 보장하지 않습니다. 투자 권유가 아닙니다."
    print(text)


if __name__ == "__main__":
    main()
