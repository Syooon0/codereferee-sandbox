# Pod 삭제 복구 판정 비교 · 2026-12-11

18회 모두 교체 Pod UID와 HTTP 복구가 관측됐다. 정상 조건 9회는 복구 상한 이내, 지연 조건 9회는 상한 초과였다.

| 재생 입력 | 수정 전 오통과 | 수정 후 오통과 | 상한 초과 판정 |
| --- | ---: | ---: | --- |
| 기존 형식 `workload` | 9/9 (100%) | 0/9 (0%) | Pass → Fail 9건 |
| 원본 형식 `target_configuration` | 0/9 (0%) | 0/9 (0%) | Fail → Fail 9건 |

두 형식 모두 상한 이내 9건은 Pass → Pass였다. 기존 형식에서 수정 전 Judge는 복구 설정을 읽지 못해 상한 검사를 건너뛰었다. 수정 후에는 `workload`에서도 설정을 읽어 상한 초과를 `chaos_recovery_exceeds_expected_bound`로 판정했다.

| 레포 | 복구 상한 | 정상 복구 3회 | 지연 복구 3회 |
| --- | ---: | --- | --- |
| QuickByte | 45초 | 26.90, 24.93, 24.92초 | 95.52, 95.20, 89.01초 |
| FastAPI | 22초 | 4.55, 2.05, 2.05초 | 65.40, 65.39, 65.40초 |
| Express | 22초 | 2.07, 0.00, 0.00초 | 66.13, 66.12, 64.12초 |

## 실험 조건

각 레포에서 고정 커밋의 컨테이너 시작 지연을 0초와 65초로 설정해 조건당 3회씩 실행했다. 지연은 최초 배포와 교체 Pod가 시작할 때 적용되며 초기 배포 대기는 복구 시간에서 제외했다. 각 조건은 GitHub-hosted runner의 별도 kind 클러스터에서 실행했고, 각 반복은 별도 네임스페이스에서 Litmus로 대상 Pod를 삭제했다.

- [QuickByte · Java/Spring Boot](https://github.com/phdcoco/QuickByte_Demo/tree/d1c5c5edd86791bcec3ccbf93abde42d6778c3c3)
- [Chaos Demo · Python/FastAPI](https://github.com/CodeReferee-Team/codereferee-chaos-demo/tree/0cff43ba266821400a2b55f46e8857db768acc02)
- [Hello World · Node.js/Express](https://github.com/render-examples/express-hello-world/tree/039c34770852fb07cef7f9f0f8534c5de408b207)

Sandbox가 측정한 복구 시간은 처음 실패한 HTTP 요청부터 마지막 실패 후 처음 성공한 HTTP 요청까지다. HTTP 실패가 샘플링되지 않은 경우 0초로 기록된다. 모든 비교에서 측정 시간, Pod UID, 프로브 설정을 유지했다. 기존 형식 재생에는 복구 설정을 담는 키 `target_configuration`을 `workload`로 바꾸는 변환만 적용했다.

오통과율의 분모는 Pod가 교체되고 HTTP 복구가 관측된 실행 가운데 측정값이 설정상 복구 상한을 초과한 실행 수다. 상한 계산에는 종료 유예, readiness probe 설정, 기동 여유 10초를 사용했다. 이 평가는 고정 커밋 3개의 반복 실험으로, 적용 범위는 각 설정과 두 응답 형식이다.

## 증거와 재현

- [정식 비교 입력](observations/)에 실행별 요청, Sandbox 원본 응답에서 추출한 관측값, 전체 HTTP 응답의 SHA-256, 조건별 컨테이너 변경 사항을 보관했다. 실행별 판정과 기준 코드는 [비교 JSON](comparison.json)과 [재현 절차](../README.md)에서 확인할 수 있다. 공개본에는 전체 HTTP 응답 본문과 runner 환경 정보가 포함되지 않는다.
- [QuickByte·FastAPI 실행](https://github.com/Syooon0/codereferee-sandbox/actions/runs/48578336994)과 [Express 재실행](https://github.com/Syooon0/codereferee-sandbox/actions/runs/48578775854)에서 Actions 로그를 볼 수 있다.
- Express 첫 6회는 `verify`에서 패키지 매니저를 결정할 수 없어 장애 주입 전에 중단됐다. [초기 실행 기록](setup-failures/)을 보관했다. 정식 집계에는 같은 애플리케이션 커밋에 npm을 명시해 다시 실행한 6회를 사용했다.
