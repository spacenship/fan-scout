# fan-scout

**한국 웹·SNS·커뮤니티에서 아이돌·팬덤·브랜드·방송 정보를 모으고 검증하는 Claude 스킬**

팬페이지·일정표를 운영하다 보면 매일 같은 곳을 돌아다니게 됩니다. 공식 X와 인스타, 유튜브,
팬 플랫폼 공지, 판매처 이벤트 페이지, 방송사 편성표, 디시 갤러리, 총공팀 공지… fan-scout는 그 순회를
Claude가 대신하도록 만든 스킬입니다.

- 로그인 없이 읽히는 출처는 **스크립트로 빠르게** 읽고 (정확한 게시 시각까지)
- 브라우저가 필요한 출처는 **확인 목록과 요령**을 주고
- 자주 보는 계정·갤러리·검색어를 **등록(watchlist)** 해 두면 "새 소식 있어?" 한마디로 한 번에 훑고
- 모은 내용을 **출처·시각(KST)·신뢰도**와 함께 정리합니다

> English: A Claude Code / Agent skill for collecting and fact-checking K-pop, fandom, brand and TV
> information from Korean web sources (X, Instagram, YouTube, DC Inside, Naver, Google News, KBS/MBC
> listings, Kakao Map, app stores, shop notices), with a registered watchlist of accounts and a
> "what's new" sweep. Python standard library only.

## 할 수 있는 것

| 출처 | 방법 | 명령 |
|---|---|---|
| X 글 하나 (본문·시각·이미지·인용글) | 스크립트, 로그인 불필요 | `scout.py x <url>` |
| X 프로필·검색 | 브라우저 (검색은 사용자가 로그인해 둔 경우) | 확인 목록 + JS 조각 |
| 인스타그램 캡션·최근 글 | 브라우저 | JS 조각 |
| 유튜브 검색 / 채널 새 영상 / 영상 정보 | 스크립트 | `yt search`, `yt channel`, `yt video` |
| 디시인사이드 갤러리 검색·글 읽기 | 스크립트 | `dc search`, `dc list`, `dc post` |
| 뉴스 | 스크립트 (구글 뉴스 RSS) | `news` |
| 네이버 뉴스·블로그·카페(제목) | 스크립트 (네이버 API 키) | `naver` |
| KBS·MBC 편성표 | 스크립트 | `tv` |
| 웹페이지 메타·이미지·JS 변수(재고 등) | 스크립트 | `page` |
| 단축 링크 (t.co, naver.me) | 스크립트 | `resolve` |
| 카카오맵 장소 ID | 스크립트 | `place` |
| 앱스토어 ID / 플레이 패키지 확인 | 스크립트 | `app`, `play` |
| 긴 공지 이미지 | 받아서 잘라 읽기 | `download`, `slice` |
| 요일·D-day·UTC→KST | 스크립트 | `date` |
| 등록 목록 새 소식 | 스크립트 + 브라우저 확인 목록 | `sweep` |

## 설치

