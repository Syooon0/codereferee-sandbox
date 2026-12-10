# 복구 상한 경계 검증 · 2026-12-11

Go와 Ruby 서비스에서 Litmus Pod 삭제를 총 12회 실행했다. 12회 모두 교체 Pod UID와 HTTP 복구가 확인됐고 복구 상한 22초에서 5초 이내에 들어왔다. 상한 이하 6건, 상한 초과 6건을 수정 전후 Judge로 재생했다.

| 재생 입력 | 오통과 (상한 초과 6건) | 오실패 (상한 이하 6건) |
| --- | ---: | ---: |
| 기존 형식 `workload` | **6/6 → 0/6** | **0/6 → 0/6** |
| 원본 형식 `target_configuration` | **0/6 → 0/6** | **0/6 → 0/6** |

기존 형식에서 수정 전 Judge는 `workload`에 기록된 프로브 설정을 읽지 않아 상한 검사를 건너뛰었다. 수정 후 상한 초과 6건은 모두 `chaos_recovery_exceeds_expected_bound`로 판정됐고 상한 이하 6건은 Pass를 유지했다. 판정 불가, 관측 누락, 경계 범위 밖 실행은 0건이었다.

| 레포와 고정 커밋 | 시작 지연 18초 · 실측 3회 | 시작 지연 24초 · 실측 3회 |
| --- | --- | --- |
| [Go net/http](https://github.com/render-examples/go-web-server/tree/589deed45c95725fbaabcf7011ee361d78702c8d) | 20.48, 18.41, 18.40초 | 26.60, 24.51, 24.51초 |
| [Ruby/Sinatra](https://github.com/crguezl/sinatra-simple/tree/62c1dc1f88efe83303ab7a785f195776704071e1) | 20.78, 18.51, 18.62초 | 26.59, 24.54, 24.55초 |

## 판정 기준과 증거

- 레포·지연 조합마다 GitHub-hosted runner의 별도 kind 클러스터를 사용했다. 상한은 종료 유예 10초, readiness probe 주기 2초, 판정의 기동 여유 10초의 합이다. 실측 복구 시간에는 최초 기동 대기가 포함되지 않는다.
- 같은 실측값과 프로브 설정을 수정 전후에 입력했다. 기존 형식에는 복구 설정의 키 이름만 바꿔 입력했다. 오통과는 상한 초과에서 Pass, 오실패는 상한 이하에서 Fail을 뜻한다. 두 예제의 단일 replica 구성과 고정한 프로브 설정을 반복한 결과다.
- [판정 비교 JSON](comparison.json)에는 각 실행의 두 형식별 판정과 상한까지의 차이가 있다. [실행별 관측값](observations/)에는 실제 요청, 원본 응답에서 추출한 관측값과 전체 응답의 SHA-256, 실행에 사용한 Dockerfile 패치가 있다.
- [GitHub Actions 실행 로그](https://github.com/Syooon0/codereferee-sandbox/actions/runs/48584188555) · [비교 재현 절차](../README.md) · [이전 3개 스택 실험](../../recovery-benchmark/results/README.md)
