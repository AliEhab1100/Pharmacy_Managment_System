"""Dashboard KPIs and Admin analytics / reporting service."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from app.auth.permissions import Permission, UserSession, require_permission
from app.config import DEFAULT_EXPIRY_WARNING_DAYS
from app.database.connection import DatabaseManager


class ReportService:
    """Provides real-time dashboard metrics and analytical reports from SQLite."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def get_admin_dashboard_data(
        self, current_user: UserSession | None, expiry_warning_days: int = DEFAULT_EXPIRY_WARNING_DAYS
    ) -> dict[str, Any]:
        """Return all KPIs, charts, and recent activity tables for the Admin Dashboard."""
        require_permission(current_user, Permission.VIEW_ADMIN_DASHBOARD)

        today = date.today()
        today_str = today.isoformat()
        month_prefix = today.strftime("%Y-%m")
        warn_str = (today + timedelta(days=expiry_warning_days)).isoformat()
        chart_start = (today - timedelta(days=13)).isoformat()

        with self.db.read_only() as conn:
            total_medicines = int(conn.execute("SELECT COUNT(*) FROM medicines").fetchone()[0])
            total_categories = int(conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0])
            total_stock_qty = int(
                conn.execute("SELECT COALESCE(SUM(current_stock_qty), 0) FROM medicines").fetchone()[0]
            )
            sales_today_row = conn.execute(
                """
                SELECT COUNT(*) AS cnt, COALESCE(SUM(total_amount), 0) AS total
                FROM sales
                WHERE status = 'Completed' AND date(sale_date) = date(?)
                """,
                (today_str,),
            ).fetchone()
            sales_month_row = conn.execute(
                """
                SELECT COUNT(*) AS cnt, COALESCE(SUM(total_amount), 0) AS total
                FROM sales
                WHERE status = 'Completed' AND strftime('%Y-%m', sale_date) = ?
                """,
                (month_prefix,),
            ).fetchone()

            low_stock_count = int(
                conn.execute(
                    """
                    SELECT COUNT(*) FROM medicines
                    WHERE status = 'Active' AND current_stock_qty <= min_stock_level
                    """
                ).fetchone()[0]
            )
            expiring_count = int(
                conn.execute(
                    """
                    SELECT COUNT(*) FROM batches
                    WHERE status = 'Active' AND quantity > 0
                      AND date(expiry_date) <= date(?)
                    """,
                    (warn_str,),
                ).fetchone()[0]
            )
            total_suppliers = int(conn.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0])
            total_customers = int(conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0])

            # 14-day sales series for chart
            raw_series = conn.execute(
                """
                SELECT date(sale_date) AS day, COALESCE(SUM(total_amount), 0) AS total
                FROM sales
                WHERE status = 'Completed' AND date(sale_date) >= date(?)
                GROUP BY date(sale_date)
                ORDER BY day ASC
                """,
                (chart_start,),
            ).fetchall()
            day_totals = {r["day"]: float(r["total"]) for r in raw_series}
            sales_trend = []
            for offset in range(13, -1, -1):
                d = (today - timedelta(days=offset)).isoformat()
                sales_trend.append({"date": d, "label": d[5:], "total": day_totals.get(d, 0.0)})

            # Most sold medicines (top 7)
            most_sold = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT m.medicine_name, SUM(si.quantity_sold) AS units_sold,
                           ROUND(SUM(si.total_value), 2) AS revenue
                    FROM sale_items si
                    JOIN sales s ON s.sale_id = si.sale_id
                    JOIN medicines m ON m.medicine_id = si.medicine_id
                    WHERE s.status = 'Completed'
                    GROUP BY m.medicine_id
                    ORDER BY units_sold DESC
                    LIMIT 7
                    """
                ).fetchall()
            ]

            # Recently added medicines
            recent_medicines = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT m.medicine_id, m.medicine_name, c.category_name,
                           m.selling_price, m.current_stock_qty, m.created_at
                    FROM medicines m
                    JOIN categories c ON c.category_id = m.category_id
                    ORDER BY m.medicine_id DESC
                    LIMIT 8
                    """
                ).fetchall()
            ]

            # Recent stock movements
            recent_movements = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT sm.movement_id, m.medicine_name, sm.movement_type,
                           sm.quantity_changed, sm.new_quantity, u.username, sm.movement_date
                    FROM stock_movements sm
                    JOIN medicines m ON m.medicine_id = sm.medicine_id
                    JOIN users u ON u.user_id = sm.user_id
                    ORDER BY sm.movement_id DESC
                    LIMIT 8
                    """
                ).fetchall()
            ]

            # Unread notifications / alerts
            alerts = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT notification_id, message, type, is_read, created_at
                    FROM notifications
                    ORDER BY is_read ASC, notification_id DESC
                    LIMIT 8
                    """
                ).fetchall()
            ]

            return {
                "kpis": {
                    "total_medicines": total_medicines,
                    "total_categories": total_categories,
                    "total_stock_qty": total_stock_qty,
                    "sales_today_amount": float(sales_today_row["total"]),
                    "sales_today_count": int(sales_today_row["cnt"]),
                    "sales_month_amount": float(sales_month_row["total"]),
                    "sales_month_count": int(sales_month_row["cnt"]),
                    "low_stock_medicines": low_stock_count,
                    "expiring_medicines": expiring_count,
                    "total_suppliers": total_suppliers,
                    "total_customers": total_customers,
                },
                "sales_trend": sales_trend,
                "most_sold": most_sold,
                "recent_medicines": recent_medicines,
                "recent_movements": recent_movements,
                "alerts": alerts,
            }

    def get_sales_dashboard_data(self, current_user: UserSession | None) -> dict[str, Any]:
        """Return KPIs and warnings tailored to the Sales (Cashier) dashboard."""
        require_permission(current_user, Permission.VIEW_SALES_DASHBOARD)
        assert current_user is not None

        today = date.today()
        today_str = today.isoformat()
        month_prefix = today.strftime("%Y-%m")

        with self.db.read_only() as conn:
            available_meds = int(
                conn.execute(
                    "SELECT COUNT(*) FROM medicines WHERE status = 'Active' AND current_stock_qty > 0"
                ).fetchone()[0]
            )
            low_stock_cnt = int(
                conn.execute(
                    "SELECT COUNT(*) FROM medicines WHERE status = 'Active' AND current_stock_qty <= min_stock_level"
                ).fetchone()[0]
            )
            my_today = conn.execute(
                """
                SELECT COUNT(*) AS cnt, COALESCE(SUM(total_amount), 0) AS total
                FROM sales
                WHERE sales_user_id = ? AND status = 'Completed' AND date(sale_date) = date(?)
                """,
                (current_user.user_id, today_str),
            ).fetchone()
            my_month = conn.execute(
                """
                SELECT COUNT(*) AS cnt, COALESCE(SUM(total_amount), 0) AS total
                FROM sales
                WHERE sales_user_id = ? AND status = 'Completed' AND strftime('%Y-%m', sale_date) = ?
                """,
                (current_user.user_id, month_prefix),
            ).fetchone()

            recent_own_sales = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT s.sale_id, s.sale_date, s.total_amount, s.status,
                           COALESCE(c.full_name, 'Walk-in') AS customer_name,
                           COUNT(si.sale_item_id) AS items_count
                    FROM sales s
                    LEFT JOIN customers c ON c.customer_id = s.customer_id
                    LEFT JOIN sale_items si ON si.sale_id = s.sale_id
                    WHERE s.sales_user_id = ?
                    GROUP BY s.sale_id
                    ORDER BY s.sale_id DESC
                    LIMIT 10
                    """,
                    (current_user.user_id,),
                ).fetchall()
            ]

            low_stock_list = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT medicine_id, medicine_name, current_stock_qty, min_stock_level, storage_location
                    FROM medicines
                    WHERE status = 'Active' AND current_stock_qty <= min_stock_level
                    ORDER BY current_stock_qty ASC, medicine_name ASC
                    LIMIT 12
                    """
                ).fetchall()
            ]

            return {
                "kpis": {
                    "available_medicines": available_meds,
                    "low_stock_warnings": low_stock_cnt,
                    "my_sales_today_amount": float(my_today["total"]),
                    "my_sales_today_count": int(my_today["cnt"]),
                    "my_sales_month_amount": float(my_month["total"]),
                    "my_sales_month_count": int(my_month["cnt"]),
                },
                "recent_own_sales": recent_own_sales,
                "low_stock_list": low_stock_list,
            }

    def generate_report(
        self,
        current_user: UserSession | None,
        report_type: str,
        date_from: str = "",
        date_to: str = "",
        category_id: int | None = None,
        expiry_warning_days: int = DEFAULT_EXPIRY_WARNING_DAYS,
    ) -> dict[str, Any]:
        """Generate structured table rows, summary stats, and chart data (Admin only)."""
        require_permission(current_user, Permission.VIEW_REPORTS)

        today = date.today()
        today_str = today.isoformat()
        warn_str = (today + timedelta(days=expiry_warning_days)).isoformat()

        def date_clause(col: str) -> tuple[str, list[Any]]:
            c: list[str] = []
            p: list[Any] = []
            if date_from.strip():
                c.append(f"date({col}) >= date(?)")
                p.append(date_from.strip())
            if date_to.strip():
                c.append(f"date({col}) <= date(?)")
                p.append(date_to.strip())
            return (" AND ".join(c), p)

        with self.db.read_only() as conn:
            if report_type in ("Daily Sales", "Monthly Sales", "Yearly Sales"):
                fmt = (
                    "%Y-%m-%d"
                    if report_type == "Daily Sales"
                    else ("%Y-%m" if report_type == "Monthly Sales" else "%Y")
                )
                clauses = ["s.status = 'Completed'"]
                params: list[Any] = []
                dc, dp = date_clause("s.sale_date")
                if dc:
                    clauses.append(dc)
                    params.extend(dp)
                if category_id is not None:
                    clauses.append("m.category_id = ?")
                    params.append(int(category_id))

                rows = [
                    dict(r)
                    for r in conn.execute(
                        f"""
                        SELECT strftime('{fmt}', s.sale_date) AS period,
                               COUNT(DISTINCT s.sale_id) AS sales_count,
                               COALESCE(SUM(si.quantity_sold), 0) AS units_sold,
                               ROUND(COALESCE(SUM(si.total_value), 0), 2) AS total_revenue
                        FROM sales s
                        JOIN sale_items si ON si.sale_id = s.sale_id
                        JOIN medicines m ON m.medicine_id = si.medicine_id
                        WHERE {' AND '.join(clauses)}
                        GROUP BY period
                        ORDER BY period ASC
                        """,
                        params,
                    ).fetchall()
                ]
                return {
                    "columns": [
                        ("period", "Period"),
                        ("sales_count", "Transactions"),
                        ("units_sold", "Units Sold"),
                        ("total_revenue", "Revenue"),
                    ],
                    "rows": rows,
                    "chart": {
                        "kind": "bar" if len(rows) <= 12 else "line",
                        "labels": [r["period"] for r in rows],
                        "values": [float(r["total_revenue"]) for r in rows],
                        "title": f"{report_type} Revenue",
                        "ylabel": "Revenue",
                    },
                }

            if report_type in ("Most Sold Medicines", "Least Sold Medicines"):
                order = "DESC" if report_type == "Most Sold Medicines" else "ASC"
                clauses = ["(s.status = 'Completed' OR s.sale_id IS NULL)"]
                params = []
                dc, dp = date_clause("s.sale_date")
                if dc and report_type == "Most Sold Medicines":
                    clauses.append(dc)
                    params.extend(dp)
                if category_id is not None:
                    clauses.append("m.category_id = ?")
                    params.append(int(category_id))

                # For Most Sold filter strictly to completed sales in range; for Least Sold include 0-sale medicines
                if report_type == "Most Sold Medicines":
                    date_join = f"AND {dc}" if dc else ""
                    rows = [
                        dict(r)
                        for r in conn.execute(
                            f"""
                            SELECT m.medicine_name, c.category_name,
                                   COALESCE(SUM(si.quantity_sold), 0) AS units_sold,
                                   ROUND(COALESCE(SUM(si.total_value), 0), 2) AS revenue
                            FROM medicines m
                            JOIN categories c ON c.category_id = m.category_id
                            JOIN sale_items si ON si.medicine_id = m.medicine_id
                            JOIN sales s ON s.sale_id = si.sale_id AND s.status = 'Completed' {date_join}
                            WHERE 1=1 {'AND m.category_id = ?' if category_id is not None else ''}
                            GROUP BY m.medicine_id
                            ORDER BY units_sold {order}
                            LIMIT 15
                            """,
                            dp + ([int(category_id)] if category_id is not None else []),
                        ).fetchall()
                    ]
                else:
                    date_join = f"AND {dc}" if dc else ""
                    rows = [
                        dict(r)
                        for r in conn.execute(
                            f"""
                            SELECT m.medicine_name, c.category_name,
                                   COALESCE(SUM(CASE WHEN s.status = 'Completed' THEN si.quantity_sold ELSE 0 END), 0) AS units_sold,
                                   ROUND(COALESCE(SUM(CASE WHEN s.status = 'Completed' THEN si.total_value ELSE 0 END), 0), 2) AS revenue
                            FROM medicines m
                            JOIN categories c ON c.category_id = m.category_id
                            LEFT JOIN sale_items si ON si.medicine_id = m.medicine_id
                            LEFT JOIN sales s ON s.sale_id = si.sale_id {date_join}
                            WHERE m.status = 'Active' {'AND m.category_id = ?' if category_id is not None else ''}
                            GROUP BY m.medicine_id
                            ORDER BY units_sold ASC, m.medicine_name ASC
                            LIMIT 15
                            """,
                            dp + ([int(category_id)] if category_id is not None else []),
                        ).fetchall()
                    ]

                return {
                    "columns": [
                        ("medicine_name", "Medicine"),
                        ("category_name", "Category"),
                        ("units_sold", "Units Sold"),
                        ("revenue", "Revenue"),
                    ],
                    "rows": rows,
                    "chart": {
                        "kind": "barh",
                        "labels": [r["medicine_name"][:22] for r in rows[:10]],
                        "values": [int(r["units_sold"]) for r in rows[:10]],
                        "title": f"{report_type} (Units)",
                        "ylabel": "Units Sold",
                    },
                }

            if report_type == "Stock Valuation":
                cat_clause = "AND m.category_id = ?" if category_id is not None else ""
                params = [today_str] + ([int(category_id)] if category_id is not None else [])
                rows = [
                    dict(r)
                    for r in conn.execute(
                        f"""
                        SELECT c.category_name,
                               COUNT(DISTINCT m.medicine_id) AS medicines_count,
                               COALESCE(SUM(b.quantity), 0) AS available_units,
                               ROUND(COALESCE(SUM(b.quantity * b.purchase_price), 0), 2) AS cost_value,
                               ROUND(COALESCE(SUM(b.quantity * m.selling_price), 0), 2) AS retail_value
                        FROM categories c
                        LEFT JOIN medicines m ON m.category_id = c.category_id
                        LEFT JOIN batches b ON b.medicine_id = m.medicine_id
                             AND b.status = 'Active' AND date(b.expiry_date) >= date(?)
                        WHERE 1=1 {cat_clause}
                        GROUP BY c.category_id
                        ORDER BY retail_value DESC
                        """,
                        params,
                    ).fetchall()
                ]
                return {
                    "columns": [
                        ("category_name", "Category"),
                        ("medicines_count", "Medicines"),
                        ("available_units", "Available Units"),
                        ("cost_value", "Cost Value"),
                        ("retail_value", "Retail Value"),
                    ],
                    "rows": rows,
                    "chart": {
                        "kind": "bar",
                        "labels": [r["category_name"][:14] for r in rows],
                        "values": [float(r["retail_value"]) for r in rows],
                        "title": "Stock Retail Valuation by Category",
                        "ylabel": "Valuation",
                    },
                }

            if report_type == "Purchase Summaries":
                clauses = ["1=1"]
                params = []
                dc, dp = date_clause("p.purchase_date")
                if dc:
                    clauses.append(dc)
                    params.extend(dp)
                rows = [
                    dict(r)
                    for r in conn.execute(
                        f"""
                        SELECT s.company_name AS supplier,
                               COUNT(p.purchase_id) AS orders_count,
                               SUM(CASE WHEN p.status = 'Received' THEN 1 ELSE 0 END) AS received_count,
                               ROUND(COALESCE(SUM(CASE WHEN p.status = 'Received' THEN p.total_cost ELSE 0 END), 0), 2) AS total_spent
                        FROM purchases p
                        JOIN suppliers s ON s.supplier_id = p.supplier_id
                        WHERE {' AND '.join(clauses)}
                        GROUP BY s.supplier_id
                        ORDER BY total_spent DESC
                        """,
                        params,
                    ).fetchall()
                ]
                return {
                    "columns": [
                        ("supplier", "Supplier"),
                        ("orders_count", "Total Orders"),
                        ("received_count", "Received"),
                        ("total_spent", "Total Spent"),
                    ],
                    "rows": rows,
                    "chart": {
                        "kind": "barh",
                        "labels": [r["supplier"][:20] for r in rows[:10]],
                        "values": [float(r["total_spent"]) for r in rows[:10]],
                        "title": "Purchase Spend by Supplier",
                        "ylabel": "Spend",
                    },
                }

            if report_type == "Low-Stock Report":
                cat_clause = "AND m.category_id = ?" if category_id is not None else ""
                params = [int(category_id)] if category_id is not None else []
                rows = [
                    dict(r)
                    for r in conn.execute(
                        f"""
                        SELECT m.medicine_name, c.category_name, m.current_stock_qty,
                               m.min_stock_level,
                               (m.min_stock_level - m.current_stock_qty) AS deficit,
                               CASE WHEN m.current_stock_qty = 0 THEN 'Out of Stock' ELSE 'Low Stock' END AS alert_status
                        FROM medicines m
                        JOIN categories c ON c.category_id = m.category_id
                        WHERE m.status = 'Active' AND m.current_stock_qty <= m.min_stock_level {cat_clause}
                        ORDER BY m.current_stock_qty ASC, m.medicine_name ASC
                        """,
                        params,
                    ).fetchall()
                ]
                return {
                    "columns": [
                        ("medicine_name", "Medicine"),
                        ("category_name", "Category"),
                        ("current_stock_qty", "Current Qty"),
                        ("min_stock_level", "Min Level"),
                        ("deficit", "Shortfall"),
                        ("alert_status", "Status"),
                    ],
                    "rows": rows,
                    "chart": {
                        "kind": "barh",
                        "labels": [r["medicine_name"][:20] for r in rows[:12]],
                        "values": [int(r["current_stock_qty"]) for r in rows[:12]],
                        "title": "Low & Out-of-Stock Medicines",
                        "ylabel": "Current Stock",
                    },
                }

            if report_type == "Expiry Report":
                cat_clause = "AND m.category_id = ?" if category_id is not None else ""
                params = [today_str, warn_str] + ([int(category_id)] if category_id is not None else [])
                rows = [
                    dict(r)
                    for r in conn.execute(
                        f"""
                        SELECT m.medicine_name, b.batch_number, b.quantity, b.expiry_date,
                               CASE
                                   WHEN b.status = 'Expired' OR date(b.expiry_date) < date(?) THEN 'Expired'
                                   ELSE 'Expiring Soon'
                               END AS expiry_status
                        FROM batches b
                        JOIN medicines m ON m.medicine_id = b.medicine_id
                        WHERE b.quantity > 0
                          AND (b.status = 'Expired' OR date(b.expiry_date) <= date(?))
                          {cat_clause}
                        ORDER BY date(b.expiry_date) ASC
                        """,
                        params,
                    ).fetchall()
                ]
                exp_cnt = sum(1 for r in rows if r["expiry_status"] == "Expired")
                soon_cnt = sum(1 for r in rows if r["expiry_status"] == "Expiring Soon")
                return {
                    "columns": [
                        ("medicine_name", "Medicine"),
                        ("batch_number", "Batch"),
                        ("quantity", "Qty"),
                        ("expiry_date", "Expiry Date"),
                        ("expiry_status", "Status"),
                    ],
                    "rows": rows,
                    "chart": {
                        "kind": "bar",
                        "labels": ["Expired", f"Expiring <= {expiry_warning_days}d"],
                        "values": [exp_cnt, soon_cnt],
                        "title": "Expiry Risk Breakdown (Batches)",
                        "ylabel": "Batch Count",
                    },
                }

            if report_type == "Stock Movement Report":
                clauses = ["1=1"]
                params = []
                dc, dp = date_clause("sm.movement_date")
                if dc:
                    clauses.append(dc)
                    params.extend(dp)
                if category_id is not None:
                    clauses.append("m.category_id = ?")
                    params.append(int(category_id))
                rows = [
                    dict(r)
                    for r in conn.execute(
                        f"""
                        SELECT sm.movement_id, m.medicine_name, sm.movement_type,
                               sm.previous_quantity, sm.quantity_changed, sm.new_quantity,
                               u.username, sm.movement_date
                        FROM stock_movements sm
                        JOIN medicines m ON m.medicine_id = sm.medicine_id
                        JOIN users u ON u.user_id = sm.user_id
                        WHERE {' AND '.join(clauses)}
                        ORDER BY sm.movement_id DESC
                        LIMIT 200
                        """,
                        params,
                    ).fetchall()
                ]
                by_type: dict[str, int] = {}
                for r in rows:
                    by_type[r["movement_type"]] = by_type.get(r["movement_type"], 0) + 1
                return {
                    "columns": [
                        ("movement_id", "ID"),
                        ("medicine_name", "Medicine"),
                        ("movement_type", "Type"),
                        ("previous_quantity", "Prev"),
                        ("quantity_changed", "Delta"),
                        ("new_quantity", "New"),
                        ("username", "User"),
                        ("movement_date", "Date/Time"),
                    ],
                    "rows": rows,
                    "chart": {
                        "kind": "bar",
                        "labels": list(by_type.keys()) or ["None"],
                        "values": list(by_type.values()) or [0],
                        "title": "Stock Movements by Type",
                        "ylabel": "Count",
                    },
                }

            # Sales Performance by User
            clauses = ["s.status = 'Completed'"]
            params = []
            dc, dp = date_clause("s.sale_date")
            if dc:
                clauses.append(dc)
                params.extend(dp)
            rows = [
                dict(r)
                for r in conn.execute(
                    f"""
                    SELECT u.username, u.full_name, r.role_name,
                           COUNT(DISTINCT s.sale_id) AS transactions,
                           COALESCE(SUM(si.quantity_sold), 0) AS units_sold,
                           ROUND(COALESCE(SUM(si.total_value), 0), 2) AS total_sales
                    FROM users u
                    JOIN roles r ON r.role_id = u.role_id
                    LEFT JOIN sales s ON s.sales_user_id = u.user_id AND {' AND '.join(clauses)}
                    LEFT JOIN sale_items si ON si.sale_id = s.sale_id
                    GROUP BY u.user_id
                    ORDER BY total_sales DESC
                    """,
                    params,
                ).fetchall()
            ]
            return {
                "columns": [
                    ("username", "Username"),
                    ("full_name", "Full Name"),
                    ("role_name", "Role"),
                    ("transactions", "Sales Count"),
                    ("units_sold", "Units Sold"),
                    ("total_sales", "Total Value"),
                ],
                "rows": rows,
                "chart": {
                    "kind": "bar",
                    "labels": [r["username"] for r in rows],
                    "values": [float(r["total_sales"]) for r in rows],
                    "title": "Sales Performance by User",
                    "ylabel": "Total Sales",
                },
            }
