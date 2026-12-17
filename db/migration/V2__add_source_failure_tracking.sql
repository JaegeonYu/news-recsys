-- 출처별 수집 실패 기록. 성공하면 consecutive_failures를 0으로, last_error를 NULL로 되돌린다.
-- 계속 실패하는 피드를 찾아 sources.enabled로 끌 수 있게 한다 (자동으로 끄지는 않는다).
ALTER TABLE sources
    ADD COLUMN consecutive_failures INTEGER     NOT NULL DEFAULT 0,
    ADD COLUMN last_error           TEXT,
    ADD COLUMN last_error_at        TIMESTAMPTZ;
