"""ETF(예: SOXL·SOXS) 최근 흐름과 '큰 하락 뒤 저점에서 반등' 모양의 과거 성과를 확인한다. 주문 없음.
python -m stock.etfcheck SOXL SOXS        (네이버 해외 일봉 사용, GitHub Actions 에서 실행)

'저점에서 반등한 것처럼 보인다'는 결과를 알고 보는 판단이라, 같은 조건(60일 고점 대비 -20% 이상 아래이면서 20일 저점에서 +10% 이상 반등)이
과거에 몇 번 있었고 그 뒤 5·10·20거래일 수익률이 어땠는지 겹치지 않게 세어 비교한다(같은 종목의 전체 평균과 함께)."""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

HORIZONS = (5, 10, 20)
SPLIT_JUMP = 0.45       # 하루 변동이 이 값을 넘으면 액면분할·병합 등 데이터 문제로 보고 제외한다
BOUNCE, BELOW_HIGH = 0.10, 0.20


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """종가 하루 변동이 45%를 넘는 날(분할·병합 오류 가능)을 만나면 그 앞 구간을 버리고 이후만 쓴다. 반환: (정리된 표, 버린 날 수)."""
    r = df["close"].pct_change().abs()
    bad = r[r > SPLIT_JUMP]
    if bad.empty:
        return df, 0
    cut = bad.index[-1]
    return df[df.index >= cut], int((df.index < cut).sum())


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


def report(symbol: str, df: pd.DataFrame, dropped: int = 0) -> str:
    s = snapshot(df)
    c = df["close"]
    lines = [f"[{symbol}] {df.index[0]:%Y-%m-%d} ~ {s['date']:%Y-%m-%d} ({s['n']}거래일)" + (f" · 분할·병합 의심으로 앞 {dropped}일 제외" if dropped else ""),
             f"종가 {s['close']:,.2f} · 하루 {s['r1']:+.1%} · 5일 {s['r5']:+.1%} · 20일 {s['r20']:+.1%}",
             f"60일 고점 대비 {s['from_hi60']:+.1%} · 20일 저점 대비 {s['from_lo20']:+.1%} · 20일선 {'위' if s['above20'] else '아래'} · 60일선 {'위' if s['above60'] else '아래'} · 20일 변동성(연율) {s['vol20']:.0%}",
             "최근 12거래일: " + ", ".join(f"{d:%m/%d} {v:+.1%}" for d, v in c.pct_change().tail(12).items())]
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
            df, dropped = clean(df)
            out.append(report(sym, df, dropped))
        except Exception as e:
            out.append(f"[{sym}] 데이터를 받지 못했습니다: {type(e).__name__} {str(e)[:160]}")
    text = "\n\n".join(out) + "\n\n※ 과거 결과이며 미래를 보장하지 않습니다. 투자 권유가 아닙니다."
    print(text)


if __name__ == "__main__":
    main()
