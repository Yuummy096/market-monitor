# Daily Market Monitor

전일 미국장 마감 기준 크로스에셋 브리프입니다. PC의 `update_monitor.py`가 돌 때마다 바로 올리고, PC가 꺼진 날은 GitHub Actions가 대신 데이터를 모읍니다(예약 실행은 몇 시간 늦을 수 있음).

- **오늘:** 주요 자산, 핵심 요약, 나스닥 국면, 큰 흐름(위험자산과 안전자산), 섹터 흐름과 ETF 순유입, 테마별 자금 몰림, 주가가 빠질 때 막아주는 자산, 연준 유동성
- **지난 기록:** 섹터·제목·날짜로 찾는 거래일별 브리프
- **노트:** 직접 쓴 시장 코멘트 (하루에 Markdown 파일 하나)

## 계산 기준

| 항목 | 정의 |
|---|---|
| 자산의 1D / 1W / 1M / 1Y | 마지막 값과 해당 시점(또는 그 직전) 값의 차이. 금리는 bp, Fear & Greed는 포인트 |
| 섹터·비율의 1W / 1M / 3M | 5 / 21 / 63거래일 상대 수익률. 섹터는 SPY 대비 |
| 상태 | 강세(3M+, 1M+), 회복(3M−, 1M+), 둔화(3M+, 1M−), 약세(3M−, 1M−). 5거래일 연속 확인된 뒤에만 바뀜 |
| ETF 자금 | (발행 주식 수 변화) × NAV. State Street ETF만, 주식 분할은 제외 |
| 테마 자금 몰림 | 종목별 거래대금 ÷ 직전 20일 중간값의 기하평균 ÷ 그날 전체 종목의 중간값. 1.5배 이상 + SPY보다 1%p 초과 상승 + 절반 이상 동참이면 신호. 테마와 종목은 `scripts/themes.py`에서 수정 |
| 순유동성 | 연준 자산 − 재무부 계좌(TGA) − 역레포(RRP). 그 세션까지 발표된 값만 사용 |
| σ | 하루 변동 ÷ 직전 60거래일 일간 변동의 표준편차 |
| 나스닥 국면 | QQQ 60일 지수이동평균의 기울기(최근 3거래일, 하루 평균). +0.10% 초과 상승추세(+0.05% 아래에서 끝), −0.10% 미만 하락추세(0 위에서 끝), 나머지 횡보장. 횡보장에서 20일선 기울기가 +0.25%를 넘으면 상승추세 초기. 절반쯤 오면 전환 조짐 표시. 10년물 금리 3개월 방향·VIX·공포탐욕·매매일지 점수는 참고 |
| 큰 흐름 | 반도체/S&P 500, 경기민감/방어 업종, 하이일드/국채, S&P 500/금을 같은 변동성으로 맞춰 평균한 선. 2004~2014년과 2015~2026년 모두 상승장과 하락장을 구분한 비율만 사용 (`scripts/flow.py`) |
| 막아주는 자산 | S&P 500과 10년물 금리·달러·금의 60일 상관(플러스 = 주가 하락 때 이득). ±0.2 기준 |

자동 업데이트를 시작하기 전 날짜는 소급 작성으로 표시합니다. 같은 기준을 쓰고, 그 날짜까지의 데이터만 사용했습니다. 가격 수준은 최신 거래일에만 표시합니다.

---

## 설정 (처음 한 번)

1. GitHub에서 **New repository** → 이름 `market-monitor`, **Public**, README 추가하지 않고 생성
2. **Settings → Pages → Build and deployment → Source**를 **GitHub Actions**로 변경
3. 저장소 첫 화면의 **uploading an existing file** → 이 폴더 **안의 내용 전체**를 끌어다 놓고 **Commit changes**
   - 그다음 **Add file → Create new file** → 이름에 `.github/workflows/daily.yml` 입력 → `daily.yml` 내용을 붙여넣고 **Commit changes** (이때 첫 배포가 시작됩니다)
4. **Actions** 탭에서 초록색 체크가 뜨면 `https://<아이디>.github.io/market-monitor/` 로 접속
5. **Actions → Daily update → Run workflow**로 데이터 수집이 되는지 한 번 확인

## 노트 쓰기

- `https://<아이디>.github.io/market-monitor/?write#/notes` 를 한 번 열면 그 브라우저에만 **노트 쓰기** 링크가 보입니다. 누르면 날짜가 채워진 GitHub 편집 화면이 열리고, 저장하면 몇 분 안에 사이트에 올라갑니다.
- 파일 이름은 `notes/2026-12-23.md` 형식, 첫 줄 `# 제목`. 형식은 `notes/_template.md` 참고

## 텔레그램도 여기서 보내기 (선택)

**Settings → Secrets and variables → Actions**에 `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`를 넣으면 새 세션마다 발송합니다. 넣은 뒤에는 노트북 예약 작업을 꺼야 두 번 오지 않습니다. **토큰을 파일에 적어 올리지 마세요.**

`FRED_API_KEY`를 넣으면 PC가 꺼진 날에도 연준 유동성이 표시됩니다. HY·IG 스프레드(ICE BofA)는 재배포가 제한된 데이터라 사이트에는 올리지 않습니다.

## PC와 연결

PC 폴더의 `site_setup.bat`을 한 번 실행하면 GitHub 키를 만들어 저장하고, 그 뒤로는 `update_monitor.py`가 끝날 때 `scripts/publish.py`가 바뀐 데이터만 올립니다. 키는 OneDrive 밖(`%LOCALAPPDATA%\MarketMonitor`)에 저장되며 1년 뒤 만료되면 같은 파일을 다시 실행하면 됩니다.
