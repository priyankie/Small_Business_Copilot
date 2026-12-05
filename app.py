import os, re, hashlib, secrets
from datetime import date, datetime, timedelta
from pathlib import Path

import streamlit as st
import pandas as pd
import plotly.express as px
import mysql.connector
from mysql.connector import Error
from PIL import Image, ImageOps, ImageEnhance

APP_DIR = Path(__file__).parent
UPLOAD_DIR = APP_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

st.set_page_config(page_title="Small Business Copilot", page_icon="🛍️", layout="wide")

# ---------- Database ----------
def db_config():
    return {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", "3306")),
        "user": os.getenv("DB_USER", "root"),
        "password": os.getenv("DB_PASSWORD", ""),
        "database": os.getenv("DB_NAME", "small_business_copilot"),
    }

def get_connection():
    return mysql.connector.connect(**db_config())

def init_db():
    conn = get_connection()
    cur = conn.cursor()
    statements = [
    """CREATE TABLE IF NOT EXISTS users (
        id INT AUTO_INCREMENT PRIMARY KEY, business_name VARCHAR(150) NOT NULL,
        owner_name VARCHAR(120) NOT NULL, email VARCHAR(190) UNIQUE NOT NULL,
        password_hash VARCHAR(255) NOT NULL, role ENUM('admin','owner') DEFAULT 'owner',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS bills (
        id INT AUTO_INCREMENT PRIMARY KEY, user_id INT NOT NULL,
        bill_date DATE NOT NULL, total DECIMAL(12,2) NOT NULL DEFAULT 0,
        image_path VARCHAR(500), notes TEXT, verified TINYINT(1) DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE)""",
    """CREATE TABLE IF NOT EXISTS bill_items (
        id INT AUTO_INCREMENT PRIMARY KEY, bill_id INT NOT NULL,
        product_name VARCHAR(180) NOT NULL, quantity DECIMAL(12,3) NOT NULL DEFAULT 1,
        unit VARCHAR(30) DEFAULT 'pcs', unit_price DECIMAL(12,2) NOT NULL DEFAULT 0,
        amount DECIMAL(12,2) NOT NULL DEFAULT 0,
        FOREIGN KEY(bill_id) REFERENCES bills(id) ON DELETE CASCADE)""",
    """CREATE TABLE IF NOT EXISTS inventory (
        id INT AUTO_INCREMENT PRIMARY KEY, user_id INT NOT NULL,
        product_name VARCHAR(180) NOT NULL, stock_qty DECIMAL(12,3) NOT NULL DEFAULT 0,
        unit VARCHAR(30) DEFAULT 'pcs', reorder_level DECIMAL(12,3) NOT NULL DEFAULT 5,
        UNIQUE KEY unique_user_product(user_id, product_name),
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE)"""
    ]
    for q in statements: cur.execute(q)
    conn.commit()
    cur.close(); conn.close()

def query(sql, params=(), fetch=True):
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute(sql, params)
    result = cur.fetchall() if fetch else None
    if not fetch: conn.commit()
    cur.close(); conn.close()
    return result

def execute(sql, params=()):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(sql, params)
    conn.commit()
    value = cur.lastrowid
    cur.close(); conn.close()
    return value

def pw_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200000).hex()
    return f"{salt}${digest}"

def verify_pw(password, stored):
    try:
        salt, digest = stored.split("$", 1)
        return secrets.compare_digest(pw_hash(password, salt).split("$",1)[1], digest)
    except Exception: return False

# ---------- OCR helpers ----------
def extract_text(image_path):
    try:
        import pytesseract
        # If Tesseract is installed in a non-standard location, set TESSERACT_CMD.
        cmd = os.getenv("TESSERACT_CMD")
        if cmd: pytesseract.pytesseract.tesseract_cmd = cmd
        image = Image.open(image_path).convert("RGB")
        image = ImageOps.grayscale(image)
        image = ImageEnhance.Contrast(image).enhance(2)
        data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
        words, confs = [], []
        for word, conf in zip(data["text"], data["conf"]):
            if word.strip():
                words.append(word.strip())
                try:
                    if float(conf) >= 0: confs.append(float(conf))
                except: pass
        text = " ".join(words)
        confidence = sum(confs)/len(confs) if confs else 0
        return text, confidence
    except Exception as e:
        return "", 0

