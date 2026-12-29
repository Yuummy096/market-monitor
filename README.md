# Daily Market Monitor

전일 미국장 마감 기준 크로스에셋 브리프입니다. GitHub Actions가 화~토 아침(한국 시간)에 데이터를 모아 GitHub Pages에 올립니다.

- **오늘:** 핵심 요약 최대 5줄, 섹터 성과와 자금 흐름 신호, 평소 변동성 대비 자산별 움직임
- **지난 기록:** 섹터·제목·날짜로 찾는 거래일별 브리프
- **노트:** 직접 쓴 시장 코멘트 (하루에 Markdown 파일 하나)

## 계산 기준

| 항목 | 정의 |
|---|---|
| 1D / 1W / 1M / 1Y | 마지막 값과 해당 시점(또는 그 직전) 값의 차이. 금리·스프레드는 bp, Fear & Greed는 포인트 |
| σ | 하루 변동 ÷ 직전 60거래일 일간 변동의 표준편차 |
| 자금 흐름 | SPY와 0.5%p 이상 차이 + 거래량이 20일 평균의 1.3배 이상. 가격·거래량 추정치이며 실제 펀드 자금 집계가 아님 |
| 상관관계 | 일간 변동의 20일 상관. 현재, 1주 전, 1개월 전 비교 |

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

`FRED_API_KEY`를 넣으면 HY·IG 스프레드도 표시됩니다.

## 클라우드에서 수집이 막힐 때

노트북에서 엑셀로 만들 수 있습니다: `python scripts/build.py --xlsx "..\Daily_Market_Monitor.xlsx"` 실행 후 `data` 폴더를 다시 업로드
