-- SAP Z 테이블을 흉내 낸 SQLite 테이블 8개.
-- 실제 SAP(HANA)에서는 SE11에서 만드는 DDIC 테이블이고, 여기서는 SQLite가 그 자리를 대신한다.
-- MANDT(클라이언트)는 SAP 관례대로 모든 테이블의 첫 키이고 값은 '001' 하나다.
-- 빈 숫자는 NULL로 넣는다(SAP라면 초기값 0).

-- ── PP(생산) 비유: 한국전력거래소 공공데이터 ──────────────────────────

-- 발전원 마스터 (SAP의 플랜트 WERKS에 해당)
CREATE TABLE ZRAG_WERKS (
  MANDT    TEXT NOT NULL,
  WERKS    TEXT NOT NULL,   -- 발전원 코드 (NUCL 원자력, LNG, SOLR 태양광 …)
  NAME1    TEXT,            -- 이름
  FUEL_GRP TEXT,            -- 묶음 코드 (NUCLEAR, COAL, GAS, OIL, PUMPED, RENEW, OTHER)
  GRP_TXT  TEXT,            -- 묶음 이름
  API_CD   TEXT,            -- 원본 API의 코드
  PRIMARY KEY (MANDT, WERKS)
) WITHOUT ROWID;

-- 발전원별 시간 실적과 설비용량 (2025년)
CREATE TABLE ZRAG_PP_HOUR (
  MANDT   TEXT NOT NULL,
  WERKS   TEXT NOT NULL,
  BUDAT   TEXT NOT NULL,    -- 일자 YYYYMMDD
  HOUR_NO TEXT NOT NULL,    -- 시 01~24 (그 시각에 끝나는 1시간)
  ACT_QTY REAL,             -- 실적(MWh)
  CAP_QTY REAL,             -- 설비용량(MW)
  MEINS   TEXT,             -- 단위
  SRC     TEXT,             -- 출처 코드
  PRIMARY KEY (MANDT, WERKS, BUDAT, HOUR_NO)
) WITHOUT ROWID;
CREATE INDEX ZRAG_PP_HOUR_BUDAT ON ZRAG_PP_HOUR (MANDT, BUDAT);

-- 전국 시간별 계획(하루 전 수요예측)과 실적
CREATE TABLE ZRAG_PP_DMD (
  MANDT      TEXT NOT NULL,
  BUDAT      TEXT NOT NULL,
  HOUR_NO    TEXT NOT NULL,
  PLAN_LAND  REAL,          -- 계획 육지(MW)
  PLAN_JEJU  REAL,          -- 계획 제주(MW)
  PLAN_QTY   REAL,          -- 계획 합계(MW)
  ACT_DEMAND REAL,          -- 실적 수요(MW)
  ACT_TRADE  REAL,          -- 실적 거래량(MWh, 발전원별 실적 합계)
  MEINS      TEXT,
  PRIMARY KEY (MANDT, BUDAT, HOUR_NO)
) WITHOUT ROWID;

-- 시간별 SMP(계통한계가격 = 전력 도매가격)
CREATE TABLE ZRAG_SMP (
  MANDT      TEXT NOT NULL,
  BUDAT      TEXT NOT NULL,
  HOUR_NO    TEXT NOT NULL,
  AREA       TEXT NOT NULL, -- LAND 육지, JEJU 제주
  SMP        REAL,          -- 원/kWh
  WAERS      TEXT,
  PEINH_UNIT TEXT,
  PRIMARY KEY (MANDT, BUDAT, HOUR_NO, AREA)
) WITHOUT ROWID;

-- 발전원 묶음별 월 입찰량과 거래량 (2002-01 ~)
CREATE TABLE ZRAG_PP_MONTH (
  MANDT    TEXT NOT NULL,
  SPMON    TEXT NOT NULL,   -- 월 YYYYMM
  FUEL_GRP TEXT NOT NULL,
  BID_QTY  REAL,            -- 입찰량(GWh)
  ACT_QTY  REAL,            -- 거래량(GWh)
  PRIMARY KEY (MANDT, SPMON, FUEL_GRP)
) WITHOUT ROWID;

-- ── MM(자재) 비유: 서울 가락시장 공공데이터 ──────────────────────────

-- 품목 마스터 (SAP의 자재 MATNR에 해당)
CREATE TABLE ZRAG_MATNR (
  MANDT TEXT NOT NULL,
  MATNR TEXT NOT NULL,      -- 품목 코드
  MAKTX TEXT,               -- 품목명
  MATKL TEXT,               -- 부류
  MEINS TEXT,
  PRIMARY KEY (MANDT, MATNR)
) WITHOUT ROWID;

-- 출하지(산지) 마스터 (SAP의 공급업체 LIFNR에 해당)
CREATE TABLE ZRAG_LIFNR (
  MANDT TEXT NOT NULL,
  LIFNR TEXT NOT NULL,
  NAME1 TEXT,               -- 출하지 이름 (시·군)
  REGIO TEXT,               -- 시도
  PRIMARY KEY (MANDT, LIFNR)
) WITHOUT ROWID;

-- 일별 품목·출하지·법인별 입고량과 단가 (2026-09-02 하루)
CREATE TABLE ZRAG_MM_GR (
  MANDT   TEXT NOT NULL,
  BUDAT   TEXT NOT NULL,
  MATNR   TEXT NOT NULL,
  VRTY    TEXT NOT NULL,    -- 품종
  LIFNR   TEXT NOT NULL,
  EKORG   TEXT NOT NULL,    -- 도매법인
  MENGE   REAL,             -- 반입량
  MEINS   TEXT,
  PKG_CNT REAL,             -- 포장 수
  DMBTR   REAL,             -- 금액(원)
  WAERS   TEXT,
  NETPR   REAL,             -- 평균 단가
  PR_MIN  REAL,
  PR_MAX  REAL,
  LOT_CNT INTEGER,          -- 경매 건수
  SRC     TEXT,
  PRIMARY KEY (MANDT, BUDAT, MATNR, VRTY, LIFNR, EKORG)
) WITHOUT ROWID;
CREATE INDEX ZRAG_MM_GR_BUDAT ON ZRAG_MM_GR (MANDT, BUDAT);
