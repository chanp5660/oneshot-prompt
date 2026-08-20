#!/usr/bin/env python3
"""생성된 원샷 프롬프트가 core.md 자가점검 항목을 만족하는지 기계적으로 검사한다.

사용법:
    python3 tests/check_prompt.py <프롬프트.md> [...]
    python3 tests/check_prompt.py --self-test     저장소 구조 자체를 검사

프롬프트 생성 스킬은 수정해도 깨졌는지 알기 어렵다. 이 스크립트가 회귀 테스트 역할을 한다.
"""
import io
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _has(s, *pats):
    return any(re.search(p, s, re.M | re.S) for p in pats)


# (이름, 판정 함수, 실패 시 안내)
PROMPT_CHECKS = [
    ("기준점이 구체적", lambda s: _has(s, r"기준점 상세") and
        (re.search(r"\d", s.split("기준점 상세", 1)[1][:2000]) is not None),
     "기준점 상세에 수치나 고유명사가 없다. '업계 최고' 같은 표현은 기준점이 아니다."),
    ("리서치 사실 3개 이상", lambda s: len(re.findall(r"^\s*[-*]\s+\S",
        s.split("기준점 상세", 1)[1].split("##", 1)[0], re.M)) >= 3
        if "기준점 상세" in s else False,
     "기준점 상세의 불릿이 3개 미만이다."),
    ("팬아웃/순차 분리", lambda s: _has(s, r"병렬로 진행할 것") and _has(s, r"순차로 진행할 것"),
     "팬아웃 통과 순차 통이 나뉘어 있지 않다."),
    ("순차 이유 명시", lambda s: _has(s, r"순차로 진행할 것[\s\S]{0,1500}?이유"),
     "순차 항목에 이유가 없다. 이유가 없으면 받는 모델이 효율을 이유로 쪼갠다."),
    ("검증자 분리", lambda s: _has(s, r"별개의?\s*검증", r"자기가 만든 걸 자기가 채점"),
     "생성자와 검증자를 분리하는 문장이 없다."),
    ("검증 증거 획득 방법", lambda s: _has(s, r"```[\s\S]{0,4000}?(google-chrome|python|node|curl|"
        r"pytest|bash|재현|계측|측정)[\s\S]{0,4000}?```"),
     "검증자가 증거를 어떻게 얻는지 실행 가능한 방법이 없다. 비우면 검증자가 상상으로 채점한다."),
    ("체크리스트 존재", lambda s: len(re.findall(r"^\s*-\s*\[\s*\]", s, re.M)) >= 5,
     "체크리스트 항목이 5개 미만이다."),
    ("체크리스트가 Yes/No", lambda s: not _has(s,
        r"^\s*-\s*\[\s*\].*(좋은가|예쁜가|자연스러운가|잘 동작하는가|보기 좋은가)\s*$"),
     "'좋은가'로 끝나는 항목이 있다. 측정 가능한 문장으로 다시 써라."),
    ("종료 조건에 숫자", lambda s: _has(s, r"종료 조건[\s\S]{0,800}?\d"),
     "종료 조건에 숫자(지표·라운드 상한)가 없다."),
    ("라운드 상한", lambda s: _has(s, r"최대\s*\d+\s*라운드"),
     "라운드 상한이 없다. 무한 루프로 비용이 샌다."),
    ("정체 감지", lambda s: _has(s, r"3라운드\s*연속"),
     "정체 감지 문단이 없다. 같은 자리를 맴돌며 토큰만 태우는 경우가 실패보다 훨씬 비싸다."),
    ("수용된 제약 규약", lambda s: _has(s, r"수용된 제약"),
     "수용된 제약 규약이 없다. 해결 불가능한 지적이 정체 감지를 잘못 발동시킨다."),
]


def check_prompt(path):
    s = io.open(path, encoding="utf-8").read()
    fails = []
    for name, fn, hint in PROMPT_CHECKS:
        try:
            ok = bool(fn(s))
        except Exception:
            ok = False
        print("  %s %s" % ("PASS" if ok else "FAIL", name))
        if not ok:
            fails.append((name, hint))
    for name, hint in fails:
        print("    → %s: %s" % (name, hint))
    return not fails


REQUIRED_PATHS = [
    ".claude-plugin/plugin.json",
    ".claude-plugin/marketplace.json",
    "shared/core.md",
    "skills/prompt/SKILL.md",
    "skills/prompt-product/SKILL.md",
    "skills/prompt-research/SKILL.md",
    "skills/prompt-system/SKILL.md",
]

# 뼈대에만 있어야 하는 섹션 — 변형에 복사되면 실패.
# 단순 언급("절대 규칙은 core.md 에 있다")은 참조이므로 허용하고,
# 제목으로 등장하면 내용을 복사한 것으로 본다.
CORE_ONLY_HEADINGS = [
    r"^#{1,4}\s*절대 규칙",
    r"^#{1,4}\s*품질 자가점검",
    r"^#{1,4}\s*하지 말 것",
    r"^#{1,4}\s*비용 감각",
    r"^#{1,4}\s*\d단계",
    r"팬아웃 \(병렬 서브에이전트\)",
]


def self_test():
    ok = True
    for p in REQUIRED_PATHS:
        e = os.path.exists(os.path.join(REPO, p))
        print("  %s %s" % ("PASS" if e else "FAIL", p))
        ok &= e

    import json
    for p in [".claude-plugin/plugin.json", ".claude-plugin/marketplace.json"]:
        try:
            json.load(io.open(os.path.join(REPO, p), encoding="utf-8"))
            print("  PASS %s JSON 유효" % p)
        except Exception as e:
            print("  FAIL %s %s" % (p, e))
            ok = False

    for d in sorted(os.listdir(os.path.join(REPO, "skills"))):
        p = os.path.join(REPO, "skills", d, "SKILL.md")
        if not os.path.exists(p):
            continue
        s = io.open(p, encoding="utf-8").read()
        m = re.match(r"^---\n(.*?)\n---\n", s, re.S)
        if not m:
            print("  FAIL %s 프론트매터 없음" % d)
            ok = False
            continue
        fm = m.group(1)
        name = re.search(r"^name:\s*(\S+)", fm, re.M)
        if not name or name.group(1) != d:
            print("  FAIL %s name 이 디렉터리명과 불일치" % d)
            ok = False
        else:
            print("  PASS %s name 일치" % d)
        if "사용 금지" not in fm:
            print("  FAIL %s description 에 사용 금지 조건 없음" % d)
            ok = False
        # 하드코딩 경로 금지
        if re.search(r"~/\.claude/skills/\S*core\.md", s):
            print("  FAIL %s core.md 경로가 하드코딩됨" % d)
            ok = False
        # 뼈대 복사 금지 (라우터 제외)
        if d != "prompt":
            dup = [h for h in CORE_ONLY_HEADINGS if re.search(h, s, re.M)]
            if dup:
                print("  FAIL %s 뼈대 섹션이 복사됨: %s" % (d, dup))
                ok = False
            else:
                print("  PASS %s 뼈대 복사 없음" % d)
    return ok


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    if args[0] == "--self-test":
        print("저장소 구조 검사")
        return 0 if self_test() else 1
    allok = True
    for p in args:
        print("검사: %s" % p)
        allok &= check_prompt(p)
    return 0 if allok else 1


if __name__ == "__main__":
    sys.exit(main())
