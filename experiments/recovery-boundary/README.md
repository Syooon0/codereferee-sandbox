# Pod 삭제 복구 상한 경계 실험

기존 Java·Python·Node.js 18회와 별개로 Go net/http와 Ruby/Sinatra 레포를 추가한다. 레포별로 동일 커밋의 컨테이너 시작 지연을 18초와 24초로 설정하고 조건당 3회 반복한다. 별도 kind 클러스터에서 CodeReferee Sandbox API로 Litmus Pod 삭제를 실행한다. 상한은 일반 단일 서비스 manifest의 종료 유예 10초, readiness 주기 2초, 기동 여유 10초를 합한 22초로 예상한다. 판정에 쓰는 시간은 Sandbox가 관측한 HTTP 복구 시간이다.

실측 상한 차이가 5초 이내인 관측을 경계 표본으로 정의한다. 상한 이하가 통과 기대, 상한 초과가 실패 기대다. 동일 관측을 원본 형식과 기존 형식으로 각각 수정 전후 Judge에 입력한다. 기존 형식은 복구 설정 키만 `target_configuration`에서 `workload`로 바꾼다. 오통과는 상한 초과 중 Pass, 오실패는 상한 이하 중 Fail이다. Error와 미관측, 경계 범위 밖 표본은 각각 기록한다. 실제 시간이 의도한 조건의 반대쪽이면 그대로 기록하고 실측 기준으로 분류한다.
