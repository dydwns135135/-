"""비트코인 약세장 분할 매수 비교(주문 없음, 공개 시세만 사용).

지난 사이클에서 '지금과 같은 상황'에 매수를 시작했다면 어땠는지 계산한다.
- 시작점 두 가지
  1) 깊이 기준: 사이클 고점 대비 처음 -59%에 닿은 날 (지금 5.2만 달러 = 12.6만 달러 대비 약 -59%)
  2) 시기 기준: 사이클 고점 후 14개월(425일) 되는 날 (지금 = 2025-10 고점 후 약 14개월)
- 매수 방식 네 가지 (예산 100, 못 쓴 돈은 현금으로 남김)
  A 한 번에: 시작일에 100
  B 매달 분할: 30일마다 100/12씩 12번
  C 가격 단계: 시작일 25, 고점 대비 -64%·-72%·-77%에 닿을 때 25씩 (지금 기준 약 4.5만·3.5만·2.9만 달러)
  D 섞기: 50은 매달 분할(12번), 50은 가격 단계(시작일·-64%·-72%·-77%에 12.5씩)
- 결과: 1·2·3년 뒤 가치(현금 포함, 예산 100 기준), 평균 매수가(시작가 대비), 투입 비율, 중간 최대 평가 손실

데이터: Bitstamp BTC/USD 일봉(2011~), 실패하면 Coinbase BTC-USD 일봉(2015-07~).
실행: python strategies/btc_dca.py
"""
from __future__ import annotations

import sys
import time

import pandas as pd
import requests

UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
LEVELS = (-0.64, -0.72, -0.77)
DEPTH = -0.59
DAYS_AFTER_PEAK = 425
BUDGET = 100.0


def fetch_bitstamp(get=requests.get) -> pd.Series:
    out, start = {}, int(pd.Timestamp("2011-09-01", tz="UTC").timestamp())
    end = int(time.time())
    while start < end:
        r = get("https://www.bitstamp.net/api/v2/ohlc/btcusd/", params={"step": 86400, "limit": 1000, "start": start}, headers=UA, timeout=30)
        r.raise_for_status()
        rows = r.json()["data"]["ohlc"]
        if not rows:
            break
        for x in rows:
            out[int(x["timestamp"])] = float(x["close"])
        last = max(int(x["timestamp"]) for x in rows)
        if last <= start:
            break
        start = last + 86400
        time.sleep(0.3)
    s = pd.Series(out).sort_index()
    s.index = pd.to_datetime(s.index, unit="s", utc=True).normalize()
    return s[s > 0]


def fetch_coinbase(get=requests.get) -> pd.Series:
    out = {}
    t = pd.Timestamp("2015-07-20", tz="UTC")
    now = pd.Timestamp.now(tz="UTC")
    while t < now:
        e = min(t + pd.Timedelta(days=299), now)
        r = get("https://api.exchange.coinbase.com/products/BTC-USD/candles", params={"granularity": 86400, "start": t.isoformat(), "end": e.isoformat()}, headers=UA, timeout=30)
        r.raise_for_status()
        for ts, _lo, _hi, _op, close, _v in r.json():
            out[int(ts)] = float(close)
        t = e + pd.Timedelta(days=1)
        time.sleep(0.3)
    s = pd.Series(out).sort_index()
    s.index = pd.to_datetime(s.index, unit="s", utc=True).normalize()
    return s


def load() -> tuple[pd.Series, str]:
    errs = []
    for name, f in (("Bitstamp", fetch_bitstamp), ("Coinbase", fetch_coinbase)):
        try:
            s = f()
            if len(s) > 1000:
                return s[~s.index.duplicated()], name
            errs.append(f"{name}: 데이터 {len(s)}개뿐")
        except Exception as e:  # noqa: BLE001
            errs.append(f"{name}: {type(e).__name__} {str(e)[:80]}")
    raise RuntimeError("시세를 받지 못함 — " + " / ".join(errs))


def cycles(px: pd.Series, min_gap_days: int = 700) -> list[pd.Timestamp]:
    """사이클 고점: 이후 최소 -70% 하락이 나온 역대 최고가(전 고점과 700일 이상 떨어진 것). 마지막(진행 중) 사이클은 최고가 그대로."""
    peaks, ath, ath_t = [], 0.0, None
    for t, p in px.items():
        if p > ath:
            ath, ath_t = p, t
        elif ath_t is not None and p <= ath * 0.3 and (not peaks or (ath_t - peaks[-1]).days >= min_gap_days):
            if not peaks or peaks[-1] != ath_t:
                peaks.append(ath_t)
    peaks = [t for t in peaks if (t - px.index[0]).days >= 365]   # 데이터 시작 직후의 가짜 고점 제외
    last_ath = px.idxmax()
    if not peaks or (last_ath - peaks[-1]).days >= min_gap_days:
        peaks.append(last_ath)
    return peaks


