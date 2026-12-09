"""GitHub Actions에서 PR 퀴즈를 채점하고 커밋 상태(quiz)를 갱신한다.

실행 환경 변수:
  GITHUB_REPOSITORY  owner/repo
  PR_NUMBER          PR 번호
  EVENT_NAME         pull_request | issue_comment
  OWNER              답안을 낼 수 있는 사람 (저장소 소유자)
  QUIZ_KEY           정답 키 복호화 비밀번호 (GitHub Secret)
  GH_TOKEN           gh CLI 토큰

PR 코드(머지 전 브랜치)는 실행하지 않는다. 채점기는 기본 브랜치에서 체크아웃하고,
PR의 퀴즈 파일은 API로 내용만 읽는다.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quizlib  # noqa: E402

STATUS_CONTEXT = "quiz"
MARK_QUESTIONS = "<!-- quiz-bot:questions -->"
MARK_RESULT = "<!-- quiz-bot:result -->"
HOW_TO = (
    "**답안 제출 방법**: 이 PR에 아래처럼 댓글을 다세요. 저장소 소유자의 댓글만 채점합니다.\n\n"
    "```\n/answer 1-B 2-C 3-A 4-D 5-B\n```\n"
    "또는 순서대로 `/answer BCADB`. 다시 내려면 새 댓글을 달거나 기존 답안 댓글을 수정하면 됩니다."
)

REPO = os.environ["GITHUB_REPOSITORY"]
PR = os.environ["PR_NUMBER"]


def gh(*args: str, data: dict | None = None) -> object:
    cmd = ["gh", "api", *args]
    if data is not None:
        cmd += ["--input", "-"]
    out = subprocess.run(
        cmd,
        input=json.dumps(data).encode() if data is not None else None,
        capture_output=True,
        check=True,
    ).stdout
    return json.loads(out) if out.strip() else None


def gh_paginated(path: str) -> list:
    out = subprocess.run(
        ["gh", "api", "--paginate", "--slurp", path], capture_output=True, check=True
    ).stdout
    return [item for page in json.loads(out) for item in page]


def set_status(sha: str, state: str, description: str) -> None:
    gh(f"repos/{REPO}/statuses/{sha}", data={
        "state": state,
        "context": STATUS_CONTEXT,
        "description": description[:140],
    })
    print(f"[status] {state}: {description}")


def read_file(path: str, sha: str) -> str:
    meta = gh(f"repos/{REPO}/contents/{path}?ref={sha}")
    return base64.b64decode(meta["content"]).decode("utf-8")


def upsert_comment(comments: list, marker: str, body: str) -> None:
    body = f"{marker}\n{body}"
    mine = [c for c in comments if c["body"].startswith(marker)]
    if mine:
        if mine[-1]["body"] != body:
            gh(f"repos/{REPO}/issues/comments/{mine[-1]['id']}", "-X", "PATCH", data={"body": body})
    else:
        gh(f"repos/{REPO}/issues/{PR}/comments", data={"body": body})


def post_comment(marker: str, body: str) -> None:
    gh(f"repos/{REPO}/issues/{PR}/comments", data={"body": f"{marker}\n{body}"})


def find_quiz_dir(files: list[str]) -> list[str]:
    dirs = set()
    for f in files:
        parts = f.split("/")
        if len(parts) == 3 and parts[0] == "quizzes" and parts[2] in ("quiz.md", "key.enc"):
            dirs.add(parts[1])
    return sorted(dirs)


def main() -> int:
    event = os.environ["EVENT_NAME"]
    owner = os.environ["OWNER"]
    passphrase = os.environ.get("QUIZ_KEY", "")

    pr = gh(f"repos/{REPO}/pulls/{PR}")
    sha = pr["head"]["sha"]
    files = [f["filename"] for f in gh_paginated(f"repos/{REPO}/pulls/{PR}/files") if f["status"] != "removed"]

    dirs = find_quiz_dir(files)
    if len(dirs) != 1:
        msg = "이 PR에 퀴즈가 없습니다" if not dirs else f"퀴즈가 여러 개입니다: {', '.join(dirs)}"
        set_status(sha, "failure", msg)
        return 0
    quiz_dir = f"quizzes/{dirs[0]}"

    try:
        quiz_md = read_file(f"{quiz_dir}/quiz.md", sha)
        numbers = quizlib.question_numbers(quiz_md)
        key_data = quizlib.decrypt_key(read_file(f"{quiz_dir}/key.enc", sha), passphrase)
        key = quizlib.validate_key(key_data, numbers)
    except Exception as e:  # 퀴즈 파일 자체가 잘못된 경우: 작성자가 고쳐야 함
        set_status(sha, "error", f"퀴즈 파일 오류: {e}")
        raise

    comments = gh_paginated(f"repos/{REPO}/issues/{PR}/comments")
    upsert_comment(comments, MARK_QUESTIONS, f"{quiz_md.strip()}\n\n---\n{HOW_TO}")

    answer_comments = [
        c for c in comments
        if c["user"]["login"] == owner and c["body"].lstrip().startswith("/answer")
    ]
    if not answer_comments:
        set_status(sha, "pending", f"답안 대기 중 ({len(numbers)}문항): /answer 1-A 2-B ... 로 댓글")
        return 0

    latest = max(answer_comments, key=lambda c: c["updated_at"])
    answers = quizlib.parse_answers(latest["body"])
    announce = event == "issue_comment"

    if answers is None:
        set_status(sha, "failure", "답안 형식을 읽을 수 없습니다")
        if announce:
            post_comment(MARK_RESULT, "답안 형식을 읽을 수 없습니다.\n\n" + HOW_TO)
        return 0

    wrong = quizlib.grade(answers, key)
    total = len(key)
    if wrong:
        wrong_txt = ", ".join(map(str, wrong))
        set_status(sha, "failure", f"{total - len(wrong)}/{total} 정답 · 틀린 문항: {wrong_txt}")
        if announce:
            post_comment(MARK_RESULT, (
                f"### ❌ {total - len(wrong)}/{total} 정답\n\n"
                f"틀린 문항: **{wrong_txt}**\n\n"
                "변경된 코드를 다시 읽고 새 답안을 제출하세요."
            ))
        return 0

    set_status(sha, "success", f"{total}/{total} 정답")
    if announce:
        lines = [f"### ✅ {total}/{total} 정답 — 머지할 수 있습니다\n", "#### 해설\n"]
        for n in sorted(key):
            lines.append(f"**Q{n}. 정답 {key[n]}**  \n{key_data['explanations'][str(n)]}\n")
        post_comment(MARK_RESULT, "\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
