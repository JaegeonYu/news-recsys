# 퀴즈: PR 04 수집 스케줄링, 출처별 실패 격리와 재시도

읽을 파일: `pipeline/src/pipeline/collector/retry.py`, `pipeline/src/pipeline/collector/scheduler.py`, `pipeline/src/pipeline/collector/__main__.py`, `db/migration/V2__add_source_failure_tracking.sql`

## Q1. `retry.get`이 다시 시도하지 **않는** 응답은?
- A. 503 Service Unavailable
- B. 429 Too Many Requests
- C. 404 Not Found
- D. 응답 없이 접속 시간 초과(`httpx.ConnectTimeout`)

## Q2. HN 작업 간격이 15분인데 이번 실행이 20분 걸렸다. `max_instances=1`, `coalesce=True`일 때 일어나는 일은?
- A. 15분 시점에 두 번째 HN 수집이 함께 시작되어 두 실행이 겹친다
- B. 겹치는 차례는 건너뛰고(경고 로그), 실행이 끝난 뒤 다음 정해진 시각에 다시 돈다. 밀린 차례를 몰아서 여러 번 실행하지도 않는다
- C. 스케줄러가 HN 작업을 삭제한다
- D. 20분짜리 실행이 강제로 중단된다

## Q3. 작업마다 스레드에서 `asyncio.run`으로 자기 이벤트 루프를 만드는 이유로 가장 알맞은 것은?
- A. APScheduler는 async 함수를 등록할 수 없어서
- B. 작업 사이에 httpx 클라이언트를 공유하려고
- C. 저장 함수가 동기(psycopg) 호출이라 한 루프를 나눠 쓰면 HN의 DB 쓰기 동안 RSS의 네트워크 처리가 멈춘다. 따로 돌면 서로 막지 않는다
- D. 스레드를 쓰면 Python이 여러 CPU 코어로 asyncio를 병렬 실행하기 때문에

## Q4. RSS 피드 하나가 3번 연달아 실패한 뒤 4번째에 성공했다. 그 피드의 sources 행은?
- A. `consecutive_failures = 0`, `last_error = NULL`, `last_fetched_at`은 4번째 수집 시각. `last_error_at`은 마지막 실패 시각으로 남는다
- B. `consecutive_failures = 3`이 그대로 남고 `enabled = false`가 된다
- C. `consecutive_failures = 4`, `last_error`는 그대로
- D. 행이 지워지고 다시 만들어진다

## Q5. 종료 신호를 받고 20초 안에 끝나지 않은 수집을 기다리지 않고 프로세스를 끝내도 데이터가 망가지지 않는 이유는?
- A. `os._exit`가 진행 중인 트랜잭션을 자동으로 커밋해 주어서
- B. APScheduler가 작업 상태를 디스크에 저장해 두어서
- C. Docker가 컨테이너를 멈추기 전에 DB를 백업해서
- D. 커밋 전 저장은 PostgreSQL이 롤백하고, 저장은 `url_hash` 기준 upsert라 다음 실행이 같은 글을 다시 넣어도 한 행으로 합쳐지기 때문에
