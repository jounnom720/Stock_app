"""
demo_data.py — 체험(시연) 모드용 가상 데이터 생성기 (2026-11-26 신규, v2.1.31)

[목적]
지인에게 앱을 소개할 때, 로그인이나 실제 자산 없이 링크만으로 화면을 체험할 수 있게 한다.
Streamlit Secrets에 `[demo] enabled = true`가 있는 별도 배포에서만 쓰이며, 운영 앱에는 영향이 없다.

[설계]
- 구글시트를 전혀 읽지 않는다. 이 파일이 만든 DataFrame을 앱이 구글시트 대신 읽는다.
- 모든 수량·금액·날짜는 지어낸 값이다. 종목은 실제 상장 종목이지만 보유 사실과 무관하다.
- 거래 단가는 "현재 시세 × 비율"로 역산한다. 그래서 시세가 크게 바뀌어도 수익률이
  비현실적으로 나오지 않고(대략 +5 ~ +25%), 시세 조회에 실패하면 FALLBACK_PRICES를 쓴다.
- 반환 형식은 load_all_data()와 같은 5개 DataFrame(거래이력/비주식자산/월별자산스냅샷/
  계좌간이체/현금출납내역)이며, 컬럼은 앱의 REQUIRED_SHEET_HEADERS와 같다.
"""
import pandas as pd

DEMO_USER_NAME = "체험 사용자"
DEMO_USER_EMAIL = "demo@example.com"

STOCK_ACCOUNT = "체험증권 위탁계좌"
IRP_ACCOUNT = "체험은행 IRP"

# 시세 조회에 실패했을 때만 쓰는 대략적인 가격(원). 정확한 시세가 아니라 화면이 비지 않게 하는 용도다.
FALLBACK_PRICES = {
    "005930": 190000,   # 삼성전자
    "000660": 900000,   # SK하이닉스
    "069500": 90000,    # KODEX 200
    "005380": 350000,   # 현대차
    "471990": 20000,    # KODEX AI반도체핵심장비
}

STOCK_NAMES = {
    "005930": "삼성전자",
    "000660": "SK하이닉스",
    "069500": "KODEX 200",
    "005380": "현대차",
    "471990": "KODEX AI반도체핵심장비",
}

# (거래일자, 종목코드, 거래구분, 거래금액(원), 현재가 대비 단가 비율)
# 거래금액을 단가로 나눠 수량을 정한다. 비율이 1보다 작으면 지금보다 싸게 산 것이다.
_TRADE_PLAN = [
    ("2026-03-06", "005930", "매수", 12_000_000, 0.82),
    ("2026-03-06", "069500", "매수", 8_000_000, 0.90),
    ("2026-04-14", "000660", "매수", 10_000_000, 0.80),
    ("2026-05-20", "005930", "매수", 6_000_000, 0.90),
    ("2026-06-11", "005380", "매수", 5_000_000, 0.95),
    ("2026-07-08", "471990", "매수", 7_000_000, 0.92),
    ("2026-08-19", "000660", "매수", 5_000_000, 0.93),
    ("2026-09-02", "005930", "매도", 4_000_000, 0.97),
    ("2026-10-06", "069500", "매도", 2_000_000, 0.98),
]

TRADE_COLUMNS = ["종목코드", "종목명", "거래일자", "거래구분", "거래수량", "거래단가", "운용사", "비고"]
NONSTOCK_COLUMNS = ["계좌", "자산군", "상품명", "원금", "평가금액", "반영일자", "비고"]
MONTHLY_COLUMNS = ["년월", "저장시각", "통합원금", "통합평가", "통합손익", "통합수익률", "메모"]
TRANSFER_COLUMNS = ["거래일자", "출금계좌", "출금자산군", "입금계좌", "입금자산군", "이체금액", "실현손익", "비고"]
CASHLOG_COLUMNS = ["날짜", "계좌", "구분", "금액", "사유"]


# 체험 화면에서 "수수료·세금 반영"이 적용된 모습을 보여주기 위한 가상 요율(%) — 실제 증권사 요율이 아님.
# stock_app_main.py의 load_fee_rules()가 체험 모드에서 이 값을 그대로 돌려준다(구글시트는 읽지 않음).
DEMO_FEE_RULES = {
    STOCK_ACCOUNT: {"buy_fee": 0.015, "sell_fee": 0.015, "stock_tax": 0.20, "etf_tax": 0.0},
    IRP_ACCOUNT:   {"buy_fee": 0.0,   "sell_fee": 0.0,   "stock_tax": 0.20, "etf_tax": 0.0},
}

