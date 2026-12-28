-- Q2. How do intent (add-to-cart rate) and cart-to-order conversion move across the day?
SELECT HOUR(s.session_start)                                  AS hour,
       COUNT(*)                                               AS sessions,
       COUNT(c.session_id)                                    AS carts,
       COUNT(o.session_id)                                    AS orders,
       ROUND(COUNT(c.session_id) / COUNT(*), 4)               AS add_to_cart_rate,
       ROUND(COUNT(o.session_id) / COUNT(c.session_id), 4)    AS cart_to_order_rate,
       ROUND(AVG(c.cart_value), 0)                            AS avg_cart_value,
       ROUND(AVG(CASE WHEN c.oos_items > 0 THEN 1 WHEN c.session_id IS NOT NULL THEN 0 END), 4) AS carts_with_oos_share,
       ROUND(AVG(c.small_cart_fee + c.late_night_fee), 1)     AS avg_fees,
       ROUND(AVG(c.eta_minutes_shown), 1)                     AS avg_eta_minutes
FROM sessions s
LEFT JOIN carts  c USING (session_id)
LEFT JOIN orders o USING (session_id)
GROUP BY 1
ORDER BY 1;
