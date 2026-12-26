"""SQL joins practice with worked, tested examples.

Runs against an in-memory SQLite database (standard library only), so every
query below is executed and checked with an assert. The same SQL works in
PostgreSQL/MySQL with only minor syntax differences.

Patterns covered (common fresher interview questions):
1. INNER JOIN   - employees with their department name
2. LEFT JOIN    - every department, including one with no employees
                  (COUNT(e.id), not COUNT(*), so empty departments show 0)
3. Self-join    - each employee with their manager's name
4. Anti-join    - customers who have never placed an order
5. GROUP BY + HAVING - departments whose average salary is over 50,000
"""

import sqlite3


def build_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.executescript(
        """
        CREATE TABLE departments (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL
        );
        CREATE TABLE employees (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            department_id INTEGER REFERENCES departments(id),
            manager_id INTEGER REFERENCES employees(id),
            salary INTEGER NOT NULL
        );
        CREATE TABLE customers (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL
        );
        CREATE TABLE orders (
            id INTEGER PRIMARY KEY,
            customer_id INTEGER REFERENCES customers(id),
            amount INTEGER NOT NULL
        );

        INSERT INTO departments VALUES
            (1, 'Engineering'), (2, 'Sales'), (3, 'Finance');

        INSERT INTO employees VALUES
            (1, 'Asha',  1, NULL, 90000),
            (2, 'Rohan', 1, 1,    60000),
            (3, 'Meera', 1, 1,    55000),
            (4, 'Karan', 2, NULL, 45000),
            (5, 'Isha',  2, 4,    40000);
        -- Finance (id 3) deliberately has no employees.

        INSERT INTO customers VALUES
            (1, 'Nikhil'), (2, 'Priya'), (3, 'Arjun');

        INSERT INTO orders VALUES
            (101, 1, 1200), (102, 1, 800), (103, 2, 2500);
        -- Arjun (id 3) deliberately has no orders.
        """
    )
    return conn


def employees_with_department(conn):
    """INNER JOIN: only employees who belong to a department."""
    return conn.execute(
        """
        SELECT e.name, d.name
        FROM employees e
        JOIN departments d ON d.id = e.department_id
        ORDER BY e.id
        """
    ).fetchall()


def department_headcount(conn):
    """LEFT JOIN: keep every department, even with zero employees.

    COUNT(e.id) counts only matched employee rows, so an empty department
    correctly shows 0. COUNT(*) would wrongly show 1 for Finance because
    the LEFT JOIN still produces one row with NULL employee columns.
    """
    return conn.execute(
        """
        SELECT d.name, COUNT(e.id)
        FROM departments d
        LEFT JOIN employees e ON e.department_id = d.id
        GROUP BY d.id, d.name
        ORDER BY d.id
        """
    ).fetchall()


def employees_with_manager(conn):
    """Self-join: join employees to itself to get the manager's name.

    LEFT JOIN keeps top-level employees (manager_id IS NULL) in the result.
    """
    return conn.execute(
        """
        SELECT e.name, m.name
        FROM employees e
        LEFT JOIN employees m ON m.id = e.manager_id
        ORDER BY e.id
        """
    ).fetchall()


def customers_without_orders(conn):
    """Anti-join: LEFT JOIN, then keep rows where the order side is NULL."""
    return conn.execute(
        """
        SELECT c.name
        FROM customers c
        LEFT JOIN orders o ON o.customer_id = c.id
        WHERE o.id IS NULL
        ORDER BY c.id
        """
    ).fetchall()


def departments_avg_salary_over(conn, threshold=50000):
    """GROUP BY + HAVING: HAVING filters after grouping (WHERE cannot)."""
    return conn.execute(
        """
        SELECT d.name, AVG(e.salary)
        FROM departments d
        JOIN employees e ON e.department_id = d.id
        GROUP BY d.id, d.name
        HAVING AVG(e.salary) > ?
        ORDER BY d.id
        """,
        (threshold,),
    ).fetchall()


def run_self_tests() -> None:
    conn = build_db()

    assert employees_with_department(conn) == [
        ("Asha", "Engineering"),
        ("Rohan", "Engineering"),
        ("Meera", "Engineering"),
        ("Karan", "Sales"),
        ("Isha", "Sales"),
    ]

    assert department_headcount(conn) == [
        ("Engineering", 3),
        ("Sales", 2),
        ("Finance", 0),  # empty department kept by LEFT JOIN
    ]

    assert employees_with_manager(conn) == [
        ("Asha", None),
        ("Rohan", "Asha"),
        ("Meera", "Asha"),
        ("Karan", None),
        ("Isha", "Karan"),
    ]

    assert customers_without_orders(conn) == [("Arjun",)]

    result = departments_avg_salary_over(conn, 50000)
    assert len(result) == 1 and result[0][0] == "Engineering"
    assert abs(result[0][1] - (90000 + 60000 + 55000) / 3) < 0.01

    print("All SQL joins self-tests passed.")


if __name__ == "__main__":
    run_self_tests()
