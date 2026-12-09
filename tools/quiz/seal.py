"""퀴즈 작성자(로컬)용: 평문 정답 키를 암호화해 key.enc로 만든다.

사용법:
  python tools/quiz/seal.py quizzes/001-dev-env          # key.json → key.enc, key.json 삭제
  python tools/quiz/seal.py quizzes/001-dev-env --open   # key.enc → key.json (수정용)

key.json 형식:
  {"answers": {"1": "B", ...}, "explanations": {"1": "해설", ...}}

비밀번호는 환경 변수 QUIZ_KEY, 없으면 ~/.config/news-recsys/quiz-key 파일에서 읽는다.
GitHub Secret QUIZ_KEY와 같은 값이어야 한다.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quizlib  # noqa: E402

KEY_FILE = pathlib.Path.home() / ".config" / "news-recsys" / "quiz-key"


def passphrase() -> str:
    if os.environ.get("QUIZ_KEY"):
        return os.environ["QUIZ_KEY"]
    if KEY_FILE.exists():
        return KEY_FILE.read_text(encoding="utf-8").strip()
    sys.exit(f"QUIZ_KEY 환경 변수나 {KEY_FILE} 이 필요합니다")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("quiz_dir", type=pathlib.Path)
    parser.add_argument("--open", action="store_true", help="key.enc를 key.json으로 복호화")
    args = parser.parse_args()

    quiz_md = (args.quiz_dir / "quiz.md").read_text(encoding="utf-8")
    numbers = quizlib.question_numbers(quiz_md)
    plain = args.quiz_dir / "key.json"
    enc = args.quiz_dir / "key.enc"
    pw = passphrase()

    if args.open:
        data = quizlib.decrypt_key(enc.read_text(encoding="utf-8"), pw)
        plain.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"복호화: {plain} (커밋 금지, 수정 후 다시 seal)")
        return

    data = json.loads(plain.read_text(encoding="utf-8"))
    quizlib.validate_key(data, numbers)
    sealed = quizlib.encrypt_key(data, pw)
    if quizlib.decrypt_key(sealed, pw) != data:
        sys.exit("암호화 왕복 검증 실패")
    enc.write_text(sealed, encoding="utf-8", newline="\n")
    plain.unlink()
    print(f"암호화: {enc} ({len(numbers)}문항), {plain.name} 삭제")


if __name__ == "__main__":
    main()