def parse_suggestions(text):
    # OCR is only a helper. The user must verify every field.
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    suggestions = []
    for line in lines:
        nums = re.findall(r'\d+(?:[.,]\d{1,2})?', line)
        if nums:
            name = re.sub(r'\d+(?:[.,]\d{1,2})?', '', line).strip(" :-|")
            if name and len(name) > 1:
                try:
                    amount = float(nums[-1].replace(",", ""))
                    suggestions.append({"product": name[:80], "qty": 1.0, "unit": "pcs",
                                        "price": amount, "amount": amount})
                except: pass
    return suggestions[:20]

# ---------- Session ----------
if "user" not in st.session_state: st.session_state.user = None
if "draft_items" not in st.session_state: st.session_state.draft_items = []

st.markdown("""
<style>
:root { --primary-color:#13b8a6; }
.block-container {padding-top:1.5rem; padding-bottom:2rem;}
[data-testid="stMetric"] {background:#f3f7fb;padding:15px;border-radius:12px;border:1px solid #e7edf3;}
div.stButton>button[kind="primary"] {background:#12a997;border-color:#12a997;}
.small-muted {color:#718096;font-size:0.88rem;}
</style>
""", unsafe_allow_html=True)

st.sidebar.markdown("# 🛍️ Small Business Copilot")
st.sidebar.caption("From handwritten bills to clearer business decisions")

try:
    init_db()
except Error as e:
    st.error("Cannot connect to MySQL. Start MySQL in XAMPP and check your database settings.")
    st.code(str(e))
    st.info("Open phpMyAdmin, create database `small_business_copilot`, then check the README.")
    st.stop()

def login_screen():
    st.title("Welcome to Small Business Copilot")
    st.write("Digitise bills. Verify records. Understand your business.")
    a,b = st.columns(2)
    with a:
        st.subheader("Login")
        email = st.text_input("Email address", key="login_email")
        password = st.text_input("Password", type="password", key="login_password")
        if st.button("Login", type="primary", use_container_width=True):
            users = query("SELECT * FROM users WHERE email=%s", (email.lower().strip(),))
            if users and verify_pw(password, users[0]["password_hash"]):
                st.session_state.user = users[0]
                st.rerun()
            else: st.error("Incorrect email or password.")
    with b:
        st.subheader("Create owner account")
        business = st.text_input("Business / shop name", key="reg_business")
        owner = st.text_input("Your name", key="reg_owner")
        reg_email = st.text_input("Email", key="reg_email")
        p1 = st.text_input("Password (minimum 8 characters)", type="password", key="reg_p1")
        p2 = st.text_input("Confirm password", type="password", key="reg_p2")
        if st.button("Register business", use_container_width=True):
            if not all([business.strip(), owner.strip(), reg_email.strip(), p1]):
                st.warning("Please complete all fields.")
            elif len(p1) < 8: st.warning("Use a password with at least 8 characters.")
            elif p1 != p2: st.warning("Passwords do not match.")
            else:
                try:
                    execute("INSERT INTO users(business_name,owner_name,email,password_hash) VALUES(%s,%s,%s,%s)",
                            (business.strip(), owner.strip(), reg_email.lower().strip(), pw_hash(p1)))
                    st.success("Account created. You can now log in.")
                except Error as e: st.error("Could not register. This email may already be registered.")

def money(x): return f"₹{float(x or 0):,.2f}"

def get_items(user_id):
    return query("""SELECT bi.*, b.bill_date, b.user_id FROM bill_items bi
                    JOIN bills b ON b.id=bi.bill_id WHERE b.user_id=%s AND b.verified=1""", (user_id,))

def dashboard(user):
    st.title(f"Good to see you, {user['owner_name']} 👋")
    st.caption(f"{user['business_name']} · Business overview")
    bills = query("SELECT * FROM bills WHERE user_id=%s AND verified=1 ORDER BY bill_date DESC", (user["id"],))
    items = get_items(user["id"])
    df = pd.DataFrame(bills)
    itemdf = pd.DataFrame(items)
    today = date.today()
    month_start = today.replace(day=1)
    if not df.empty:
        df["bill_date"] = pd.to_datetime(df["bill_date"])
        month_df = df[df.bill_date >= pd.Timestamp(month_start)]
        revenue = float(month_df.total.sum())
        all_revenue = float(df.total.sum())
    else: revenue = all_revenue = 0
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("This month's sales", money(revenue))
    c2.metric("Total verified bills", len(bills))
    c3.metric("Products recorded", itemdf.product_name.nunique() if not itemdf.empty else 0)
    c4.metric("All-time sales", money(all_revenue))
    st.divider()
    left,right = st.columns([1.5,1])
    with left:
        st.subheader("Sales trend")
        if not df.empty:
            daily = df.groupby(df.bill_date.dt.date).total.sum().reset_index()
            daily.columns=["Date","Sales"]
            st.plotly_chart(px.line(daily,x="Date",y="Sales",markers=True),use_container_width=True)
        else: st.info("Upload and verify your first bill to see sales trends.")
    with right:
        st.subheader("Top products")
        if not itemdf.empty:
            top = itemdf.groupby("product_name").amount.sum().nlargest(7).reset_index()
            top.columns=["Product","Sales"]
            st.plotly_chart(px.bar(top,x="Sales",y="Product",orientation="h"),use_container_width=True)
        else: st.info("Product performance will appear here.")
    st.subheader("Recent verified bills")
    if bills:
        recent = pd.DataFrame(bills)[["id","bill_date","total"]].head(8)
        recent["total"] = recent.total.apply(money)
        st.dataframe(recent, use_container_width=True, hide_index=True)
    else: st.info("No verified bills yet. Start with **Upload & verify bill**.")

