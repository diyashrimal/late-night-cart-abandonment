-- Q5. How big is the prize? Monthly late-night value if we close HALF the
-- cart-to-order gap versus the rest of the day.
WITH by_daypart AS (
    SELECT HOUR(s.session_start) IN (23, 0, 1, 2)                     AS is_late,
           COUNT(c.session_id)                                        AS carts,
           COUNT(o.session_id)                                        AS orders,
           COUNT(o.session_id) / COUNT(c.session_id)                  AS cart_to_order,
           AVG(o.gmv)                                                 AS aov,
           AVG(o.delivery_fee)                                        AS avg_fee,
           COUNT(DISTINCT CAST(s.session_start AS DATE))              AS days
    FROM sessions s
    JOIN carts c USING (session_id)
    LEFT JOIN orders o USING (session_id)
    GROUP BY 1
),
late AS (SELECT * FROM by_daypart WHERE is_late),
day  AS (SELECT * FROM by_daypart WHERE NOT is_late)
SELECT ROUND(late.carts / late.days * 30, 0)                         AS late_carts_per_month,
       ROUND(late.cart_to_order, 4)                                   AS late_cart_to_order,
       ROUND(day.cart_to_order, 4)                                    AS day_cart_to_order,
       ROUND((late.cart_to_order + day.cart_to_order) / 2, 4)         AS target_cart_to_order,
       ROUND(late.aov, 0)                                             AS late_aov,
       ROUND(late.carts / late.days * 30
             * (day.cart_to_order - late.cart_to_order) / 2, 0)       AS extra_orders_per_month,
       ROUND(late.carts / late.days * 30
             * (day.cart_to_order - late.cart_to_order) / 2 * late.aov, 0) AS extra_gmv_per_month,
       -- net revenue = take rate on GMV + delivery fee (TAKE_RATE = 0.18 in config.py)
       ROUND(late.carts / late.days * 30
             * (day.cart_to_order - late.cart_to_order) / 2
             * (0.18 * late.aov + late.avg_fee), 0)                   AS extra_net_revenue_per_month
FROM late, day;
