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
    ("자리표시자 잔존 없음", lambda s: "{{" not in s,
     "템플릿 자리표시자 {{...}} 가 채워지지 않은 채 남아 있다."),
]

# worktree 모드에서만 적용되는 검사.
WORKTREE_CHECKS = [
    ("작업 격리 섹션", lambda s: _has(s, r"^#{1,3}\s*작업 격리"),
     "작업 격리 섹션이 없다. worktree 경로·브랜치·base commit 이 프롬프트에 없으면 격리가 말뿐이다."),
    ("base commit SHA", lambda s: re.search(r"\b[0-9a-f]{7,40}\b", s) is not None,
     "base commit SHA 가 없다. 회귀를 판정할 기준이 사라진다."),
    ("회귀 통 분리", lambda s: _has(s, r"회귀 통"),
     "회귀 통이 없다. 기존 저장소에서는 깨뜨릴 것이 있고, 도메인 통과 따로 세야 한다."),
    ("공유 상태 금지 목록", lambda s: _has(s, r"건드리지 마라") and _has(s, r"git push"),
     "worktree 밖 공유 상태에 대한 금지 목록이 없다. worktree 는 파일만 격리한다."),
    ("검증자 diff 근거", lambda s: _has(s, r"git diff\s+\S*\.\.\.|git diff\s+[0-9a-f]{7,}"),
     "검증자가 base commit 대비 diff 를 보도록 지정돼 있지 않다."),
    ("병합은 사람이", lambda s: _has(s, r"병합하지 마", r"병합 여부는 사람"),
     "프롬프트가 스스로 병합하지 않도록 막는 문장이 없다."),
    ("완료 후 절차", lambda s: _has(s, r"^#{1,3}\s*완료 후"),
     "완료 후 무엇을 남기고 멈출지가 없다. 판정문 없이 끝나면 사람이 병합을 결정할 수 없다."),
]


def _is_worktree(s):
    """프롬프트가 worktree 모드로 쓰였는지 판정한다."""
    return _has(s, r"^#{1,3}\s*작업 격리", r"base commit", r"git worktree")


def check_prompt(path):
    s = io.open(path, encoding="utf-8").read()
    fails = []
    checks = list(PROMPT_CHECKS)
    if _is_worktree(s):
        print("  (worktree 모드로 판정 — 회귀 검사 포함)")
        checks += WORKTREE_CHECKS
    for name, fn, hint in checks:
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
    r"^#{1,4}\s*실행 모드\s*$",
    r"^#{1,4}\s*품질 자가점검",
    r"^#{1,4}\s*하지 말 것",
    r"^#{1,4}\s*비용 감각",
    r"^#{1,4}\s*\d단계",
    r"팬아웃 \(병렬 서브에이전트\)",
]


# 실행 모드 축이 살아 있는지 — 도메인 축과 직교하는 두 번째 축이므로 회귀하기 쉽다.
CORE_MODE_MARKERS = [
    (r"^##\s*실행 모드", "core.md 에 실행 모드 절이 없다"),
    (r"`greenfield`", "greenfield 모드 이름이 없다"),
    (r"`worktree`", "worktree 모드 이름이 없다"),
    (r"회귀 통", "회귀 통 규약이 없다"),
    (r"git worktree add", "worktree 생성 커맨드 안내가 없다"),
    (r"^##\s*완료 후", "완료 후 블록(병합 게이트)이 템플릿에 없다"),
    (r"병합 여부는 사람이", "병합을 사람에게 넘기는 규약이 없다"),
    (r"--mode greenfield\|worktree", "모드 덮어쓰기 플래그 안내가 없다"),
]


def self_test():
    ok = True
    for p in REQUIRED_PATHS:
        e = os.path.exists(os.path.join(REPO, p))
        print("  %s %s" % ("PASS" if e else "FAIL", p))
        ok &= e

    core = io.open(os.path.join(REPO, "shared/core.md"), encoding="utf-8").read()
    for pat, hint in CORE_MODE_MARKERS:
        hit = re.search(pat, core, re.M) is not None
        print("  %s core.md: %s" % ("PASS" if hit else "FAIL", hint if not hit else pat))
        ok &= hit

    import json
    for p in [".claude-plugin/plugin.json", ".claude-plugin/marketplace.json"]:
        try:
            json.load(io.open(os.path.join(REPO, p), encoding="utf-8"))
            print("  PASS %s JSON 유효" % p)
        except Exception as e:
            print("  FAIL %s %s" % (p, e))
            ok = False

    # 픽스처: core.md 의 지시대로 조립한 프롬프트가 실제로 전 항목을 통과하는지.
    # 규칙과 검사가 어긋나면 여기서 먼저 깨진다.
    fx = os.path.join(REPO, "tests/fixtures/worktree-mode.md")
    if os.path.exists(fx):
        print("  -- 픽스처 검사: tests/fixtures/worktree-mode.md")
        fok = check_prompt(fx)
        print("  %s 픽스처 전 항목 통과" % ("PASS" if fok else "FAIL"))
        ok &= fok
    else:
        print("  FAIL tests/fixtures/worktree-mode.md 없음")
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
        # 모드 축 반영 여부
        if "--mode greenfield|worktree" not in s:
            print("  FAIL %s argument-hint 에 --mode 가 없음" % d)
            ok = False
        if d != "prompt" and "worktree 모드에서 달라지는 것" not in s:
            print("  FAIL %s worktree 모드 절이 없음" % d)
            ok = False
        elif d != "prompt":
            print("  PASS %s worktree 모드 절 있음" % d)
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
