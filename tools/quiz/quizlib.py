"""PR 퀴즈의 공통 로직: 문항 파싱, 답안 파싱, 채점, 정답 키 암호화.

정답 키(key.json)는 평문으로 저장소에 올리지 않는다. openssl로 암호화한
key.enc만 커밋하고, 복호화 비밀번호는 GitHub Secret(QUIZ_KEY)에만 둔다.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess

CHOICES = "ABCD"
QUESTION_RE = re.compile(r"^## Q(\d+)\.", re.MULTILINE)
OPENSSL_ARGS = ["enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-a", "-A", "-pass", "env:QUIZ_KEY"]


def question_numbers(quiz_md: str) -> list[int]:
    """quiz.md에서 '## Q1.' 형식의 문항 번호를 순서대로 뽑는다."""
    return [int(n) for n in QUESTION_RE.findall(quiz_md)]


def parse_answers(body: str) -> dict[int, str] | None:
    """댓글 본문에서 답안을 읽는다.

    지원 형식:
      /answer 1-B 2-C 3-A 4-D 5-B   (번호-보기, 구분자는 - : = . ) 또는 공백)
      /answer BCADB                 (1번부터 순서대로)
    형식을 알아볼 수 없으면 None.
    """
    m = re.search(r"/answer\b(.*)", body, re.DOTALL)
    if not m:
        return None
    rest = m.group(1).strip()
    if not rest:
        return None
    if re.fullmatch(r"[A-Da-d][A-Da-d\s,]*", rest):
        letters = [c.upper() for c in rest if c.upper() in CHOICES]
        return {i + 1: c for i, c in enumerate(letters)}
    pairs = re.findall(r"(\d+)\s*[-:=.)]?\s*([A-Da-d])(?![A-Za-z])", rest)
    if not pairs:
        return None
    return {int(n): c.upper() for n, c in pairs}


def grade(answers: dict[int, str], key: dict[int, str]) -> list[int]:
    """틀린(또는 빠진) 문항 번호를 오름차순으로 돌려준다. 빈 리스트면 전부 정답."""
    return sorted(n for n, correct in key.items() if answers.get(n) != correct)


def validate_key(key_data: dict, numbers: list[int]) -> dict[int, str]:
    """복호화한 키가 quiz.md 문항과 맞는지 확인하고 {번호: 정답}을 돌려준다."""
    answers = {int(k): str(v).upper() for k, v in key_data["answers"].items()}
    if sorted(answers) != sorted(numbers):
        raise ValueError(f"정답 키 문항 {sorted(answers)} 와 quiz.md 문항 {numbers} 이 다릅니다")
    bad = [n for n, v in answers.items() if v not in CHOICES]
    if bad:
        raise ValueError(f"정답이 A~D가 아닌 문항: {bad}")
    explanations = key_data.get("explanations", {})
    missing = [n for n in numbers if str(n) not in explanations]
    if missing:
        raise ValueError(f"해설이 없는 문항: {missing}")
    return answers


def _openssl() -> str:
    path = shutil.which("openssl")
    if not path:
        raise RuntimeError("openssl을 찾을 수 없습니다")
    return path


def _run_openssl(extra: list[str], data: str, passphrase: str) -> str:
    env = dict(os.environ, QUIZ_KEY=passphrase)
    result = subprocess.run(
        [_openssl(), *OPENSSL_ARGS, *extra],
        input=data.encode("utf-8"),
        capture_output=True,
        env=env,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError("openssl 실패: " + result.stderr.decode("utf-8", "replace").strip())
    return result.stdout.decode("utf-8")


def encrypt_key(key_data: dict, passphrase: str) -> str:
    return _run_openssl([], json.dumps(key_data, ensure_ascii=False), passphrase).strip() + "\n"


def decrypt_key(enc_text: str, passphrase: str) -> dict:
    return json.loads(_run_openssl(["-d"], enc_text.strip() + "\n", passphrase))
