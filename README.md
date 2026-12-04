# ARIC 정적 사이트

Google Sites 내보내기의 HTML 81개를 HTML5 UP의 Future Imperfect로 이전했습니다. 공개 메뉴에 없던 국가별 자료, 한국어 코로나19 현황판, 백업 및 샘플 페이지도 포함했습니다. **배포 대상은 [public/](public/) 폴더의 내용 전체입니다.**

## 홈과 연구진 페이지

홈 상단은 서울대학교 아시아연구소 로고, ARIC의 한영 명칭과 소개, 아시아 지도로 구성했습니다. 그 아래에 2026 한-아세안 통계집과 GDI Country Studies를 포함한 주요 업데이트와 자료 바로가기를 배치했습니다. 전체 소식과 행사 정보는 [What’s New](public/notice/whats-new/index.html), 데이터·연구·협력기관은 [Data, research & partners](public/home/overview/index.html)에서 볼 수 있습니다. 기존 홈의 섹션 앵커는 해당 페이지로 이동하며 `URL-MAPPING.csv`에도 기록했습니다. 홈의 지도는 [Natural Earth의 공개 도메인 육지 데이터](https://www.naturalearthdata.com/downloads/110m-physical-vectors/110m-land/)를 사용합니다.

[Who we are](public/home/who-we-are/index.html)는 이름·직함·약력을 같은 순서로 배치했습니다. 원본 사진이 있는 세 명에게만 4:5 썸네일을 사용하며, 원본 이미지도 배포본에 포함합니다.

## 로컬 실행

작업 폴더 **google aric**에서 다음 명령을 실행합니다. Python 3이 필요합니다.

```powershell
py -3 -m http.server 8000 --bind 127.0.0.1 --directory .\aric-static\public
```

[홈](http://127.0.0.1:8000/)에서 각 메뉴로 이동할 수 있습니다. 서버는 `Ctrl+C`로 종료합니다. 외부 문서와 임베드는 인터넷 연결과 해당 서비스의 공개 권한을 사용합니다.

## 배포와 기존 URL

1. 정적 호스팅의 문서 루트에 `public/`의 내용 전체를 업로드합니다. 빌드 명령은 필요 없습니다. 폴더 이름과 한글 파일명은 UTF-8 그대로 유지합니다.
2. 각 디렉터리의 기본 문서를 `index.html`로 설정합니다. 기존 슬래시 없는 주소를 해당 디렉터리의 슬래시 있는 주소로 정규화합니다. `/notice/annoncement`의 철자를 포함해 확인된 공개 경로를 유지했습니다. 한국어 코로나19 현황판 경로에는 인코딩된 URL 요청도 허용합니다.
3. [URL-MAPPING.csv](URL-MAPPING.csv)를 기준으로 `/home`과 `/home/`은 `/`로, 원본에서 발견된 `/data-service/data-archive/un-sdgs`는 `/data-service/socio-economic-data/un-sdgs/`로 서버 측 301을 설정할 수 있습니다. 이 두 경로에는 기본 정적 호스팅용 HTML 이동 페이지도 포함했습니다.
4. 운영 서버와 같은 설정의 미리보기에서 홈, `/home/who-we-are`, `/notice/annoncement`, 한글 경로, 외부 다운로드와 대시보드를 다시 열어 봅니다.

공개 도메인과 DNS, Google Drive 공유 권한은 변경하지 않았습니다.

## 페이지와 본문 검증

- 공개 사이트에서 기존 주소를 확인한 내보내기 페이지는 80개입니다. 홈의 `/`와 `/home` 별칭을 포함해 공개 경로 81개를 기록했습니다. `SDGs_Kyrgyzstan.html`은 기존 공개 주소가 확인되지 않아 `/research-projects/sdgs-progress-2021/sdgs_kyrgyzstan/`에 배치했습니다.
- 로컬 HTTP 서버에서 원본 페이지 81개, 홈에서 분리한 페이지 2개, 이동 페이지 2개를 확인했습니다. 기존 슬래시 없는 경로 80개, 내부 링크와 프래그먼트 ID를 검사했고, 이미지 578개는 바이트 단위로 원본과 일치했습니다. 이전 페이지에서 본문과 이미지 순서를 확인했고, 연구진 카드의 이름·직함과 사진도 대조했습니다. All Pages 메뉴와 `/sitemap/` 페이지는 제거했습니다. [로컬 검사 결과](migration/local-results.json)
- GDP 비교 표는 정적 HTML 표로 옮겼습니다. 팩트시트 맵은 뷰어, 원본 `.mmap` 다운로드, 미리보기 이미지와 텍스트 목차를 제공합니다. 내보내기에 로드 실패로 표시된 Looker Studio 임베드 7곳은 같은 섹션의 공개 페이지에서 원본 주소를 복구했습니다. [복구 근거](migration/recovered-embeds.json)

## 데스크톱·모바일 및 키보드 검증

Chrome에서 콘텐츠 페이지 83개를 1,440px, 390px, 320px로 각각 렌더링했습니다. 총 249회 검사에서 가로 넘침이 없었습니다. 메뉴, 기존 홈 앵커, 로컬 Inter 로딩, 자료 카드와 연구진 카드의 정렬, 모션 감소 설정을 확인했습니다. [브라우저 검사 결과](migration/browser-results.json) · [연구 프로젝트](migration/screenshots/research-projects-1440.png) · [사회경제 데이터](migration/screenshots/socio-economic-data-1440.png)

## 다운로드·외부 임베드 검증

- 외부 URL 797개 중 720개는 HTTP 접근이 확인됐습니다. 연결 미검증 25개, 원본 응답 없음 34개, 외부 서버 제한·오류 18개는 원본 페이지와 항목명을 함께 기록했습니다. 동일 URL이 여러 페이지에 있으면 각 페이지를 표시했습니다. [전체 외부 검사](EXTERNAL-CHECKS.csv) · [외부 확인 필요 목록](EXTERNAL-PENDING.csv)
- 2026 한-아세안 통계집은 첨부된 웹용 본문 PDF를 사이트에서 직접 제공합니다. 표지는 인쇄용 PDF의 앞표지를 사용합니다.
- Chrome에서 Google Sheets 문서와 공개 차트, Looker Studio의 국가 팩트시트·QDEB·무역 보고서, Cloud Run 대시보드, 팩트시트 맵과 YouTube 플레이어 로딩을 확인했습니다. 외부 임베드마다 원본 열기 링크를 제공합니다. HTTP 응답이 확인된 나머지 외부 임베드의 개별 상호작용은 외부 검사표에서 별도 상태로 표시했습니다. [브라우저 임베드 검사](migration/browser-embeds.json)

## 배포 전 확인할 자료

- 한국어판은 `/ko/` 아래에 있고, 언어 전환 버튼은 같은 페이지의 상대 언어 버전을 엽니다. 영어 원문으로 제공하는 연구 자료와 외부 대시보드는 기존 출처를 사용합니다.
- `ARIC and COVID-19 : 2020 .05 - 2022.05`는 원본의 상대 링크가 가리키는 파일이 없습니다. 버튼 문구는 보존했으며 연결하려면 원본 자료 주소가 필요합니다. [원본 누락 및 처리 내역](MISSING-ITEMS.csv)
- `Home_backup`, `sample page`, `SDGs_Sample`, `Untitled page`는 내보내기 범위에 따라 포함했습니다. 이 페이지들과 공개 주소 미확인 페이지에는 `noindex`를 적용했습니다. URL 매핑에서 게시 범위를 확인합니다.
- ASEAN WB & IMF 내장 대시보드의 World Bank 조회는 11개국을 한 번에 요청하도록 조정했습니다. 인구 지표 차트에서 데이터 385개를 확인했습니다. IMF 지표는 브라우저에서 응답을 확인하지 못해 대시보드 아래에 IMF DataMapper 열기 링크를 추가했습니다. ASEAN & Korea in Figures의 Looker Studio 보고서는 프레임 응답을 확인했으며, 데이터 표시 여부는 배포 주소에서 다시 확인합니다. [내장 대시보드 검사](migration/browser-dashboard.json) · [IMF DataMapper](https://www.imf.org/external/datamapper/)

## 유지보수와 라이선스

`migration/build_site.py`로 원본 두 폴더에서 산출물을 재생성할 수 있습니다. 작업 폴더에서 `py -3 -B -X utf8 .\aric-static\migration\build_site.py`를 실행합니다. 생성 및 검사 도구는 Python 3과 `beautifulsoup4`, `requests`, `Pillow`를 사용합니다. 브라우저 검사에는 Chrome과 `websocket-client`가 추가로 필요합니다.

한국어 문구는 `migration/ko.tsv`에서 관리합니다. 기존 정적 HTML에서 한국어판을 갱신하려면 `python migration/build_korean.py`를 실행합니다.

팩트시트 비교표는 2026 한-아세안 통계집과 V-Dem v16에서 가져온 행을 사용합니다. `python migration/build_factsheet_data.py`로 CSV와 브라우저 데이터를 재생성합니다. 통계집 표 번호·단위·관측 시점은 CSV에 포함됩니다. V-Dem 국가·연도 원본을 다시 추출하려면 `pyreadr`와 `pandas`를 설치하고 `--vdem-rdata`에 [V16 데이터 파일](https://github.com/vdeminstitute/vdemdata/tree/V16/data) 경로를 지정합니다. 기존 2021 SDG 보고서와 Looker Studio 자료는 기존 연구 기록으로 열 수 있습니다.

일반 Factsheet 비교표는 유엔 M49 기준 아시아 국가·지역을 다룹니다. `python migration/build_asia_factsheet_data.py`로 세계은행 WDI, 유엔 경제사회국 국제이주민 통계와 V-Dem에서 아시아 CSV와 브라우저 데이터를 재생성합니다. `pyreadr`와 `pandas`가 필요하며, 원자료의 고정 버전과 지표 코드는 CSV에 포함됩니다. 한-아세안 통계집과 ASEAN WB·IMF 대시보드의 비교표는 별도의 아세안 자료를 사용합니다.

아시아 비교 지도는 [Natural Earth 지도 경계](https://www.naturalearthdata.com/downloads/50m-cultural-vectors/)를 사용합니다. 지도 경계를 다시 생성하려면 `shapely`를 설치하고 `python migration/build_factsheet_map.py`를 실행합니다.

Future Imperfect의 저작자 표시를 각 콘텐츠 페이지의 푸터에 유지했고, 템플릿과 함께 제공된 라이선스 원문도 포함했습니다. [HTML5 UP 라이선스](https://html5up.net/license) · [동봉 라이선스](public/LICENSE-HTML5-UP.txt)

Inter 4.1의 일반체와 기울임체 가변 WOFF2 파일은 `public/assets/fonts/`에 포함했습니다. Inter가 지원하지 않는 글자는 기기에 설치된 한글·시스템 글꼴을 사용합니다. [Inter 공식 배포처](https://rsms.me/inter/) · [동봉 SIL Open Font License](public/assets/fonts/LICENSE.txt)