def bill_capture(user):
    st.title("📷 Upload & verify a bill")
    st.write("Upload a clear photo or scan. OCR suggestions are editable and must be checked before saving.")
    uploaded = st.file_uploader("Choose bill image", type=["png","jpg","jpeg","webp"])
    if uploaded:
        ext = Path(uploaded.name).suffix.lower()
        path = UPLOAD_DIR / f"user_{user['id']}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}{ext}"
        path.write_bytes(uploaded.getbuffer())
        st.session_state.current_bill_path = str(path)
        st.session_state.current_bill_name = uploaded.name
        st.image(uploaded, caption="Uploaded bill", width=380)
        with st.spinner("Reading text from bill..."):
            text, conf = extract_text(str(path))
        st.session_state.ocr_text = text
        st.session_state.ocr_conf = conf
        if text:
            st.success(f"OCR completed · average word confidence approximately {conf:.0f}%")
            with st.expander("See raw OCR text"):
                st.text(text)
            if st.button("Use OCR suggestions to fill item rows"):
                st.session_state.draft_items = parse_suggestions(text)
                st.rerun()
        else:
            st.warning("OCR did not return readable text. You can still enter the bill details manually. Check the Tesseract setup in README.")
    st.divider()
    st.subheader("Verify bill details")
    bill_date = st.date_input("Bill date", value=date.today())
    notes = st.text_input("Notes (optional)")
    st.caption("Yellow fields are a reminder to verify OCR suggestions. Correct every product, quantity and amount.")
    if not st.session_state.draft_items:
        st.session_state.draft_items = [{"product":"","qty":1.0,"unit":"pcs","price":0.0,"amount":0.0}]
    rows=[]
    for i, item in enumerate(st.session_state.draft_items):
        with st.container(border=True):
            st.markdown(f"**Item {i+1}**")
            c1,c2,c3,c4,c5 = st.columns([2,1,1,1,1])
            name=c1.text_input("Product",value=str(item.get("product","")),key=f"p_{i}")
            qty=c2.number_input("Quantity",min_value=0.0,value=float(item.get("qty",1) or 1),step=1.0,key=f"q_{i}")
            unit=c3.text_input("Unit",value=str(item.get("unit","pcs")),key=f"u_{i}")
            price=c4.number_input("Unit price ₹",min_value=0.0,value=float(item.get("price",0) or 0),step=1.0,key=f"pr_{i}")
            amount=c5.number_input("Line total ₹",min_value=0.0,value=float(item.get("amount",0) or 0),step=1.0,key=f"a_{i}")
            rows.append({"product":name,"qty":qty,"unit":unit,"price":price,"amount":amount})
    col1,col2,col3=st.columns(3)
    if col1.button("➕ Add item"):
        st.session_state.draft_items=rows+[{"product":"","qty":1.0,"unit":"pcs","price":0.0,"amount":0.0}]
        st.rerun()
    if col2.button("Remove last item", disabled=len(rows)<=1):
        st.session_state.draft_items=rows[:-1]
        st.rerun()
    total=sum(r["amount"] for r in rows)
    st.metric("Calculated bill total",money(total))
    if st.button("✅ Verify and save bill",type="primary",use_container_width=True):
        valid=[r for r in rows if r["product"].strip()]
        if not valid: st.error("Add at least one product.")
        elif any(r["qty"]<=0 for r in valid): st.error("Quantity must be greater than zero.")
        else:
            conn=get_connection(); cur=conn.cursor()
            cur.execute("INSERT INTO bills(user_id,bill_date,total,image_path,notes,verified) VALUES(%s,%s,%s,%s,%s,1)",
                        (user["id"],bill_date,total,getattr(st.session_state,"current_bill_path",None),notes))
            bill_id=cur.lastrowid
            for r in valid:
                cur.execute("INSERT INTO bill_items(bill_id,product_name,quantity,unit,unit_price,amount) VALUES(%s,%s,%s,%s,%s,%s)",
                            (bill_id,r["product"].strip(),r["qty"],r["unit"],r["price"],r["amount"]))
            conn.commit();cur.close();conn.close()
            st.session_state.draft_items=[]
            st.session_state.pop("current_bill_path",None)
            st.success(f"Bill #{bill_id} saved as verified.")
            st.rerun()

