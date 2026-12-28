-- Q4. Does a bad first late-night experience hurt retention?
-- Users whose FIRST cart ever was built late at night, split by what happened,
-- and whether they came back within 30 days. Only users with 30 days of runway.
WITH first_cart AS (
    SELECT c.user_id, c.session_id, s.session_start, c.oos_items,
           ROW_NUMBER() OVER (PARTITION BY c.user_id ORDER BY s.session_start) AS rn
    FROM carts c JOIN sessions s USING (session_id)
),
first_late AS (
    SELECT f.user_id, f.session_start,
           CASE WHEN o.session_id IS NOT NULL THEN '1. Ordered'
                WHEN f.oos_items > 0         THEN '3. Abandoned - item out of stock'
                ELSE                              '2. Abandoned - all items in stock' END AS outcome
    FROM first_cart f
    LEFT JOIN orders o USING (session_id)
    WHERE f.rn = 1
      AND HOUR(f.session_start) IN (23, 0, 1, 2)
      AND f.session_start < (SELECT MAX(session_start) FROM sessions) - INTERVAL 30 DAY
)
SELECT outcome,
       COUNT(*)                                                     AS users,
       ROUND(AVG(CASE WHEN EXISTS (
           SELECT 1 FROM sessions s2
           WHERE s2.user_id = fl.user_id
             AND s2.session_start >  fl.session_start + INTERVAL 1 HOUR
             AND s2.session_start <= fl.session_start + INTERVAL 30 DAY
       ) THEN 1 ELSE 0 END), 4)                                     AS returned_within_30d
FROM first_late fl
GROUP BY 1
ORDER BY 1;