def demo_codes() -> list:
    """가상 거래에 쓰이는 종목코드 목록(시세 조회 대상)."""
    return sorted({code for _, code, _, _, _ in _TRADE_PLAN})


def _round_price(p: float) -> int:
    """호가 단위를 흉내 내는 단순 반올림(100원 단위, 5만원 미만은 10원 단위)."""
    unit = 100 if p >= 50_000 else 10
    return int(round(p / unit) * unit)


def _build_trades(price_by_code: dict) -> pd.DataFrame:
    rows = []
    held = {}
    for date_, code, side, amount, ratio in _TRADE_PLAN:
        base = price_by_code.get(code) or FALLBACK_PRICES[code]
        unit_price = max(10, _round_price(float(base) * ratio))
        qty = max(1, int(round(amount / unit_price)))
        if side == "매도":
            qty = min(qty, held.get(code, 0))  # 보유 수량을 넘겨 팔지 않도록 방어
            if qty <= 0:
                continue
            held[code] = held.get(code, 0) - qty
        else:
            held[code] = held.get(code, 0) + qty
        rows.append({
            "종목코드": code, "종목명": STOCK_NAMES[code], "거래일자": date_, "거래구분": side,
            "거래수량": qty, "거래단가": unit_price, "운용사": STOCK_ACCOUNT, "비고": "",
        })
    return pd.DataFrame(rows, columns=TRADE_COLUMNS)


def _build_nonstock() -> pd.DataFrame:
    rows = [
        {"계좌": IRP_ACCOUNT, "자산군": "TDF", "상품명": "체험 TDF 2045",
         "원금": 10_000_000, "평가금액": 10_420_000, "반영일자": "2026-11-20", "비고": ""},
        {"계좌": STOCK_ACCOUNT, "자산군": "현금성자산", "상품명": "예수금",
         "원금": 9_400_000, "평가금액": 9_400_000, "반영일자": "2026-11-20", "비고": ""},
    ]
    return pd.DataFrame(rows, columns=NONSTOCK_COLUMNS)


def _build_monthly() -> pd.DataFrame:
    months = ["2026-03", "2026-04", "2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]
    ends = ["03-31", "04-30", "05-31", "06-30", "07-31", "08-31", "09-30", "10-31"]
    principal = [60_000_000, 60_000_000, 60_000_000, 60_000_000, 58_000_000, 58_000_000, 68_000_000, 66_500_000]
    ratio = [1.004, 1.031, 1.066, 1.052, 1.098, 1.131, 1.162, 1.187]
    rows = []
    for ym, end, p, r in zip(months, ends, principal, ratio):
        ev = int(round(p * r / 1000) * 1000)
        pnl = ev - p
        rows.append({
            "년월": ym, "저장시각": f"2026-{end} 23:50:00", "통합원금": p, "통합평가": ev,
            "통합손익": pnl, "통합수익률": round(pnl / p * 100, 2), "메모": "",
        })
    return pd.DataFrame(rows, columns=MONTHLY_COLUMNS)


def _build_cashlog() -> pd.DataFrame:
    rows = [
        {"날짜": "2026-03-05", "계좌": STOCK_ACCOUNT, "구분": "입금", "금액": 60_000_000, "사유": "최초 투자금"},
        {"날짜": "2026-07-15", "계좌": STOCK_ACCOUNT, "구분": "출금", "금액": 2_000_000, "사유": "생활비"},
        {"날짜": "2026-09-01", "계좌": IRP_ACCOUNT, "구분": "입금", "금액": 10_000_000, "사유": "IRP 추가 납입"},
        {"날짜": "2026-10-20", "계좌": STOCK_ACCOUNT, "구분": "출금", "금액": 1_500_000, "사유": "생활비"},
    ]
    return pd.DataFrame(rows, columns=CASHLOG_COLUMNS)


def build_demo_frames(price_by_code: dict | None = None):
    """(거래이력, 비주식자산, 월별자산스냅샷, 계좌간이체, 현금출납내역) 순서로 반환한다.
    price_by_code: {종목코드: 현재가(원)} — 없거나 None이면 FALLBACK_PRICES를 쓴다."""
    price_by_code = price_by_code or {}
    trade_df = _build_trades(price_by_code)
    nonstock_df = _build_nonstock()
    monthly_df = _build_monthly()
    transfer_df = pd.DataFrame(columns=TRANSFER_COLUMNS)
    cashlog_df = _build_cashlog()
    return trade_df, nonstock_df, monthly_df, transfer_df, cashlog_df
