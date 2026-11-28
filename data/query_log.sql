CREATE TABLE credit_risk.exposure_daily AS
SEL c.customer_id, c.exposure_amt, r.rating
FROM staging.counterparty_exposure c
INNER JOIN staging.counterparty_rating r
 ON c.customer_id = r.customer_id
WHERE c.as_of_dt = CURRENT_DATE;
-- 2
CREATE MULTISET VOLATILE TABLE vt_collateral AS (
 SEL collateral_id, customer_id, collateral_value
 FROM raw.collateral_feed
 WHERE load_ts > CURRENT_DATE - 1
) WITH DATA PRIMARY INDEX (collateral_id)
ON COMMIT PRESERVE ROWS;
-- 3
INS INTO gold.risk_report_daily (customer_id, exposure_amt, collateral_value, rating)
SEL e.customer_id, e.exposure_amt, v.collateral_value, e.rating
FROM credit_risk.exposure_daily e
LEFT OUTER JOIN vt_collateral v
 ON e.customer_id = v.customer_id
QUALIFY ROW_NUMBER() OVER (PARTITION BY e.customer_id ORDER BY e.exposure_amt DESC) = 1;
-- 4
EXEC risk_macros.refresh_regulatory_extract('CREDIT', CURRENT_DATE);