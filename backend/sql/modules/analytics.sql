-- [기능 B 소유] Level 4. 데이터 분석 전용 일별 집계 테이블 초안입니다.
-- 승인 전에는 DB에 적용하지 않습니다. (AGENTS.md: 사용자 승인 없이 DB 구조를 변경하지 않는다)
-- 원본 업무 테이블(기능 A 등)을 직접 조인하지 않도록 facility_type, region을 함께 저장합니다.
-- 적재 방식: MVP는 원본 집계 배치(SQL), 확장 시 Spark Batch Gold 결과 적재.
-- 이식성을 위해 MariaDB 전용 구문(ENGINE, COMMENT)은 쓰지 않습니다. 테스트에서 SQLite로도 실행합니다.

-- 물류센터별 생산성: 일자·거점별 처리량과 작업 시간
CREATE TABLE analytics_facility_daily (
    stat_date DATE NOT NULL,
    facility_id VARCHAR(30) NOT NULL,
    facility_type VARCHAR(20) NOT NULL,
    region VARCHAR(50),
    processed_orders INT NOT NULL DEFAULT 0,
    inbound_quantity INT NOT NULL DEFAULT 0,
    outbound_quantity INT NOT NULL DEFAULT 0,
    work_hours DECIMAL(10, 2) NOT NULL DEFAULT 0,
    total_processing_minutes DECIMAL(14, 2) NOT NULL DEFAULT 0,
    PRIMARY KEY (stat_date, facility_id)
);

-- 배송 지연: 일자·출고 거점별 배송 건수와 지연
CREATE TABLE analytics_delivery_daily (
    stat_date DATE NOT NULL,
    facility_id VARCHAR(30) NOT NULL,
    facility_type VARCHAR(20) NOT NULL,
    region VARCHAR(50),
    total_shipments INT NOT NULL DEFAULT 0,
    delayed_shipments INT NOT NULL DEFAULT 0,
    total_delay_minutes DECIMAL(14, 2) NOT NULL DEFAULT 0,
    PRIMARY KEY (stat_date, facility_id)
);

-- 재고 조달 효율: 일자·매장·공급 센터별 발주와 충족
CREATE TABLE analytics_replenishment_daily (
    stat_date DATE NOT NULL,
    store_facility_id VARCHAR(30) NOT NULL,
    source_facility_id VARCHAR(30) NOT NULL,
    region VARCHAR(50),
    request_count INT NOT NULL DEFAULT 0,
    requested_quantity INT NOT NULL DEFAULT 0,
    fulfilled_quantity INT NOT NULL DEFAULT 0,
    completed_count INT NOT NULL DEFAULT 0,
    total_lead_time_hours DECIMAL(14, 2) NOT NULL DEFAULT 0,
    stockout_count INT NOT NULL DEFAULT 0,
    PRIMARY KEY (stat_date, store_facility_id, source_facility_id)
);

-- 수요 예측 원천: 일자·거점·SKU별 수요(온라인 주문 + 매장 판매)
CREATE TABLE analytics_demand_daily (
    stat_date DATE NOT NULL,
    facility_id VARCHAR(30) NOT NULL,
    facility_type VARCHAR(20) NOT NULL,
    region VARCHAR(50),
    sku_id VARCHAR(50) NOT NULL,
    demand_quantity INT NOT NULL DEFAULT 0,
    PRIMARY KEY (stat_date, facility_id, sku_id)
);
