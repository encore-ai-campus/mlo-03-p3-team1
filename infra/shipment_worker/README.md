# 출고 자동 작업자

주문의 출고 작업을 피킹 → 포장 → 출고 → 배송 완료로 진행하는 상시 실행 서비스입니다. 코드는 [`backend/services/inventory/shipment_worker.py`](../../backend/services/inventory/shipment_worker.py)에 있고, 재고 서비스(8005)의 배포본으로 별도 systemd 서비스 `omni_shipment_worker`를 실행합니다. 작업 규칙과 스위치는 [백엔드 문서](../../backend/README.md#출고-작업-피킹포장출고)를 참고하세요.

## 동작

- 5초마다 끝낼 작업을 끝내고, 빈 인원만큼 오래된 작업부터 시작합니다.
- 두 서버에 모두 설치합니다. DB의 이름 잠금을 가진 **한 대만 일하고**, 그 서버가 멈추거나 DB 연결이 끊기면 다른 서버가 이어받습니다.
- 작업 하나가 실패해도 다른 작업은 계속하고, 실패한 작업은 다음 번에 다시 시도합니다.
- 스위치가 꺼져 있어도 이미 만든 출고 작업은 끝까지 처리합니다. 출고 작업이 없으면 조회만 합니다.
- 시각은 서버 시계로 계산하므로 두 서버의 시각이 맞아야 합니다.

## 설치

서버 변경이므로 승인을 받고 진행합니다. 자동 작업자 코드가 포함된 재고 서비스를 배포한 뒤 두 서버(127, 128)에서 각각 실행합니다. 새 환경변수와 라이브러리는 없습니다.

```sh
scp infra/shipment_worker/setup_shipment_worker.sh test@<서버 주소>:/tmp/
ssh test@<서버 주소>
sudo bash /tmp/setup_shipment_worker.sh
```

## 운영

```sh
systemctl status omni_shipment_worker
journalctl -u omni_shipment_worker -f
sudo systemctl restart omni_shipment_worker        # 재고 서비스를 배포한 뒤
sudo systemctl disable --now omni_shipment_worker  # 중지. 두 서버에서 모두 실행해야 멈춥니다.
```

- **Jenkins는 이 서비스를 재시작하지 않습니다.** 재고 서비스를 배포하면 두 서버에서 직접 재시작합니다. 재시작하지 않으면 이전 코드로 계속 일합니다.
- 동작 여부는 `backend/`에서 `python -m scripts.manage_shipment_flow status`로 확인합니다. 60초 넘게 확인되지 않으면 `멈춤`으로 표시됩니다.
- `건너뜀` 로그는 고객이 먼저 취소했거나 관리자가 맡은 작업이라는 뜻이며 오류가 아닙니다. `출고 작업 실패`가 반복되면 해당 `shipment_id`를 확인합니다.
