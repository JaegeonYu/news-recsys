# 퀴즈: PR 02 Collector 골격 + Hacker News 수집

읽을 파일: `pipeline/src/pipeline/collector/hn.py`, `pipeline/src/pipeline/collector/store.py`, `pipeline/src/pipeline/collector/__main__.py`, `pipeline/tests/test_hn.py`

## Q1. `collect()`에서 인기글 ID 목록 조회가 실패할 때와 글 하나의 조회가 실패할 때를 다르게 처리한다. 그 동작과 이유로 알맞은 것은?
- A. 둘 다 예외를 올린다. 하나라도 실패하면 데이터가 불완전하므로 이번 수집 전체를 버린다
- B. 둘 다 로그만 남기고 빈 목록을 돌려준다. 수집기가 절대 죽지 않게 하려고
- C. ID 목록 실패는 예외를 올리고(수집할 대상 자체가 없음), 글 하나의 실패는 그 글만 건너뛴다. 일시적인 오류 한 건 때문에 나머지 99건을 잃지 않으려고
- D. 글 하나가 실패하면 성공할 때까지 즉시 무한 재시도한다

## Q2. `asyncio.Semaphore(concurrency)`로 동시 요청 수를 제한하는 이유는?
- A. HN API는 글 하나당 요청 하나라서 100건을 한꺼번에 보내면 상대 서버에 부담을 주고 차단·오류가 늘 수 있으므로, 병렬로 빠르게 받되 동시에 열린 요청 수에 상한을 두려고
- B. asyncio는 세마포어 없이는 요청을 병렬로 보낼 수 없어서
- C. 결과 목록의 순서를 HN 인기 순위와 같게 유지하려고
- D. httpx.AsyncClient가 스레드 안전하지 않아서

## Q3. `save_articles`의 `ON CONFLICT (url_hash) DO UPDATE SET hn_score = COALESCE(EXCLUDED.hn_score, articles.hn_score)`에 대한 설명으로 옳은 것은?
- A. 같은 글이 다시 수집되면 제목·URL을 포함해 모든 컬럼을 새 값으로 덮어쓴다
- B. 같은 글이면 새 행을 넣지 않고, 새로 받은 점수가 있으면 그 값으로, 없으면(NULL) 기존 점수를 그대로 둔다. 시간이 지나며 바뀌는 HN 점수는 최신으로 유지하고, 점수가 없는 출처가 기존 값을 지우지 못하게 한다
- C. COALESCE는 두 값 중 큰 값을 고르므로 점수는 줄어들지 않는다
- D. `ON CONFLICT DO NOTHING`과 결과가 같다

## Q4. `RETURNING (xmax = 0) AS inserted`는 무엇을 판별하는가?
- A. 행이 삭제되었는지 여부
- B. 트랜잭션이 커밋되었는지 여부
- C. 이번 문장이 새 행을 INSERT했는지(true), 충돌로 기존 행을 UPDATE했는지(false). 새로 만든 행은 아직 어떤 트랜잭션도 지우거나 고치지 않았으므로 xmax가 0이다
- D. 테이블에 다른 행이 하나도 없는지 여부

## Q5. `run_hn`은 HN 조회를 모두 끝낸 뒤에 DB에 연결하고, `with psycopg.connect(...)` 블록 안에서 저장과 `last_fetched_at` 갱신을 한 번에 처리한다. 저장 도중 예외가 나면 어떻게 되는가?
- A. 블록을 빠져나갈 때 롤백되어 이번 수집의 글 저장과 `last_fetched_at` 갱신이 모두 반영되지 않는다. "수집 시각은 갱신됐는데 글은 일부만 저장됨" 같은 어긋난 상태가 생기지 않는다
- B. 예외 직전까지 저장된 글은 커밋되고, `last_fetched_at`만 갱신되지 않는다
- C. psycopg가 실패한 문장만 자동으로 재시도한다
- D. 연결이 닫히지 않고 남아 있다가 다음 수집에서 재사용된다
