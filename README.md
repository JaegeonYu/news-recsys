# news-recsys

기술 뉴스(Hacker News + 기술 블로그 RSS)를 수집해서, 사용자 행동에 따라 개인화된 피드를 제공하는 추천 시스템입니다.
**수집 → 가공 → 피드 서빙 → 이벤트 수집 → 추천 반영**까지 한 바퀴가 도는 구조를 직접 만드는 것이 목표입니다.

## 구성

| 컴포넌트 | 언어 | 역할 |
|---|---|---|
| API Server | Java / Spring Boot | 피드 조회, 이벤트 수신, 대체 피드 |
| Rec Service | Python / FastAPI | 후보 생성 → 랭킹 → 재정렬 |
| Collector | Python | Hacker News API, RSS 수집 |
| Embedding Worker | Python | 글 벡터 생성 |
| Event Consumer | Python | 이벤트 스트림 → 프로필 갱신, 이벤트 적재 |
| Offline Batch | Python | 인기글 집계, 모델 학습, 오프라인 평가 |
| 저장소 | - | PostgreSQL + pgvector, Redis |

자세한 내용:
- [설계](docs/설계.md)
- [로드맵 (PR 단위 계획)](docs/로드맵.md)
- [PR 퀴즈 운영 방식](docs/퀴즈.md)

## 진행 방식

기능 하나당 PR 하나를 만들고, PR마다 바뀐 내용에 대한 퀴즈(객관식 5문항)가 붙습니다.
퀴즈를 모두 맞혀야 `quiz` 체크가 통과되고 main에 머지할 수 있습니다.
