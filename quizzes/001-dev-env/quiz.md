# 퀴즈: PR 01 개발 환경 (PostgreSQL + pgvector, Redis, Flyway)

읽을 파일: `docker-compose.yml`, `db/migration/V1__create_sources_and_articles.sql`, `.github/workflows/ci.yml`

## Q1. `articles` 테이블에서 중복 글을 막는 UNIQUE 제약을 `url`이 아니라 `url_hash`(정규화한 URL의 SHA-256)에 건 이유로 가장 알맞은 것은?
- A. PostgreSQL은 TEXT 컬럼에 UNIQUE 제약을 걸 수 없어서
- B. 길이가 제각각인 URL 대신 고정 길이(64자) 키로 중복을 판정하려고. 아주 긴 URL은 B-tree 인덱스 항목 크기 한도를 넘을 수 있다
- C. URL을 해시로 감춰서 외부에 노출되지 않게 하려고
- D. 해시 인덱스가 B-tree보다 항상 빠르기 때문에

## Q2. `migrate`(Flyway) 컨테이너가 PostgreSQL이 접속을 받을 준비가 되기 전에 실행되지 않도록 보장하는 설정은?
- A. `migrate`의 `restart: "no"`
- B. `depends_on`에 `db`를 적은 것만으로 충분하다 (컨테이너 시작 순서 보장)
- C. `db`의 `healthcheck`(pg_isready)와 `migrate`의 `depends_on.db.condition: service_healthy`
- D. Flyway가 `V1__`처럼 버전 순서대로 SQL을 실행하는 규칙

## Q3. `ports`를 `"127.0.0.1:5432:5432"`처럼 127.0.0.1에만 연 이유는?
- A. 같은 PC에서만 접속할 수 있게 해서, 외부 네트워크에서 DB와 Redis(기본 설정은 비밀번호 없음)에 직접 접근하지 못하게 하려고
- B. 컨테이너끼리(`migrate` → `db`) 통신하려면 127.0.0.1 바인딩이 필요해서
- C. Docker는 127.0.0.1을 지정해야 포트 충돌을 자동으로 피해서
- D. Flyway가 localhost 주소로만 접속할 수 있어서

## Q4. 이미 main에 머지되어 적용된 `V1__create_sources_and_articles.sql`에 컬럼을 하나 추가하고 싶다. 이 프로젝트의 방식으로 올바른 것은?
- A. V1 파일에 컬럼을 추가하면 Flyway가 바뀐 부분만 자동으로 적용한다
- B. V1 파일을 고치고 DB 볼륨을 지워서 처음부터 다시 만든다. 운영에서도 같은 방법을 쓴다
- C. 애플리케이션 코드에서 시작할 때 `ALTER TABLE`을 실행한다
- D. V1은 그대로 두고 `V2__...sql`에 `ALTER TABLE`을 새로 작성한다. 적용된 파일을 고치면 체크섬이 달라져 Flyway 검증이 실패한다

## Q5. CI에서 `docker compose run --rm migrate`를 두 번 실행하고, 두 번째 출력에 "up to date"가 있는지 확인하는 이유는?
- A. 첫 번째 실행이 가끔 실패하기 때문에 재시도하는 것이다
- B. 이미 적용된 버전은 다시 실행하지 않는지(멱등), 즉 배포할 때마다 마이그레이션을 실행해도 안전한지 확인하려고
- C. 마이그레이션 속도를 두 번 측정해 평균을 내려고
- D. 두 번째 실행은 Redis에 스키마를 적용하기 위해서다