def records_page(user):
    st.title("📚 Digital bill records")
    bills=query("SELECT * FROM bills WHERE user_id=%s ORDER BY bill_date DESC",(user["id"],))
    if not bills: st.info("No bills saved yet."); return
    df=pd.DataFrame(bills)
    search=st.text_input("Search by bill ID or notes")
    if search:
        df=df[df.id.astype(str).str.contains(search) | df.notes.fillna("").str.contains(search,case=False)]
    st.dataframe(df[["id","bill_date","total","verified","notes"]],use_container_width=True,hide_index=True)
    selected=st.selectbox("View bill items",df.id.tolist())
    items=query("SELECT product_name,quantity,unit,unit_price,amount FROM bill_items WHERE bill_id=%s",(int(selected),))
    st.dataframe(pd.DataFrame(items),use_container_width=True,hide_index=True)
    if st.button("Delete selected bill",type="secondary"):
        execute("DELETE FROM bills WHERE id=%s AND user_id=%s",(int(selected),user["id"]))
        st.success("Bill deleted."); st.rerun()

def analytics_page(user):
    st.title("📊 Sales analytics")
    bills=query("SELECT bill_date,total FROM bills WHERE user_id=%s AND verified=1",(user["id"],))
    items=get_items(user["id"])
    if not bills: st.info("Add verified bills to unlock analytics."); return
    df=pd.DataFrame(bills); df["bill_date"]=pd.to_datetime(df.bill_date)
    itemdf=pd.DataFrame(items)
    period=st.selectbox("Analysis period",["Last 7 days","Last 30 days","Last 90 days","All time"])
    days={"Last 7 days":7,"Last 30 days":30,"Last 90 days":90}.get(period)
    if days: df=df[df.bill_date>=pd.Timestamp(date.today()-timedelta(days=days))]
    c1,c2=st.columns(2)
    c1.metric("Sales in selected period",money(df.total.sum()))
    c2.metric("Number of bills",len(df))
    daily=df.groupby(df.bill_date.dt.date).total.sum().reset_index(); daily.columns=["Date","Sales"]
    st.plotly_chart(px.bar(daily,x="Date",y="Sales",title="Sales by date"),use_container_width=True)
    if not itemdf.empty:
        top=itemdf.groupby("product_name").agg(Quantity=("quantity","sum"),Sales=("amount","sum")).reset_index().sort_values("Sales",ascending=False)
        st.subheader("Product performance")
        st.dataframe(top,use_container_width=True,hide_index=True)
        st.plotly_chart(px.pie(top.head(8),names="product_name",values="Sales",title="Sales share by product"),use_container_width=True)

def inventory_page(user):
    st.title("📦 Inventory management")
    with st.form("inventory_form"):
        a,b,c,d=st.columns(4)
        product=a.text_input("Product name")
        qty=b.number_input("Current stock",min_value=0.0,step=1.0)
        unit=c.text_input("Unit",value="pcs")
        reorder=d.number_input("Reorder level",min_value=0.0,value=5.0,step=1.0)
        save=st.form_submit_button("Save / update stock")
    if save and product.strip():
        conn=get_connection();cur=conn.cursor()
        cur.execute("""INSERT INTO inventory(user_id,product_name,stock_qty,unit,reorder_level)
          VALUES(%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE stock_qty=VALUES(stock_qty),unit=VALUES(unit),reorder_level=VALUES(reorder_level)""",
          (user["id"],product.strip(),qty,unit,reorder))
        conn.commit();cur.close();conn.close();st.success("Inventory updated.")
    rows=query("SELECT * FROM inventory WHERE user_id=%s ORDER BY product_name",(user["id"],))
    if rows:
        df=pd.DataFrame(rows)
        low=df[df.stock_qty<=df.reorder_level]
        if not low.empty:
            st.warning("Low-stock warning: "+", ".join(low.product_name.tolist()))
        st.dataframe(df[["product_name","stock_qty","unit","reorder_level"]],use_container_width=True,hide_index=True)
    else: st.info("Add products and current stock to enable inventory alerts.")

