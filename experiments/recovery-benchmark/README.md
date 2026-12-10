# Pod 삭제 복구 판정 실험

QuickByte(Java/Spring Boot), FastAPI(Python), Express(Node.js)를 각각 고정 커밋에서 실행한다. 시작 지연 0초와 65초에서 각각 세 번, 총 18번 Litmus Pod 삭제를 수행한다. 지연은 임시 checkout의 컨테이너 진입점에만 추가한다. 각 조건은 별도 GitHub-hosted runner의 kind 샌드박스를 사용하고, 각 반복은 독립 요청과 namespace를 사용한다.

성공한 관측에서 현행 형식과 기존 호환 형식을 대상으로 동일한 복구 관측값을 두 Judge에 입력한다. 상한을 초과한 유효 관측을 오통과율의 분모로 삼는다. 실행 불가와 관측 누락은 별도로 센다. 조건명인 정상·지연은 의도한 시작 지연을 가리키며, 상한 초과 여부는 실측으로만 정한다.

Actions artifact에는 Sandbox에서 나온 판정 입력과 원본 응답 해시를 보존한다. 공개 artifact에는 실행 환경의 전체 로그나 환경변수를 포함하지 않는다.

## 비교 재현

AI Core 기준은 `6acc098f485c948b6badad18c75229cc9ff8e9d6`이다. 이 커밋을 포함하는 AI 저장소의 별도 checkout에서 `judge-recovery-bound.patch`를 적용하고, `ai-core` 디렉터리에서 AI 가상 환경의 Python으로 실행한다. 실험은 기본 기동 여유 시간 10초를 사용했다.

```bash
PYTHONPATH="$PWD" python /path/to/compare.py /path/to/observations /path/to/comparison.json
```

`observations` 아래에 `recovery-<stack>-<delay>/run-<repeat>.json`을 둔다. 비교 스크립트는 기준 커밋에서 수정 전 함수를 추출하고 복구 상한 함수 외의 Judge 코드가 같은지 확인한다. 각 Sandbox 관측값을 현행 그대로 판정한 뒤, `target_configuration` 키만 `workload`로 바꾸어 같은 값으로 호환 형식을 재생한다. 두 경우 모두 동일한 규칙 기반 Judge를 사용하며 LLM 호출은 포함하지 않는다.
