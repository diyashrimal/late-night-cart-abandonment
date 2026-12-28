-- Q1. Where in the funnel do late-night sessions leak, compared to the rest of the day?
-- Late night = sessions starting 23:00-02:59.
WITH session_daypart AS (
    SELECT session_id,
           CASE WHEN HOUR(session_start) IN (23, 0, 1, 2) THEN 'Late night (11PM-3AM)'
                ELSE 'Rest of day' END AS daypart
    FROM sessions
),
stage_counts AS (
    SELECT sd.daypart,
           e.event_name,
           COUNT(DISTINCT e.session_id) AS sessions
    FROM events e
    JOIN session_daypart sd USING (session_id)
    GROUP BY 1, 2
)
SELECT daypart,
       event_name AS stage,
       CASE event_name WHEN 'app_open' THEN 1 WHEN 'search' THEN 2 WHEN 'add_to_cart' THEN 3
            WHEN 'view_cart' THEN 4 WHEN 'checkout_start' THEN 5
            WHEN 'payment_attempt' THEN 6 WHEN 'order_placed' THEN 7 END AS stage_order,
       sessions,
       ROUND(sessions / FIRST_VALUE(sessions) OVER w, 4)            AS pct_of_sessions,
       ROUND(sessions / LAG(sessions) OVER w, 4)                    AS step_conversion
FROM stage_counts
WINDOW w AS (PARTITION BY daypart ORDER BY
    CASE event_name WHEN 'app_open' THEN 1 WHEN 'search' THEN 2 WHEN 'add_to_cart' THEN 3
         WHEN 'view_cart' THEN 4 WHEN 'checkout_start' THEN 5
         WHEN 'payment_attempt' THEN 6 WHEN 'order_placed' THEN 7 END)
ORDER BY daypart, stage_order;