def insights_page(user):
    st.title("💡 Demand insights & recommendations")
    items=get_items(user["id"])
    if not items:
        st.info("Verify sales bills first. Recommendations are based on your recorded sales."); return
    df=pd.DataFrame(items)
    df["bill_date"]=pd.to_datetime(df.bill_date)
    st.subheader("Product demand estimates")
    product=df.groupby("product_name").agg(total_qty=("quantity","sum"),days=("bill_date","nunique")).reset_index()
    product["avg_qty_per_sales_day"]=product.total_qty/product.days.clip(lower=1)
    product["estimated_next_7_days"]=product.avg_qty_per_sales_day*7
    product=product.sort_values("estimated_next_7_days",ascending=False)
    if len(df)<10 or df.bill_date.nunique()<7:
        st.info("Early estimate only: add more verified sales history for more dependable demand estimates.")
    st.dataframe(product.rename(columns={"product_name":"Product","total_qty":"Recorded quantity","days":"Sales days","avg_qty_per_sales_day":"Avg. qty / sales day","estimated_next_7_days":"Estimated next 7 days"}).round(2),use_container_width=True,hide_index=True)
    st.subheader("Personalized suggestions")
    suggestions=[]
    if not product.empty:
        top=product.iloc[0]
        suggestions.append(f"**{top.product_name}** is currently your strongest recorded product by estimated demand. Check its stock before your next purchase.")
    if len(product)>1:
        slow=product.iloc[-1]
        suggestions.append(f"Review the movement of **{slow.product_name}** before replenishing large quantities.")
    inv=query("SELECT * FROM inventory WHERE user_id=%s",(user["id"],))
    low=[x["product_name"] for x in inv if x["stock_qty"]<=x["reorder_level"]]
    if low: suggestions.append("Reorder may be needed for: "+", ".join(low)+".")
    suggestions.append("Compare weekly sales regularly; estimates are decision-support suggestions, not guaranteed outcomes.")
    for s in suggestions: st.markdown("• "+s)

def reports_page(user):
    st.title("📄 Download reports")
    bills=query("SELECT id,bill_date,total,notes FROM bills WHERE user_id=%s AND verified=1 ORDER BY bill_date DESC",(user["id"],))
    if not bills: st.info("No verified records available to export."); return
    df=pd.DataFrame(bills)
    st.dataframe(df,use_container_width=True,hide_index=True)
    st.download_button("⬇️ Download sales report (CSV)",df.to_csv(index=False).encode("utf-8-sig"),
                       file_name="small_business_sales_report.csv",mime="text/csv")
    items=pd.DataFrame(get_items(user["id"]))
    if not items.empty:
        st.download_button("⬇️ Download product details (CSV)",items.to_csv(index=False).encode("utf-8-sig"),
                           file_name="small_business_product_details.csv",mime="text/csv")

def admin_page():
    st.title("🛡️ Admin · Registered businesses")
    users=query("SELECT id,business_name,owner_name,email,role,created_at FROM users ORDER BY created_at DESC")
    st.metric("Registered accounts",len(users))
    if users: st.dataframe(pd.DataFrame(users),use_container_width=True,hide_index=True)
    else: st.info("No registered users.")

user=st.session_state.user
if not user:
    login_screen()
else:
    st.sidebar.success(f"Signed in as {user['owner_name']}")
    if st.sidebar.button("Log out"):
        st.session_state.user=None; st.rerun()
    if user["role"]=="admin":
        page=st.sidebar.radio("Navigation",["Admin overview","Dashboard"])
        if page=="Admin overview": admin_page()
        else: dashboard(user)
    else:
        page=st.sidebar.radio("Navigation",["Dashboard","Upload & verify bill","Digital records","Sales analytics","Inventory","Demand insights","Reports"])
        {"Dashboard":lambda:dashboard(user),"Upload & verify bill":lambda:bill_capture(user),
         "Digital records":lambda:records_page(user),"Sales analytics":lambda:analytics_page(user),
         "Inventory":lambda:inventory_page(user),"Demand insights":lambda:insights_page(user),
         "Reports":lambda:reports_page(user)}[page]()