필요한 것: [Claude Code](https://claude.com/claude-code) (또는 스킬을 지원하는 Claude 환경), Python 3.11 이상.
추가 패키지는 필요 없습니다 (긴 이미지 자르기만 선택적으로 Pillow 사용).

```bash
# macOS / Linux
git clone https://github.com/spacenship/fan-scout ~/.claude/skills/fan-scout

# Windows (PowerShell)
git clone https://github.com/spacenship/fan-scout "$env:USERPROFILE\.claude\skills\fan-scout"
```

설치 후 Claude Code를 다시 열면 스킬 목록에 `fan-scout`가 보입니다.

## 처음 설정

```bash
cd ~/.claude/skills/fan-scout/scripts
python scout.py doctor          # 환경 점검 (--online 을 붙이면 주요 출처 접속도 시험)
python scout.py init            # ~/.fan-scout/watchlist.toml 생성 (예시 복사)
```

`~/.fan-scout/watchlist.toml`을 열어 내 아티스트와 계정으로 바꾸거나, Claude에게 "이 계정 등록해줘"라고
말하면 됩니다. 형식은 [references/watchlist.md](references/watchlist.md)에 있습니다.

선택: 네이버 검색 API·카카오 REST API 키를 넣으면 네이버 블로그·카페 제목 검색과 공식 카카오 장소 검색을
씁니다. `python scout.py keys`로 넣는 곳을 확인하세요. 키와 watchlist는 스킬 폴더 밖에 있어서 스킬을
업데이트해도 그대로 남고, 저장소에 올라가지 않습니다.

## 이렇게 쓰세요

Claude에게 평소처럼 말하면 됩니다.

- "새 소식 있어?" → 등록한 소스를 훑고, 브라우저로 볼 곳까지 확인해서 주제별로 정리
- "이번 주 음악중심 출연이랑 실시간 투표 시간 확인해줘"
- "이 디시 글 원문 찾아서 날짜 확인해줘 https://gall.dcinside.com/…"
- "할리스 이벤트 페이지 등록해 두고 새 이벤트 올라오면 알려줘"
- "@SBSKPOP 유튜브 채널 등록해줘"
- "이 naver.me 링크 장소 ID 뽑아줘"

직접 실행해도 됩니다.

```bash
python scout.py sweep                       # 새 소식
python scout.py x https://x.com/…/status/…  # X 글
python scout.py dc search rescene1 "생카 추가" --since 3d
python scout.py tv mbc 12/5 --grep 음악
python scout.py yt channel @RESCENE_official
```

## 원칙

이 스킬은 공개된 정보를 사람이 하던 방식대로, 더 빨리 확인하는 도구입니다.

- **읽기만** — 좋아요·리포스트·댓글·팔로우·응모·투표·구매를 하지 않습니다.
- **비밀번호를 다루지 않음** — 계정 등록은 감시 목록이지 로그인 정보가 아닙니다. 로그인이 필요한 곳은
  사용자가 브라우저에서 직접 로그인합니다.
- **차단을 우회하지 않음** — 403·로그인 벽·캡차·봇 확인이 나오면 다른 출처를 찾거나 사용자에게 묻습니다.
  미러·대체 프런트엔드를 쓰지 않습니다.
- **약관 존중** — 봇·AI 수집을 금지한 사이트는 긁지 않습니다.
- **적게, 천천히** — 같은 호스트에 요청 간격을 두고, 필요한 페이지만 엽니다.
- **출처 표기** — 원문을 통째로 옮기지 않고 요약과 링크로 정리합니다.

## 구조

```
fan-scout/
├── SKILL.md                    # Claude가 읽는 작업 지침
├── references/
│   ├── platforms.md            # 플랫폼별 요령과 막힌 곳
│   ├── verification.md         # 출처 등급·검증 기준·보고 형식
│   ├── browser-recipes.md      # 브라우저용 자바스크립트 조각
│   └── watchlist.md            # 등록 목록 형식·API 키
├── scripts/
│   ├── scout.py                # CLI
│   └── fanscout/               # 모듈 (net, x, youtube, dcinside, news, korea, web, sweep …)
├── tests/test_offline.py       # 네트워크 없이 도는 테스트
└── watchlist.example.toml      # 예시 등록 목록
```

테스트: `python -m unittest discover -s tests`

## 주의

- 여러 출처가 **비공식·공개 엔드포인트**(웹페이지가 쓰는 주소)입니다. 사이트가 바뀌면 동작이 멈출 수 있고,
  그럴 때 스크립트는 오류와 함께 대안(브라우저 등)을 알려 줍니다.
- 확인 시점은 2026년 12월입니다. 바뀐 점을 발견하면 이슈나 PR로 알려 주세요.
- 수집한 정보의 최종 확인과 게시 책임은 사용하는 사람에게 있습니다.

## 라이선스

MIT
