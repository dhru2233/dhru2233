# SQL Window Functions Practice

Window functions compute across rows related to the current row without collapsing them like GROUP BY.

## ROW_NUMBER vs RANK vs DENSE_RANK

```sql
SELECT
  customer_id,
  order_date,
  amount,
  ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY order_date) AS rn,
  RANK() OVER (PARTITION BY customer_id ORDER BY amount DESC) AS rnk,
  DENSE_RANK() OVER (PARTITION BY customer_id ORDER BY amount DESC) AS dense_rnk
FROM orders;
```

- ROW_NUMBER: unique sequential number, ties broken arbitrarily.
- RANK: ties share a rank, next rank skips (1, 1, 3).
- DENSE_RANK: ties share a rank, no skip (1, 1, 2).

## Running total and lag

```sql
SELECT
  order_date,
  amount,
  SUM(amount) OVER (ORDER BY order_date) AS running_total,
  LAG(amount) OVER (ORDER BY order_date) AS prev_amount
FROM daily_sales;
```

Use case: day-over-day change = amount - prev_amount; running total for cumulative revenue dashboards.
