# strategies

- `ts_pro_daily.pine` : TradingView 일봉 전용 MACD 교차 신호(0선·퍼센트 필터). 한국·미국 3년 시험에서 평균 대비 우위는 입증되지 않았다(참고 지표).
- 파이썬 시험 코드는 `stock/macdtest.py`, `stock/backtest.py`, `crypto/limit_scalp.py` 등에 있다. 새 스크립트는 여기 두고 `python strategies/이름.py` 로 실행한다.
- `ts_pro_intraday.pine` : 미국 주식 분봉 단타용 TradingView **전략**(전략 테스터로 과거 성과 확인). TS Pro 신호(MACD 교차·0선·퍼센트)에 VWAP·상위 봉 추세·거래량 필터, ATR 손절·익절, 위험 기반 수량, 하루 진입 횟수·손실 한도, 마감 강제 청산을 넣었다. 프리(04:00-09:30)·정규·애프터(16:00-20:00, 뉴욕) 시간을 켜고 끌 수 있고, 시간외는 수량 절반이 기본이다. 휴대폰 편집기의 자동 들여쓰기에 깨지지 않도록 if 블록 없이 작성했다(Pine v6. 진입·청산 모두 주문 가격 조정으로 처리). 수수료 0.1%·슬리피지 2틱 기본. 컴파일과 성과는 TradingView에서 확인해야 한다(검증 전).
