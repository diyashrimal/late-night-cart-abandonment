-- Q6. Is the late-night problem the same everywhere? Prioritise rollout cities.
SELECT s.city,
       COUNT(c.session_id)                                            AS late_carts,
       ROUND(COUNT(o.session_id) / COUNT(c.session_id), 4)            AS cart_to_order,
       ROUND(AVG(CASE WHEN c.oos_items > 0 THEN 1 ELSE 0 END), 4)     AS carts_with_oos_share,
       ROUND(AVG(c.cart_value), 0)                                    AS avg_cart_value
FROM sessions s
JOIN carts c USING (session_id)
LEFT JOIN orders o USING (session_id)
WHERE HOUR(s.session_start) IN (23, 0, 1, 2)
GROUP BY 1
ORDER BY carts_with_oos_share DESC;
