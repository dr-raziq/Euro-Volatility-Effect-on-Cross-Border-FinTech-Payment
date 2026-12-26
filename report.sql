CREATE VIEW IF NOT EXISTS movements AS
WITH history AS (
    SELECT *, LAG(close) OVER w AS prior_close, LAG(date) OVER w AS prior_date
    FROM rates
    WINDOW w AS (PARTITION BY currency ORDER BY date)
)
SELECT date, substr(date,1,7) AS month, currency, close,
       julianday(date)-julianday(prior_date) AS gap_days,
       CASE WHEN julianday(date)-julianday(prior_date) <= 5
            THEN close/prior_close-1 END AS change
FROM history;

CREATE VIEW IF NOT EXISTS monthly AS
WITH counts AS (
    SELECT month, currency, COUNT(*) AS quotes, COUNT(change) AS moves,
           SUM(CASE WHEN ABS(change) >= 0.01 THEN 1 ELSE 0 END) AS alerts,
           MAX(ABS(change)) AS peak
    FROM movements GROUP BY month, currency
), scored AS (
    SELECT c.*, s.volatility, s.p95,
           CASE WHEN moves < 15 THEN 'Limited' ELSE 'Standard' END AS coverage
    FROM counts c JOIN stats s USING (month, currency)
)
SELECT *, CASE WHEN coverage='Standard' THEN
       DENSE_RANK() OVER (PARTITION BY month, coverage ORDER BY volatility DESC)
       END AS risk_rank
FROM scored;

CREATE VIEW IF NOT EXISTS exceptions AS
SELECT * FROM monthly m
WHERE coverage='Standard' AND volatility > (
    SELECT AVG(volatility) FROM monthly b
    WHERE b.currency=m.currency AND b.coverage='Standard'
);