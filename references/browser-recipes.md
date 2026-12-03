# 브라우저 요령

스크립트로 못 읽는 곳(X 프로필·검색, 인스타, 자바스크립트 페이지)에서 쓰는 방법이다. 아래 조각은
페이지 안에서 자바스크립트를 실행하는 도구(앱 내장 브라우저의 javascript 도구, Claude in Chrome의
javascript 도구 등)로 실행한다. 그런 도구가 없으면 페이지 텍스트 읽기 + 스크린샷으로 대신한다.

원칙:
- 읽기만 한다. 클릭은 탭 이동·더 보기·펼치기 정도만. 좋아요·팔로우·댓글·응모·투표·구매 버튼은 누르지 않는다.
- 브라우저에 로그인된 계정은 사용자의 것이다. 로그인 화면이 나오면 사용자에게 직접 로그인해 달라고 한다.
  비밀번호·인증코드를 입력하지 않는다.
- 사이트가 "허용되지 않음/차단"으로 거부하면 같은 곳을 다른 주소로 재시도하지 말고 다른 출처로 간다.
- 무한 스크롤은 필요한 기간까지만 내린다.

## X — 프로필·검색 결과에서 글 목록 뽑기

`x.com/<핸들>`(또는 `/with_replies`, 검색 결과 페이지)을 연 뒤 실행:

```js
await new Promise(r => setTimeout(r, 1500));               // 타임라인 로딩 대기
const top = [...document.querySelectorAll('article')]
  .filter(a => !a.parentElement.closest('article'));        // 인용글(중첩 article) 제외
top.map(a => {
  const t = a.querySelector('time');
  const ctx = a.querySelector('[data-testid="socialContext"]')?.innerText || '';
  return {
    time: t?.getAttribute('datetime'),                        // UTC → scout.py date 로 KST 변환
    url: t?.closest('a')?.href,
    pinned: /Pinned|고정/.test(ctx),
    repost: /reposted|재게시/.test(ctx),
    text: a.querySelector('[data-testid="tweetText"]')?.innerText || '',
    quoted: !!a.querySelector('div[role="link"] [data-testid="tweetText"]'),
    links: [...a.querySelectorAll('[data-testid="tweetText"] a[href^="https://t.co/"]')]
      .map(x => ({ tco: x.href, shown: x.innerText.replace(/\s+/g, '') })), // 긴 주소는 …로 잘림 → resolve
    images: [...a.querySelectorAll('img[src*="pbs.twimg.com/media"]')].map(i => i.src.replace(/&name=\w+/, '&name=orig')),
  };
});
```

- 이모지는 이미지라 `innerText`에서 빠진다. 정확한 원문이 필요하면 `scout.py x <url>`로 다시 읽는다.
- 더 오래된 글: `window.scrollBy(0, 2500)` 후 잠시 기다렸다 다시 실행하고, URL로 중복을 걸러 낸다.
  "마지막 확인" 시각보다 오래된 글이 나오면 멈춘다.
- 글 하나의 전체 본문·수정 이력은 `x.com/<핸들>/status/<id>`, `/history`를 연다.
- 검색 주소: `https://x.com/search?q=<URL 인코딩한 검색어>&src=typed_query&f=live` (최신순).

## 인스타그램 — 프로필 최근 글과 캡션

`instagram.com/<핸들>/`을 연 뒤 실행 (같은 출처 fetch라 로그아웃으로도 동작):

```js
await new Promise(r => setTimeout(r, 2500));
const codes = [...new Set([...document.querySelectorAll('a[href*="/p/"], a[href*="/reel/"]')]
  .map(a => a.getAttribute('href').match(/\/(p|reel)\/([\w-]+)/)?.[2]).filter(Boolean))];
const dec = s => { const t = document.createElement('textarea'); t.innerHTML = s; return t.value; };
const out = [];
for (const c of codes.slice(0, 12)) {                        // 필요한 만큼만
  const h = await fetch('/p/' + c + '/').then(r => r.text());
  const cap = h.match(/<meta property="og:description" content="([^"]*)"/);
  const img = h.match(/<meta property="og:image" content="([^"]*)"/);
  out.push({ url: 'https://www.instagram.com/p/' + c + '/', caption: cap && dec(cap[1]), image: img && dec(img[1]) });
}
out;
```

- 캡션은 "좋아요 수, 댓글 수 - 계정 - 날짜: "본문"" 형식. 고정 게시물이 앞에 오니 날짜로 정렬해서 본다.
- 이미지 URL은 `scout.py download`로 받는다.

## 자바스크립트로 그리는 페이지(SPA) 읽기

- 먼저 페이지 텍스트 읽기 도구를 쓴다. 비어 있으면 2~3초 기다렸다 다시.
- 목록의 링크 모으기:
  ```js
  [...document.querySelectorAll('a[href]')].map(a => [a.innerText.trim().slice(0, 60), a.href])
    .filter(([t, h]) => /notice|contents|event|공지/i.test(h + t));
  ```
- 페이지 안 이미지(공지가 이미지일 때):
  ```js
  [...document.images].map(i => i.currentSrc || i.src).filter(s => !/icon|logo|sprite/i.test(s));
  ```
  받은 뒤 `scout.py download` → `scout.py slice`로 읽는다.

## 새 창으로 열리는 링크 주소 얻기

버튼이 `window.open`으로 새 창을 띄우는 경우, 열지 않고 주소만 얻는다:

```js
window.__opened = []; window.open = (u) => { window.__opened.push(u); return null; };
// 그다음 해당 버튼을 클릭 → window.__opened 확인
```

## 커뮤니티 글 안의 X 임베드

디시 글은 `scout.py dc post`가 `data-x-url`을 뽑아 준다. 다른 게시판이면:

```js
[...document.querySelectorAll('[data-x-url], blockquote.twitter-tweet a, a[href*="x.com/"][href*="/status/"], a[href*="twitter.com/"][href*="/status/"]')]
  .map(e => e.dataset?.xUrl || e.href);
```
