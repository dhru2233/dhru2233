# SQL CTEs — Chained and Recursive

Day 2 of my 30-day data engineering plan. Yesterday was window functions;
today is Common Table Expressions (CTEs) — naming a subquery with `WITH` so a
multi-step query reads top to bottom, like small pipeline stages.

Examples use PostgreSQL syntax unless noted. The chained-CTE and recursive
hierarchy queries below were also checked against sample data in SQLite
(same logic, only the string/date functions differ between engines).

## 1. Chained CTEs: one step per name

Problem: which customers spent more than the average customer, counting
only completed orders?

```sql
WITH completed_orders AS (
    SELECT customer_id, amount
    FROM orders
    WHERE status = 'completed'
),
customer_totals AS (
    SELECT
        customer_id,
        SUM(amount) AS total_amount,
        COUNT(*)    AS order_count
    FROM completed_orders
    GROUP BY customer_id
)
SELECT customer_id, total_amount, order_count
FROM customer_totals
WHERE total_amount > (SELECT AVG(total_amount) FROM customer_totals)
ORDER BY total_amount DESC;
```

Why this shape helps:

- Each CTE does one job: filter first, aggregate second, compare last.
  Debugging means running one stage at a time.
- `customer_totals` is referenced twice (main query + average subquery)
  without copy-pasting the aggregation.
- The same logic as nested subqueries would bury the filter three levels
  deep and repeat the `GROUP BY` block.

Rule of thumb: use a CTE when a step is reused, or when naming the step
makes the query easier to explain. A one-off simple filter is fine inline.

## 2. CTE vs subquery — performance note

A CTE is mainly a readability tool, not a guaranteed optimisation.

- In PostgreSQL 12+, a CTE referenced once is usually inlined into the main
  query (like a subquery), so the planner can still push filters down.
- `AS MATERIALIZED` forces PostgreSQL to compute the CTE once and reuse the
  result — useful when it is referenced several times or is expensive.
- `AS NOT MATERIALIZED` forces inlining when you want the planner to merge
  it with the outer query.
- Default first; reach for `MATERIALIZED` only after `EXPLAIN` shows the
  same work being repeated.

## 3. Recursive CTE: walking a hierarchy

Problem: list every employee with their depth in the org chart and the
manager chain above them.

```sql
WITH RECURSIVE org AS (
    -- Anchor: the top of the hierarchy
    SELECT
        employee_id,
        name,
        manager_id,
        0 AS depth,
        name AS path
    FROM employees
    WHERE manager_id IS NULL

    UNION ALL

    -- Recursive step: direct reports of the rows found so far
    SELECT
        e.employee_id,
        e.name,
        e.manager_id,
        o.depth + 1,
        o.path || ' > ' || e.name
    FROM employees e
    JOIN org o ON e.manager_id = o.employee_id
)
SELECT employee_id, name, depth, path
FROM org
ORDER BY path;
```

How it runs:

1. The anchor query produces the starting rows (depth 0).
2. The recursive query joins the table back to those rows to find the
   next level, then repeats on the new rows.
3. It stops when a round produces no new rows.

Requirements and pitfalls:

- The keyword is `WITH RECURSIVE`, and the two parts are joined with
  `UNION ALL` (use `UNION` only if you deliberately want duplicate
  removal, which is slower).
- Column names and types come from the anchor part; the recursive part
  must match them in count and compatible types.
- Bad data can loop forever: if A manages B and B manages A, the
  recursion never ends. A safety guard is to cap the depth, e.g.
  `WHERE o.depth < 20` in the recursive step, and to track visited ids
  in the path when cycles are possible.
- The same pattern fits category trees, bill-of-materials, and
  parent-child comment threads — anywhere depth is unknown in advance.

## 4. Recursive date series (filling missing days)

Reports often need one row per day even when no orders happened that day.
A recursive CTE can generate the calendar; in PostgreSQL
`generate_series` does the same job more directly.

```sql
WITH RECURSIVE days AS (
    SELECT DATE '2026-12-01' AS day
    UNION ALL
    SELECT day + INTERVAL '1 day'
    FROM days
    WHERE day < DATE '2026-12-07'
)
SELECT
    d.day,
    COALESCE(SUM(o.amount), 0) AS daily_revenue
FROM days d
LEFT JOIN orders o
    ON o.order_date = d.day
   AND o.status = 'completed'
GROUP BY d.day
ORDER BY d.day;
```

The `LEFT JOIN` + `COALESCE` is the point: days with no completed orders
still appear, with revenue 0 instead of disappearing from the report.

## 5. Interview-style checks

**Q: Find duplicate customer emails, keeping the count.**

```sql
WITH email_counts AS (
    SELECT email, COUNT(*) AS n
    FROM customers
    GROUP BY email
)
SELECT email, n
FROM email_counts
WHERE n > 1
ORDER BY n DESC;
```

**Q: Can a later CTE reference an earlier one?**
Yes — that is chaining (section 1). A CTE cannot reference itself unless
it is declared `RECURSIVE`, and it cannot reference a CTE defined after it.

**Q: Does a CTE store its result like a temp table?**
Not by default. It is a named query expression scoped to one statement;
PostgreSQL may inline it or materialise it (section 2). For reuse across
statements, use a temp table or a view instead.

## Takeaways

- Name each pipeline stage with a CTE; keep one job per stage.
- Chaining beats nesting for readability and reuse within one query.
- Recursive CTE = anchor + `UNION ALL` + self-join, with a termination
  condition you can point to.
- Guard recursion against cycles and runaway depth on real data.
