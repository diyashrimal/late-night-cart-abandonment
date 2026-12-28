-- Data quality checks: every check should return 0 problem rows.
SELECT 'orders without a cart' AS check_name, COUNT(*) AS problem_rows
FROM orders o LEFT JOIN carts c USING (session_id) WHERE c.session_id IS NULL
UNION ALL
SELECT 'sessions with events out of order', COUNT(*) FROM (
    SELECT session_id
    FROM events
    GROUP BY session_id
    HAVING MIN(CASE WHEN event_name = 'app_open' THEN event_ts END) > MIN(event_ts)
)
UNION ALL
SELECT 'duplicate order sessions', COUNT(*) - COUNT(DISTINCT session_id) FROM orders
UNION ALL
SELECT 'sessions before user signup', COUNT(*)
FROM sessions s JOIN users u USING (user_id)
WHERE CAST(s.session_start AS DATE) < u.signup_date
UNION ALL
SELECT 'negative GMV orders', COUNT(*) FROM orders WHERE gmv < 0;
