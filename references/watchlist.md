# watchlist — 계정·소스 등록

자주 확인하는 계정·갤러리·검색어·페이지를 등록해 두면 `scout.py sweep` 한 번으로 새 소식을 모은다.
여기서 "계정 등록"은 감시할 계정을 목록에 올리는 것이다. 로그인 정보는 저장하지 않는다.

## 파일 위치

| 순서 | 위치 | 쓰임 |
|---|---|---|
| 1 | `--watchlist <경로>` | 일회성 |
| 2 | 환경변수 `FAN_SCOUT_WATCHLIST` | 고정 경로 |
| 3 | `./.fan-scout/watchlist.toml` (현재 폴더) | 프로젝트마다 다른 목록 |
| 4 | `~/.fan-scout/watchlist.toml` (`FAN_SCOUT_HOME`로 변경 가능) | 기본 |

- `scout.py watch path` — 지금 쓰는 파일과 state 파일 위치
- `scout.py init` — 예시(`watchlist.example.toml`)를 기본 위치로 복사. `--local`은 현재 폴더, `--blank`는 빈 파일.
- `state.json`(지난 sweep에서 본 항목, 브라우저 확인 시각)은 watchlist 옆에 생긴다. 지우면 처음부터 다시 본다.

스킬 폴더 밖에 있으므로 스킬을 업데이트(git pull)해도 내 목록은 그대로다. 사람에 따라 팔로우 목록이
드러나는 파일이니 공개 저장소에 올리지 않는다.

## 형식 (TOML)

```toml
[profile]
name = "아티스트 이름"
keywords = ["리센느", "RESCENE"]     # 대상이 빠진 요청의 기본 검색어
members = ["원이", "리브"]           # 선택
x_search = ["리센느"]                # sweep 확인 목록에 X 최신순 검색 링크로 나옴 (로그인 필요)

[[source]]
platform = "x"                       # 아래 표 참고
id = "RESCENEofficial"               # 핸들(@ 없이)·채널·갤러리 id·검색어·URL
label = "리센느 공식 X"               # 보고서에 보일 이름
tier = "official"                    # official | press | fan | community
tags = ["artist"]                    # sweep --tag 로 골라 보기
note = "생일 라이브 공지는 당일 이 계정에만"   # 확인 요령 메모
enabled = true                       # false 면 잠시 끄기
```

| platform | id | 수집 방식 | 추가 옵션 |
|---|---|---|---|
| `youtube` | `@handle`, `UC…`, 채널 URL | 스크립트 (RSS, 정확한 시각) | — |
| `dcinside` | 갤러리 id | 스크립트 | `keywords` (없으면 최신 글), `kind`, `recommend = true`(개념글), `pages` |
| `news` | 검색어 | 스크립트 (구글 뉴스) | — |
| `naver` | 검색어 | 스크립트 (API 키 필요) | `naver_kinds = ["news","blog","cafearticle"]` |
| `rss` | 피드 URL | 스크립트 | — |
| `web` | 페이지 URL | 스크립트 | `link_pattern`(새 링크 감지 정규식) — 없으면 본문이 바뀌었는지만. `browser = true`면 브라우저 확인 목록으로 |
| `x`, `instagram`, `threads`, `tiktok` | 핸들 | 브라우저 확인 목록 | — |
| `weverse`, `berriz`, `bubble`, `facebook` | URL·이름 | 브라우저 확인 목록 | — |

`web` 소스는 날짜가 없어서 처음 볼 때는 기준선만 기록하고, 다음 sweep부터 새 링크·변경을 알려 준다.

## 명령으로 등록·삭제

```
scout.py watch add x RESCENEofficial --label "리센느 공식 X" --tier official --tags artist
scout.py watch add youtube @SBSKPOP --label "SBS KPOP" --tier press
scout.py watch add dcinside rescene1 --label "리센느 갤" --keywords "음총팀,생카 추가" --kind mgallery
scout.py watch add web "https://www.hollys.co.kr/news/event/list.do" --label "할리스 이벤트" --tier official --link-pattern "eventView"
scout.py watch add web "https://artist.mnetplus.world/…/contents" --label "Mnet Plus 공지" --tier official --browser
scout.py watch list
scout.py watch remove x RESCENEofficial
```

`add`는 파일 끝에 블록을 덧붙이므로 직접 적어 둔 주석이 지워지지 않는다. 대화 중 사용자가 "이 계정
등록해줘"라고 하면 플랫폼·등급·라벨을 정해 `watch add`를 실행하고, 무엇을 등록했는지 한 줄로 알린다.
등급이 애매하면 공식 인증 여부·운영 주체를 보고 정한다(팬 계정은 `fan`이나 `community`).

## API 키 (선택)

키가 없어도 대부분 동작한다. 키를 넣으면 쓸 수 있는 것이 늘어난다.

| 키 | 늘어나는 것 | 발급 |
|---|---|---|
| `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` | `scout.py naver news/blog/cafearticle/webkr`, sweep의 `naver` 소스 (카페 글 제목·요약 포함) | developers.naver.com → Application → 애플리케이션 등록 → 사용 API에 "검색" 추가 (일 25,000회 무료) |
| `KAKAO_REST_API_KEY` | `scout.py place`가 공식 카카오 로컬 API 사용 | developers.kakao.com → 내 애플리케이션 → 앱 키의 REST API 키 (콘솔에서 카카오맵/로컬 사용 설정이 필요할 수 있음) |

키를 두는 곳 (위가 우선):
1. 환경변수
2. watchlist와 같은 폴더의 `secrets.toml`
3. `~/.fan-scout/secrets.toml`

```toml
# secrets.toml — 절대 공유·커밋하지 말 것
[naver]
client_id = "..."
client_secret = "..."

[kakao]
rest_api_key = "..."
```

`scout.py keys`로 상태를 본다 (값은 출력하지 않는다). 키는 사용자가 직접 발급·입력한다. 대화창에 키를
붙여 넣으면 기록에 남으니, 파일에 직접 넣도록 안내한다.
