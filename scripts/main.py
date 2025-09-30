import os, json
from datetime import datetime
from pathlib import Path
from typing import Callable

import pandas as pd
import mysql.connector
from mysql.connector import Error
import streamlit as st
import plotly.express as px
from groq import Groq
from dotenv import load_dotenv

# Configuration - Update this path as needed
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("MIGRATION_DATA_DIR", BASE_DIR / "data" / "raw")).resolve()

load_dotenv(BASE_DIR / ".env")

class Migration:
    def __init__(self, mysql_config, groq_key=None):
        resolved_groq_key = groq_key or os.getenv("GROQ_API_KEY")
        self.groq_client = Groq(api_key=resolved_groq_key) if resolved_groq_key else None
        self.config = {
            'model': 'llama-3.3-70b-versatile',
            'temperature': 0,
            'max_tokens': 2000
        }
        self.mysql_config = mysql_config
        self.mysql_conn = None
        self.results = {}
        self.data_dir = Path(mysql_config.get("data_dir", DATA_DIR)).expanduser().resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir = Path(mysql_config.get("output_dir", BASE_DIR / "output")).expanduser().resolve()
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.csv_files: list[Path] = []
        self._groq_warning_shown = False

    def check_csv_files(self) -> bool:
        """Check for CSV files in the raw directory"""
        search_path = self.data_dir
        csv_files = sorted(search_path.glob("*.csv"))
        self.csv_files = csv_files
        if not self.csv_files:
            st.warning(f"⚠️ No CSV files found in the '{search_path}' directory.")
            st.info("Please place your CSV files in the directory.")
            return False

        st.header("🔎 Found CSV Files")
        # Display the list of found files
        st.info(
            f"The following **{len(self.csv_files)}** CSV file{'s' if len(self.csv_files) != 1 else ''} "
            f"{'were' if len(self.csv_files) != 1 else 'was'} found:"
        )
        st.code('\n'.join(path.name for path in self.csv_files))
        self.results['csv_files'] = [path.name for path in self.csv_files]
        return True

    def connect_mysql(self):
        """Establish MySQL connection and create database if not exists"""
        host = self.mysql_config.get("host", "localhost")
        user = self.mysql_config.get("user", "root")
        password = self.mysql_config.get("password", "")
        database = self.mysql_config.get("database", "retail_dw")
        port = int(self.mysql_config.get("port", 3306))

        st.info("Connecting to MySQL...")
        try:
            conn = mysql.connector.connect(
                host=host,
                user=user,
                password=password,
                port=port,
                connection_timeout=10,
            )
            if not conn.is_connected():
                raise Error("Connection established but reported as disconnected")

            self.mysql_conn = conn
            cur = self.mysql_conn.cursor()
            try:
                cur.execute(f"CREATE DATABASE IF NOT EXISTS `{database}`")
                cur.execute(f"USE `{database}`")
            finally:
                cur.close()
            st.success(f"✓ Connected to MySQL and using `{database}` via {host}:{port}")
            return True

        except Error as err:
            st.error(f"Failed to connect to MySQL at {host}:{port} — errno={getattr(err, 'errno', '?')}: {err}")
            if self.mysql_conn:
                try:
                    self.mysql_conn.close()
                finally:
                    self.mysql_conn = None
            st.code(repr(err))
            return False

    def prompt_llm(self, system_prompt, user_prompt):
        if not self.groq_client:
            if not self._groq_warning_shown:
                st.info("Groq API key not configured. Set GROQ_API_KEY in your .env file to enable AI-generated outputs.")
                self._groq_warning_shown = True
            return ""
        try:
            resp = self.groq_client.chat.completions.create(
                model=self.config['model'],
                messages=[{"role": "system", "content": system_prompt},
                          {"role": "user", "content": user_prompt}],
                temperature=self.config['temperature'],
                max_tokens=self.config['max_tokens']
            )
            return resp.choices[0].message.content.strip()
        except Exception as e:
            st.error(f"Groq API error: {e}")
            return ""

    def drop_tables_if_exist(self) -> bool:
        if not self.mysql_conn or not self.mysql_conn.is_connected():
            st.warning("MySQL connection not established; cannot drop tables.")
            return False

        cur = self.mysql_conn.cursor()
        success = True
        try:
            cur.execute("SET FOREIGN_KEY_CHECKS = 0")
            for csv_path in self.csv_files:
                table_name = csv_path.stem
                cur.execute(f"DROP TABLE IF EXISTS `{table_name}`")
            self.mysql_conn.commit()
            st.info("Dropped existing tables (if any)")
        except Error as err:
            self.mysql_conn.rollback()
            st.error(f"Failed to drop tables before import: {err}")
            success = False
        finally:
            try:
                cur.execute("SET FOREIGN_KEY_CHECKS = 1")
                self.mysql_conn.commit()
            except Error as restore_err:
                st.warning(f"Unable to re-enable foreign key checks automatically: {restore_err}")
            cur.close()
        return success

    def design_schema(self) -> bool:
        if not self.csv_files:
            st.warning("No CSV files available to design schema.")
            return False

        schema_text = ""
        for csv_path in self.csv_files:
            df = pd.read_csv(csv_path, nrows=5)
            schema_text += f"\nCSV: {csv_path.name}\n"
            schema_text += "\n".join([f"- {c}: {str(df[c].dtype)}" for c in df.columns])+"\n"

        sys_prompt = "Generate MySQL CREATE TABLE scripts with PK/FK. Return only SQL."
        sql = self.prompt_llm(sys_prompt, schema_text)
        if not sql:
            st.warning("Schema generation skipped because no Groq output was available.")
            return False

        self.results['schema_sql'] = sql

        cur = self.mysql_conn.cursor()
        try:
            for stmt in sql.split(";"):
                stmt_clean = stmt.replace("```sql","" ).replace("```","" ).strip()
                if stmt_clean:
                    try:
                        cur.execute(stmt_clean)
                    except Exception as e:
                        st.error(f"Error executing SQL: {stmt_clean}\n{e}")
                        return False
            self.mysql_conn.commit()
            st.success("Schema created")
            return True
        finally:
            cur.close()

    def import_data(self) -> bool:
        if not self.mysql_conn or not self.mysql_conn.is_connected():
            st.warning("MySQL connection not established; cannot import data.")
            return False

        if not self.csv_files:
            st.warning("No CSV files available to import.")
            return False

        cur = self.mysql_conn.cursor()
        import_summary = []
        success = True
        for csv_path in self.csv_files:
            table = csv_path.stem
            df = pd.read_csv(csv_path)
            if table=="CUSTOMERS" and "phone_number" in df.columns:
                df["phone_number"] = df["phone_number"].astype(str)
            df = df.where(pd.notnull(df), None)
            columns = ", ".join(f"`{col.replace('`', '``')}`" for col in df.columns)
            placeholders = ", ".join(["%s"]*len(df.columns))
            data = [tuple(row) for row in df.itertuples(index=False, name=None)]
            if not data:
                st.info(f"No rows to import for {table}")
                import_summary.append({"table": table, "rows_loaded": 0})
                continue
            try:
                cur.executemany(f"INSERT IGNORE INTO `{table}` ({columns}) VALUES ({placeholders})", data)
                self.mysql_conn.commit()
                inserted = len(data)
                st.success(f"Loaded {inserted} rows into {table}")
                import_summary.append({"table": table, "rows_loaded": inserted})
            except Exception as e:
                st.error(f"Failed to load {table}: {e}")
                import_summary.append({"table": table, "rows_loaded": 0, "error": str(e)})
                success = False
        cur.close()
        self.results['import_summary'] = import_summary
        return success

    def validate_data(self) -> bool:
        sys_prompt = """Write SQL to:
            1. Count rows in CUSTOMERS, INVENTORY, SALES
            2. Verify every SALES.customer_id exists in CUSTOMERS
            3. Verify every SALES.product_id exists in INVENTORY
            4. Total of SALES.total_amount"""
        sql = self.prompt_llm(sys_prompt, "Return only SQL")
        self.results['validation_sql'] = sql or ""
        if not sql:
            st.warning("Validation SQL not generated; skipping data validation.")
            return False

        cur = self.mysql_conn.cursor()
        results=[]
        for stmt in self.results['validation_sql'].split(";"):
            stmt_clean=stmt.replace("```sql","").replace("```","").strip()
            if stmt_clean:
                try:
                    cur.execute(stmt_clean)
                    results.append({"query":stmt_clean,"result":cur.fetchall()})
                except Exception as e:
                    results.append({"query":stmt_clean,"error":str(e)})
        self.results['validation_results']=results
        st.subheader("Validation Results")
        st.json(results)
        cur.close()
        return True

    def translate_plsql(self) -> bool:
        path = self.data_dir / "oracle_plsql_procedures.sql"
        if not path.exists():
            st.info("No PL/SQL file found")
            return True
        with open(path) as f: plsql=f.read()
        sys_prompt="Convert Oracle PL/SQL to MySQL stored procedures."
        mysql_code=self.prompt_llm(sys_prompt,plsql)
        self.results['translated_sql']=mysql_code
        st.subheader("Translated PL/SQL")
        st.code(mysql_code, language="sql")
        return bool(mysql_code)

    def generate_bi(self) -> bool:
        sys_prompt="Write MySQL queries: monthly sales trend, top 5 customers, low stock (<100)."
        sql=self.prompt_llm(sys_prompt,"Return only SQL")
        self.results['bi_sql']=sql
        st.subheader("Generated BI Queries")
        st.code(sql, language="sql")
        return bool(sql)

    def export_report(self) -> bool:
        md=f"# Migration Report\n\nRun: {datetime.now()}\n\n"
        for k,v in self.results.items():
            if isinstance(v,str):
                md+=f"## {k}\n\n```sql\n{v}\n```\n\n"
            else:
                md+=f"## {k}\n\n{json.dumps(v,indent=2,default=str)}\n\n"
        outpath = self.output_dir / f"migration_report_{datetime.now().strftime('%Y%m%d_%H%M')}.md"
        try:
            outpath.write_text(md, encoding="utf-8")
        except Exception as exc:
            st.error(f"Failed to write migration report: {exc}")
            return False

        self.results['report_path'] = str(outpath)
        self.results['report_markdown'] = md
        st.success(f"Report saved: {outpath}")
        return True