def simulate(px: pd.Series, peak_t: pd.Timestamp, start_t: pd.Timestamp, plan: str) -> dict:
    peak = px[peak_t]
    seg = px[start_t:]
    buys: list[tuple[pd.Timestamp, float]] = []   # (날짜, 금액)
    if plan == "A":
        buys = [(seg.index[0], BUDGET)]
    if plan in ("B", "D"):
        amt = (BUDGET if plan == "B" else BUDGET / 2) / 12
        for k in range(12):
            d = seg.index[0] + pd.Timedelta(days=30 * k)
            later = seg[d:]
            if len(later):
                buys.append((later.index[0], amt))
    if plan in ("C", "D"):
        amt = 25.0 if plan == "C" else 12.5
        buys.append((seg.index[0], amt))
        for lv in LEVELS:
            hit = seg[seg <= peak * (1 + lv)]
            if len(hit):
                buys.append((hit.index[0], amt))
    coins, cash, spent = 0.0, BUDGET, 0.0
    by_day = {}
    for d, a in buys:
        by_day[d] = by_day.get(d, 0.0) + a
    value = []
    for d, p in seg.items():
        if d in by_day:
            coins += by_day[d] / p
            cash -= by_day[d]
            spent += by_day[d]
        value.append((d, cash + coins * p))
    v = pd.Series(dict(value))
    res = {"투입%": spent, "평균가/시작가": (spent / coins) / seg.iloc[0] if coins else float("nan"),
           "최대손실%": (v.min() - BUDGET)}
    for yrs in (1, 2, 3):
        d = seg.index[0] + pd.Timedelta(days=365 * yrs)
        res[f"{yrs}년 뒤"] = float(v[:d].iloc[-1]) if d <= v.index[-1] else float("nan")
    return res


def fmt(x: float, pct: bool = False) -> str:
    if x != x:
        return "-"
    return f"{x:+.0f}%" if pct else f"{x:.0f}"


def report(px: pd.Series, src: str) -> str:
    lines = [f"[비트코인 약세장 분할 매수 비교] 데이터 {src} BTC/USD 일봉 {px.index[0]:%Y-%m-%d}~{px.index[-1]:%Y-%m-%d} (주문 없음)",
             "예산 100 기준. 'N년 뒤'는 현금 포함 평가액(100이면 본전), 최대손실은 중간에 가장 나빴던 때 예산 대비.",
             "A 한 번에 / B 매달 12번 / C 시작 25 + 고점 대비 -64·-72·-77%에서 25씩 / D B와 C 반반"]
    peaks = cycles(px)
    for label, how in (("깊이 기준: 고점 대비 처음 -59%에 닿은 날 시작", "depth"), (f"시기 기준: 고점 후 {DAYS_AFTER_PEAK}일(약 14개월)에 시작", "time")):
        lines.append("")
        lines.append(f"■ {label}")
        for i, pk in enumerate(peaks):
            nxt = peaks[i + 1] if i + 1 < len(peaks) else None
            span = px[pk:nxt] if nxt is not None else px[pk:]
            if how == "depth":
                hit = span[span <= px[pk] * (1 + DEPTH)]
                if not len(hit):
                    continue
                st = hit.index[0]
            else:
                st = pk + pd.Timedelta(days=DAYS_AFTER_PEAK)
                if st > px.index[-1]:
                    continue
                st = px[st:].index[0]
            bottom_t = span[st:].idxmin()
            lines.append(f"- 고점 {pk:%Y-%m} {px[pk]:,.0f}달러 → 시작 {st:%Y-%m-%d} {px[st]:,.0f}달러(고점 대비 {px[st] / px[pk] - 1:+.0%}) → 이후 바닥 {bottom_t:%Y-%m-%d} {px[bottom_t]:,.0f}달러(시작 대비 {px[bottom_t] / px[st] - 1:+.0%})")
            lines.append("    방식 | 투입 | 평균가/시작가 | 1년 뒤 | 2년 뒤 | 3년 뒤 | 중간 최대손실")
            for plan in "ABCD":
                r = simulate(px, pk, st, plan)
                lines.append(f"    {plan} | {r['투입%']:.0f} | {r['평균가/시작가']:.2f} | {fmt(r['1년 뒤'])} | {fmt(r['2년 뒤'])} | {fmt(r['3년 뒤'])} | {fmt(r['최대손실%'], True)}")
    lines.append("")
    lines.append("※ 사이클이 3~4번뿐이라 결과는 참고용. 과거와 같은 반등이 온다는 보장은 없고, 레버리지 없이 현물 기준.")
    return "\n".join(lines)


def main() -> None:
    px, src = load()
    px = px[px.index < pd.Timestamp.now(tz="UTC").normalize()]  # 진행 중인 오늘 봉 제외
    out = report(px, src)
    print(out)
    if "--telegram" in sys.argv:
        from trader import notify
        notify.send("📉 " + out)


if __name__ == "__main__":
    main()
