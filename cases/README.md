# 회귀 테스트용 표본

`tests/check_prompt.py` 의 판별력을 확인하고, 규칙을 바꿨을 때 무엇이 깨지는지 보기 위한 표본.

## 현재 표본

| 파일 | 성격 | 기대 |
|---|---|---|
| `examples/prompts/baseline-calendar.md` | 스킬 없이 쓴 평범한 프롬프트 | 12항목 중 10개 실패 |
| `examples/prompts/skill-calendar.md` | v0 스킬 산출물 (사료) | 2개 실패 — 이후 추가된 두 규칙 |

```bash
python3 tests/check_prompt.py examples/prompts/baseline-calendar.md
python3 tests/check_prompt.py examples/prompts/skill-calendar.md
```

**두 표본이 모두 통과하면 검사기가 느슨해진 것이다.** 판별력이 없는 검사기는 없느니만 못하다.

## 표본을 추가할 때

도메인별로 하나씩 있으면 좋다. 새로 만든 프롬프트를 넣을 때는 기대 결과(몇 개 통과/실패)를
위 표에 같이 적는다. 기대값이 없으면 회귀를 감지할 수 없다.

- `product` — 화면이 있는 산출물
- `research` — 개선폭 입증. **기각 종료 경로**가 들어갔는지가 관전 포인트
- `system` — 성능·인프라. 등가성 확인이 들어갔는지
