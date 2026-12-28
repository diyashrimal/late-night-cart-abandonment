-- Q3. For late-night carts, what drives abandonment? Out-of-stock items vs. fees.
-- fee_share = delivery fees as a % of cart value, the "this isn't worth it" signal.
WITH late_carts AS (
    SELECT c.*,
           (c.small_cart_fee + c.late_night_fee)                       AS fees,
           (c.small_cart_fee + c.late_night_fee) / c.cart_value        AS fee_share,
           o.session_id IS NOT NULL                                    AS ordered,
           ck.session_id IS NOT NULL                                   AS started_checkout
    FROM carts c
    JOIN sessions s USING (session_id)
    LEFT JOIN orders o USING (session_id)
    LEFT JOIN (SELECT DISTINCT session_id FROM events
               WHERE event_name = 'checkout_start') ck USING (session_id)
    WHERE HOUR(s.session_start) IN (23, 0, 1, 2)
)
SELECT CASE WHEN oos_items > 0 THEN 'Has out-of-stock item' ELSE 'All items in stock' END
           AS stock_status,
       CASE WHEN fee_share < 0.15 THEN '1. Fees < 15% of cart'
            WHEN fee_share < 0.30 THEN '2. Fees 15-30% of cart'
            ELSE                       '3. Fees > 30% of cart' END     AS fee_bucket,
       COUNT(*)                                                        AS carts,
       ROUND(AVG(started_checkout::INT), 4)                            AS cart_to_checkout,
       ROUND(AVG(ordered::INT), 4)                                     AS cart_to_order,
       ROUND(AVG(cart_value), 0)                                       AS avg_cart_value
FROM late_carts
GROUP BY 1, 2
ORDER BY 1, 2;
