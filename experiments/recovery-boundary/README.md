# Pod 삭제 복구 상한 경계 실험

기존 Java·Python·Node.js 18회와 별개로 Go net/http와 Ruby/Sinatra 레포를 추가한다. 레포별로 동일 커밋의 컨테이너 시작 지연을 18초와 24초로 설정하고 조건당 3회 반복한다. 별도 kind 클러스터에서 CodeReferee Sandbox API로 Litmus Pod 삭제를 실행한다. 상한은 일반 단일 서비스 manifest의 종료 유예 10초, readiness 주기 2초, 기동 여유 10초를 합한 22초로 예상한다. 판정에 쓰는 시간은 Sandbox가 관측한 HTTP 복구 시간이다.

실측 상한 차이가 5초 이내인 관측을 경계 표본으로 정의한다. 상한 이하가 통과 기대, 상한 초과가 실패 기대다. 동일 관측을 원본 형식과 기존 형식으로 각각 수정 전후 Judge에 입력한다. 기존 형식은 복구 설정 키만 `target_configuration`에서 `workload`로 바꾼다. 오통과는 상한 초과 중 Pass, 오실패는 상한 이하 중 Fail이다. Error와 미관측, 경계 범위 밖 표본은 각각 기록한다. 실제 시간이 의도한 조건의 반대쪽이면 그대로 기록하고 실측 기준으로 분류한다.

## 재현

[기존 실험의 AI Core checkout 준비 절차](../recovery-benchmark/README.md#비교-재현)를 따른다. 기준 Judge는 같은 기준 커밋의 코드를 사용하며, 개선 Judge에는 동일 복구 상한 패치만 적용한다. 초기화한 AI Core 가상 환경에서 `ai-core` 디렉터리로 이동한 뒤 실행한다.

```bash
BENCH=/path/to/codereferee-sandbox/experiments
PYTHONPATH="$PWD:$BENCH/recovery-benchmark:$BENCH/recovery-boundary" python \
  "$BENCH/recovery-boundary/compare_boundary.py" /path/to/observations /path/to/comparison.json
```

GitHub Actions artifact의 구조화 관측은 실행별 요청, 원본 응답값에서 추출한 판정 입력, 전체 HTTP 응답의 SHA-256을 보존한다. 이 비교는 두 규칙 기반 Judge를 실행하며 별도 LLM 호출을 하지 않는다.
