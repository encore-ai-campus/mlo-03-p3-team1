# 우편번호 대표 좌표

`postcode_centroids.csv`는 5자리 우편번호를 배송지의 대표 좌표로 바꾸는 오프라인 자료다.
주문 시 이 좌표와 `warehouse.latitude`, `warehouse.longitude` 사이의 직선거리를 계산한다.
센터가 주문 상품 전체를 출고할 수 있어야 하며, 선택한 센터 안에서는 FEFO로 LOT을 배분한다.

- 원천: [GeoNames 대한민국 우편번호 자료](https://www.geonames.org/export/zip/), [접근 가능한 미러](https://symerio.github.io/postal-codes-data/)
- 원천 파일: `KR.txt` (조회일: 2026-12-30)
- 가공: 동일 우편번호에 좌표가 여러 개면 위도와 경도의 산술평균을 사용했다.
- 범위: 5자리 우편번호 34,249개. 자료에 없는 우편번호는 기존 권역 기준으로 센터를 선택한다.
- 라이선스: [GeoNames 데이터 이용 조건](https://www.geonames.org/export/)에 따른 출처 표시.

대표 좌표의 직선거리는 실제 도로 주행거리나 배송 시간을 뜻하지 않는다. 우편번호 자료를 갱신하면 배송지 좌표와 센터 선택 결과를 다시 확인해야 한다.