# ---------------- STREAMLIT APP ----------------
st.set_page_config(page_title="GenAI-Assisted CSV to MySQL Migration", page_icon="🪄", layout="wide")

st.markdown(
    """
    <style>
    .hero {
        background: radial-gradient(circle at top left, #2d7ff9 0%, #8f6be8 45%, #1f1f39 100%);
        padding: 2.5rem 3rem;
        border-radius: 1.25rem;
        color: #ffffff;
        margin-bottom: 1.5rem;
        box-shadow: 0 20px 35px rgba(45, 127, 249, 0.18);
    }
    .hero h1 {
        font-size: 2.35rem;
        font-weight: 700;
        margin-bottom: 0.6rem;
    }
    .hero p {
        font-size: 1.05rem;
        opacity: 0.92;
        margin: 0;
    }
    .section-title {
        margin-top: 1.5rem;
    }
    .stStatus {
        border-radius: 0.85rem;
    }
    .metric-card {
        background: linear-gradient(145deg, #ffffff, #f3f6ff);
        border-radius: 0.75rem;
        padding: 1.25rem;
        border: 1px solid rgba(99, 102, 241, 0.15);
        box-shadow: 0 12px 20px rgba(79, 70, 229, 0.08);
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="hero">
        <h1>GenAI-Assisted CSV ➜ MySQL Migration Studio</h1>
        <p>Auto-design schemas, load data, validate quality, and surface BI queries—without leaving Streamlit.</p>
    </div>
    """,
    unsafe_allow_html=True,
)
st.caption("Bring your flat files to life with an AI-assisted toolkit for modern data teams.")

