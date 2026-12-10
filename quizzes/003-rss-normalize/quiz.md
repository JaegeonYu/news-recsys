# 퀴즈: PR 03 RSS 수집 + URL 정규화·중복 제거

읽을 파일: `pipeline/src/pipeline/collector/urls.py`, `pipeline/src/pipeline/collector/rss.py`, `pipeline/src/pipeline/collector/store.py`, `pipeline/src/pipeline/collector/__main__.py`

## Q1. URL을 `clean_url`(저장용)과 `dedup_key`(중복 판정용) 두 가지로 나눈 이유로 가장 알맞은 것은?
- A. 두 함수를 합치면 실행 속도가 느려져서
- B. PostgreSQL의 UNIQUE 제약은 정규화된 URL에만 걸 수 있어서
- C. 중복 판정에는 http→https, `www.` 제거처럼 "같은 글일 가능성이 높은" 차이까지 지워야 하지만, 그렇게 바꾼 주소는 실제로 열리지 않을 수 있다. 그래서 사용자에게 보여줄 주소는 열리는 모양(추적 파라미터만 제거)으로 따로 둔다
- D. `dedup_key`는 원래 URL로 되돌릴 수 있어야 해서

## Q2. 다음 중 `url_hash`가 서로 **다르게** 나오는 쌍은?
- A. `https://ex.com/post`와 `http://www.ex.com/post/`
- B. `https://ex.com/Post`와 `https://ex.com/post`
- C. `https://ex.com/a?b=2&a=1`과 `https://ex.com/a?a=1&b=2`
- D. `https://ex.com/a#comments`와 `https://ex.com/a?utm_source=rss`

## Q3. HN으로 먼저 저장된 글(요약 없음, 점수 3)이 나중에 RSS로 다시 들어왔다(요약 "요약", 점수 없음). 저장 후 그 행의 상태는?
- A. 새 행이 하나 더 생겨 두 행이 된다
- B. 한 행 그대로이고, 요약은 "요약"으로 채워지며 점수 3과 처음 제목·source_id는 유지된다
- C. 한 행 그대로이고, 모든 컬럼이 RSS 값으로 바뀌어 점수가 NULL이 된다
- D. 한 행 그대로이고 아무 컬럼도 바뀌지 않는다

## Q4. `run_rss`에서 피드마다 `with conn.transaction():`으로 따로 커밋하는 이유는?
- A. 한 피드의 저장 중 오류가 다른 피드에서 이미 저장한 글까지 되돌리지 않게 하려고. 피드 단위로 실패를 격리한다
- B. psycopg는 한 트랜잭션에 INSERT를 100개까지만 넣을 수 있어서
- C. 트랜잭션을 나누면 중복 판정(url_hash)이 더 정확해져서
- D. HN 수집과 같은 트랜잭션을 공유하려고

## Q5. `sync_rss_sources`가 `feeds.toml`의 피드를 sources에 반영할 때 `enabled`를 건드리지 않는 이유는?
- A. `enabled` 컬럼은 Flyway만 바꿀 수 있어서
- B. RSS 출처는 항상 켜져 있어야 해서
- C. `ON CONFLICT`에서는 BOOLEAN 컬럼을 갱신할 수 없어서
- D. 문제가 있는 피드를 DB에서 꺼 두었는데, 다음 수집 때 파일과 다시 맞추면서 도로 켜지면 안 되기 때문에