DEFAULTS = {
    "db_host": "localhost",
    "db_user": "root",
    "db_password": "",
    "db_name": "retail_dw",
    "source_dir": str(DATA_DIR),
    "output_dir": str(BASE_DIR / "output"),
    "drop_existing": True,
    "generate_schema": True,
    "run_validation": True,
    "translate_plsql": True,
    "generate_bi": True,
    "currency_symbol": "$",
}
for state_key, default_value in DEFAULTS.items():
    st.session_state.setdefault(state_key, default_value)

with st.sidebar:
    st.header("Environment")
    groq_env_key = os.getenv("GROQ_API_KEY")
    if groq_env_key:
        st.success("Groq API key detected ✅")
    else:
        st.warning("Set GROQ_API_KEY in your .env file to unlock schema automation.")
    st.markdown("---")
    st.markdown("### Quick tips")
    st.markdown("• Place CSV files inside the configured source folder.")
    st.markdown("• Ensure your MySQL user can CREATE and INSERT.")
    st.markdown("• Customize the report output folder for versioned runs.")

tab1, tab2 = st.tabs(["⚙️ Migration Studio", "📊 Insights Dashboard"])

# ----- TAB 1: Pipeline -----
with tab1:
    st.markdown("### Configure & run")
    st.markdown("Fine-tune your migration in a single place and monitor each stage live.")

    with st.form("migration_form"):
        st.markdown("#### Connection details")
        conn_cols = st.columns(2)
        conn_cols[0].text_input("MySQL Host", key="db_host")
        conn_cols[1].text_input("MySQL User", key="db_user")
        secret_cols = st.columns(2)
        secret_cols[0].text_input("Password", type="password", key="db_password")
        secret_cols[1].text_input("Database", key="db_name")

        path_cols = st.columns(2)
        path_cols[0].text_input("CSV source folder", key="source_dir")
        path_cols[1].text_input("Report output folder", key="output_dir")

        st.markdown("#### Automation options")
        auto_row1 = st.columns(2)
        auto_row1[0].checkbox("Drop existing tables before import", key="drop_existing")
        auto_row1[1].checkbox("Generate schema with Groq", key="generate_schema")
        auto_row2 = st.columns(2)
        auto_row2[0].checkbox("Run validation queries", key="run_validation")
        auto_row2[1].checkbox("Convert PL/SQL scripts", key="translate_plsql")
        auto_row3 = st.columns(2)
        auto_row3[0].checkbox("Generate BI helper queries", key="generate_bi")

        st.markdown("#### Launch")
        st.write("Hit run and follow the live status feed to monitor each stage of the workflow.")
        start_migration = st.form_submit_button("🚀 Run Migration", use_container_width=True)

    if not start_migration:
        st.info("Configure your connection, tweak the automation options, and click **Run Migration** to begin.")

    pipeline_success = False
    optional_messages: list[str] = []

    if start_migration:
        host = st.session_state["db_host"].strip() or "localhost"
        user = st.session_state["db_user"].strip() or "root"
        password = st.session_state["db_password"]
        database = st.session_state["db_name"].strip() or "retail_dw"
        source_dir = st.session_state["source_dir"].strip() or str(DATA_DIR)
        output_dir = st.session_state["output_dir"].strip() or str(BASE_DIR / "output")
        drop_existing = bool(st.session_state["drop_existing"])
        generate_schema = bool(st.session_state["generate_schema"])
        run_validation = bool(st.session_state["run_validation"])
        translate_plsql_opt = bool(st.session_state["translate_plsql"])
        generate_bi_opt = bool(st.session_state["generate_bi"])

        if drop_existing and not generate_schema:
            st.warning("You're dropping tables without regenerating the schema. Ensure it already exists in MySQL before running.")

        pipe = Migration(
            {
                "host": host,
                "user": user,
                "password": password,
                "database": database,
                "data_dir": source_dir,
                "output_dir": output_dir,
            }
        )

        steps: list[tuple[str, Callable[[], bool], bool]] = [
            ("Checking source files", pipe.check_csv_files, False),
            ("Connecting to MySQL", pipe.connect_mysql, False),
        ]
        if drop_existing:
            steps.append(("Dropping existing tables", pipe.drop_tables_if_exist, False))
        if generate_schema:
            steps.append(("Designing database schema", pipe.design_schema, False))
        steps.append(("Importing data", pipe.import_data, False))
        if run_validation:
            steps.append(("Running validation checks", pipe.validate_data, True))
        if translate_plsql_opt:
            steps.append(("Translating PL/SQL", pipe.translate_plsql, True))
        if generate_bi_opt:
            steps.append(("Generating BI queries", pipe.generate_bi, True))
        steps.append(("Exporting migration report", pipe.export_report, False))

        pipeline_success = True
        optional_messages = []
        with st.status("Starting migration pipeline…", expanded=True) as status:
            for label, action, optional in steps:
                status.update(label=f"{label}…", state="running")
                result = action()
                if result:
                    status.write(f"✅ {label} completed")
                    continue
                if optional:
                    note = f"{label} skipped. Check configuration if needed."
                    status.write(f"⚠️ {note}")
                    optional_messages.append(note)
                    continue
                pipeline_success = False
                status.update(label=f"{label} failed", state="error")
                status.write("❌ Pipeline halted. Review the errors above and rerun when ready.")
                break
            else:
                status.update(label="Migration complete!", state="complete")
                status.write("🎉 All required steps finished successfully.")

        if pipe.mysql_conn and pipe.mysql_conn.is_connected():
            pipe.mysql_conn.close()

        if pipeline_success:
            if optional_messages:
                st.warning("\n".join(optional_messages))
            st.success("Migration pipeline finished. Explore the outputs below.")

            summary_tab, schema_tab, validation_tab, bi_tab, plsql_tab, report_tab = st.tabs(
                ["Summary", "Schema SQL", "Validation", "BI Queries", "PL/SQL", "Report"]
            )

            with summary_tab:
                st.markdown("#### Source files")
                files_list = pipe.results.get("csv_files", [])
                if files_list:
                    st.code("\n".join(files_list))
                else:
                    st.info("No CSV files were discovered during the run.")

                import_summary = pipe.results.get("import_summary", [])
                if import_summary:
                    st.markdown("#### Import summary")
                    summary_df = pd.DataFrame(import_summary)
                    st.dataframe(summary_df, hide_index=True, use_container_width=True)
                    totals = st.columns(2)
                    totals[0].metric("Tables processed", len(import_summary))
                    total_rows = sum(item.get("rows_loaded", 0) for item in import_summary)
                    totals[1].metric("Rows loaded", f"{total_rows:,}")
                else:
                    st.info("Import activity has no recorded rows (check the logs above).")

            with schema_tab:
                schema_sql = pipe.results.get("schema_sql")
                if schema_sql:
                    st.code(schema_sql, language="sql")
                else:
                    st.info("Schema generation was skipped or failed.")

            with validation_tab:
                validation_results = pipe.results.get("validation_results")
                if validation_results:
                    for block in validation_results:
                        st.markdown(f"**{block['query']}**")
                        if block.get("result"):
                            st.table(pd.DataFrame(block["result"]))
                        if block.get("error"):
                            st.error(block["error"])
                else:
                    st.info("Validation queries were skipped or produced no output.")

            with bi_tab:
                bi_sql = pipe.results.get("bi_sql")
                if bi_sql:
                    st.code(bi_sql, language="sql")
                else:
                    st.info("No BI helper queries were generated.")

            with plsql_tab:
                translated_sql = pipe.results.get("translated_sql")
                if translated_sql:
                    st.code(translated_sql, language="sql")
                else:
                    st.info("No PL/SQL content was converted (file missing or conversion disabled).")

            with report_tab:
                report_path = pipe.results.get("report_path")
                report_markdown = pipe.results.get("report_markdown", "")
                if report_path:
                    st.success(f"Report saved to `{report_path}`")
                    st.download_button(
                        "Download Migration Report",
                        (report_markdown or "No content").encode("utf-8"),
                        file_name=Path(report_path).name,
                    )
                else:
                    st.info("Report export did not run or failed.")
        else:
            st.error("Migration pipeline stopped early. Resolve the highlighted issues and rerun when ready.")

# ----- TAB 2: Dashboard -----
with tab2:
    st.markdown("### Sales & inventory insights")
    st.markdown("Interact with KPIs, trends, and customer/product rankings powered by your latest import.")

    control_cols = st.columns(3)
    top_n = control_cols[0].slider("Top N records", 5, 20, 10, step=5)
    trend_frequency = control_cols[1].selectbox("Trend frequency", ["Monthly", "Quarterly"], index=0)
    currency_symbol = control_cols[2].text_input("Currency symbol", key="currency_symbol") or "$"

    data_dir = Path(st.session_state.get("source_dir", str(DATA_DIR)))
    customers_path = data_dir / "CUSTOMERS.csv"
    inventory_path = data_dir / "INVENTORY.csv"
    sales_path = data_dir / "SALES.csv"

    if all(p.exists() for p in [customers_path, inventory_path, sales_path]):
        customers = pd.read_csv(customers_path)
        inventory = pd.read_csv(inventory_path)
        sales = pd.read_csv(sales_path)

        if "sale_date" in sales.columns:
            sales["sale_date"] = pd.to_datetime(sales["sale_date"], errors="coerce")
        if "join_date" in customers.columns:
            customers["join_date"] = pd.to_datetime(customers["join_date"], errors="coerce")
        for col in ["total_amount", "quantity"]:
            if col in sales.columns:
                sales[col] = pd.to_numeric(sales[col], errors="coerce").fillna(0)
        for col in ["price_per_unit", "quantity_in_stock"]:
            if col in inventory.columns:
                inventory[col] = pd.to_numeric(inventory[col], errors="coerce").fillna(0)

        kpi_cols = st.columns(4)
        kpi_cols[0].metric("💰 Total Sales", f"{currency_symbol}{sales['total_amount'].sum():,.2f}")
        kpi_cols[1].metric("👥 Customers", int(customers.shape[0]))
        kpi_cols[2].metric("📦 Products", int(inventory.shape[0]))
        kpi_cols[3].metric("🛒 Transactions", int(sales.shape[0]))

        st.markdown("---")
        st.subheader("📈 Sales trend")
        df_trend = sales.dropna(subset=["sale_date"]).copy()
        if not df_trend.empty:
            if trend_frequency == "Monthly":
                df_trend["period"] = df_trend["sale_date"].dt.to_period("M").dt.to_timestamp()
                period_label = "Month"
            else:
                df_trend["period"] = df_trend["sale_date"].dt.to_period("Q").dt.to_timestamp()
                period_label = "Quarter"
            grouped_sales = df_trend.groupby("period")["total_amount"].sum().reset_index()
            trend_fig = px.line(
                grouped_sales,
                x="period",
                y="total_amount",
                title=f"{trend_frequency} Sales Trend",
                markers=True,
                labels={"period": period_label, "total_amount": "Sales Amount"},
            )
            trend_fig.update_layout(yaxis_tickprefix=currency_symbol)
            st.plotly_chart(trend_fig, use_container_width=True)
        else:
            st.info("Sale dates are missing or invalid, so no trend can be plotted.")

        insight_tabs = st.tabs(["Top customers", "Top products", "Inventory alerts"])

        with insight_tabs[0]:
            top_customers = sales.groupby("customer_id")["total_amount"].sum().reset_index()
            top_customers = top_customers.merge(customers, on="customer_id", how="left")
            top_customers = top_customers.sort_values("total_amount", ascending=False).head(top_n)
            if not top_customers.empty:
                fig_customers = px.bar(
                    top_customers,
                    x="customer_name",
                    y="total_amount",
                    title=f"Top {top_n} customers by sales",
                    labels={"customer_name": "Customer", "total_amount": "Sales Amount"},
                    text="total_amount",
                )
                fig_customers.update_traces(texttemplate=f'{currency_symbol}%{{text:,.2f}}', textposition='outside')
                st.plotly_chart(fig_customers, use_container_width=True)
            else:
                st.info("Customer data unavailable for ranking.")

        with insight_tabs[1]:
            top_products = sales.groupby("product_id")["total_amount"].sum().reset_index()
            top_products = top_products.merge(inventory, on="product_id", how="left")
            top_products = top_products.sort_values("total_amount", ascending=False).head(top_n)
            if not top_products.empty:
                fig_products = px.bar(
                    top_products,
                    x="product_name",
                    y="total_amount",
                    title=f"Top {top_n} products by sales",
                    labels={"product_name": "Product", "total_amount": "Sales Amount"},
                    text="total_amount",
                )
                fig_products.update_traces(texttemplate=f'{currency_symbol}%{{text:,.2f}}', textposition='outside')
                st.plotly_chart(fig_products, use_container_width=True)
            else:
                st.info("Product data unavailable for ranking.")

        with insight_tabs[2]:
            st.markdown("#### ⚠️ Low stock (<100 units)")
            if "quantity_in_stock" in inventory.columns:
                low_stock = inventory[inventory["quantity_in_stock"] < 100]
                st.dataframe(low_stock, use_container_width=True)
                st.download_button(
                    "Download low stock CSV",
                    low_stock.to_csv(index=False).encode("utf-8"),
                    file_name="low_stock.csv",
                )
            else:
                st.info("Inventory data missing `quantity_in_stock`. Add the column to enable this view.")

        with st.expander("Preview raw data (first 5 rows)"):
            preview_cols = st.columns(3)
            preview_cols[0].markdown("**Customers**")
            preview_cols[0].dataframe(customers.head(), hide_index=True, use_container_width=True)
            preview_cols[1].markdown("**Inventory**")
            preview_cols[1].dataframe(inventory.head(), hide_index=True, use_container_width=True)
            preview_cols[2].markdown("**Sales**")
            preview_cols[2].dataframe(sales.head(), hide_index=True, use_container_width=True)

    else:
        st.warning(f"⚠️ CSV files not found in data folder '{data_dir}'. Update the source folder and rerun the migration.")