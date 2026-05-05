import streamlit as st
import numpy as np
import json, os, io, urllib.parse, hashlib, base64
import requests
from datetime import datetime, timedelta
from filelock import FileLock
import pandas as pd
from io import BytesIO

# Optional imports with graceful fallback
try:
    from PIL import Image, ImageDraw, ImageFont
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

try:
    from streamlit_drawable_canvas import st_canvas
    CANVAS_AVAILABLE = True
except ImportError:
    CANVAS_AVAILABLE = False

import streamlit.components.v1 as components

# ============================================================
# --- 0. SYSTEM CONFIG (only called once) ---
# ============================================================
st.set_page_config(
    page_title="VECTOR MASTER SYSTEM",
    page_icon="⚡",
    layout="wide"
)

# ============================================================
# --- 1. UNIFIED CSS (merged from all 5 apps) ---
# ============================================================
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');
* { font-family: 'Inter', sans-serif; }

:root {
    --bg-gradient: linear-gradient(135deg, #0f111a 0%, #1a1f2e 50%, #16213e 100%);
    --accent: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
}

/* Sidebar */
[data-testid="stSidebar"] {
    background: var(--bg-gradient) !important;
    backdrop-filter: blur(30px);
    border-right: 1px solid rgba(255,255,255,0.1) !important;
}

/* Buttons */
.stButton>button {
    background: var(--accent) !important;
    border-radius: 12px !important;
    font-weight: 600 !important;
    color: white !important;
    border: none !important;
    width: 100%;
    box-shadow: 0 8px 24px rgba(102,126,234,0.3) !important;
    transition: all 0.3s ease !important;
}
.stButton>button:hover {
    transform: translateY(-2px) !important;
    box-shadow: 0 16px 36px rgba(102,126,234,0.5) !important;
}

/* Metrics */
[data-testid="stMetric"] {
    background-color: rgba(255,255,255,0.05);
    padding: 15px !important;
    border-radius: 12px !important;
    border: 2px solid #3b82f6 !important;
}
[data-testid="stMetricLabel"] { font-weight: 700 !important; }
[data-testid="stMetricValue"] { font-weight: 800 !important; color: white !important; }

/* Status badges */
.status-paid { color:#10b981; font-weight:bold; background:rgba(16,185,129,0.1); padding:2px 8px; border-radius:5px; }
.status-pending{ color:#ef4444; font-weight:bold; background:rgba(239,68,68,0.1); padding:2px 8px; border-radius:5px; }

/* Expiry colors */
.exp-red { color:#ff4b4b; font-weight:bold; }
.exp-yellow { color:#ffd700; font-weight:bold; }
.exp-green { color:#00ff00; font-weight:bold; }

/* Utility card */
.utility-card {
    background: rgba(255,255,255,0.03);
    padding: 10px;
    border-radius: 10px;
    border: 1px solid rgba(255,255,255,0.1);
    text-align: center;
}

/* Blaze & Bite theme card */
.metric-card {
    background: #1a1a1a;
    padding: 15px;
    border: 1px solid #333;
    border-left: 5px solid #D32F2F;
    border-radius: 8px;
    margin-bottom: 10px;
}

/* Print box (VECTOR_PRO manifest) */
.print-box {
    background: #111;
    border: 1px dashed #3b82f6;
    padding: 10px;
    font-family: monospace;
    font-size: 0.7rem;
    color: #00ff00;
    border-radius: 6px;
}
</style>
""", unsafe_allow_html=True)

# ============================================================
# --- 2. ANIMATED PARTICLE BACKGROUND ---
# ============================================================
components.html("""
<canvas id="bgCanvas" style="position:fixed;z-index:-1;top:0;left:0;width:100%;height:100%;pointer-events:none;"></canvas>
<script>
const canvas=document.getElementById('bgCanvas'),ctx=canvas.getContext('2d');
canvas.width=window.innerWidth;canvas.height=window.innerHeight;
const particles=[];
for(let i=0;i<80;i++) particles.push({
    x:Math.random()*canvas.width,y:Math.random()*canvas.height,
    vx:(Math.random()-0.5)*0.6,vy:(Math.random()-0.5)*0.6,
    r:Math.random()*2+1,alpha:Math.random()*0.4+0.1
});
function render(){
    ctx.clearRect(0,0,canvas.width,canvas.height);
    particles.forEach(p=>{
        p.x+=p.vx;p.y+=p.vy;
        if(p.x<0||p.x>canvas.width)p.vx*=-1;
        if(p.y<0||p.y>canvas.height)p.vy*=-1;
        ctx.save();ctx.globalAlpha=p.alpha;
        ctx.beginPath();ctx.arc(p.x,p.y,p.r,0,Math.PI*2);
        ctx.fillStyle='#667eea';ctx.fill();ctx.restore();
    });
    requestAnimationFrame(render);
}
render();
</script>
""", height=0)

# ============================================================
# --- 3. UNIFIED FILE PATHS ---
# ============================================================
FILES = {
    # VECTOR_PRO / OMNI personal finance
    "vault": "vault_data.json",
    "finances": "finance_config.json",
    "bill_log": "bill_log.json",
    "mission": "mission_stash.json",
    "history": "cycle_history.json",
    "stash": "stash.json",
    # Enterprise
    "ng_ledger": "/tmp/ng_ledger_v3.json",
    "ng_clients": "/tmp/ng_clients_v3.json",
    # Blaze & Bite
    "blaze": "blaze_bite_core.json",
    # Architect / Sole Trader
    "anomaly": "001_ledger.json",
    "sole_trader": "sole_trader_vault.csv",
    "logo": "business_logo.png",
}

# ============================================================
# --- 4. UNIFIED DATA HELPERS ---
# ============================================================
def load_json(path, default=None):
    if default is None:
        default = {}
    try:
        if os.path.exists(path):
            with open(path, 'r') as f:
                return json.load(f)
    except:
        pass
    return default

def save_json(path, data):
    try:
        dir_ = os.path.dirname(path)
        if dir_:
            os.makedirs(dir_, exist_ok=True)
        with open(path, 'w') as f:
            json.dump(data, f, indent=2)
        return True
    except Exception as e:
        st.error(f"💾 Save failed: {e}")
        return False

def load_json_locked(path, default=None):
    if default is None:
        default = {}
    if os.path.exists(path):
        try:
            with open(path, 'r') as f:
                return json.load(f)
        except:
            return default
    return default

def save_json_locked(path, data):
    with FileLock(path + ".lock"):
        with open(path, 'w') as f:
            json.dump(data, f, indent=2)

# ============================================================
# --- 5. ENTERPRISE ENGINE (NG Vector) ---
# ============================================================
class NGVectorEnterprise:
    def __init__(self):
        self.db_path = FILES["ng_ledger"]
        self.clients_path = FILES["ng_clients"]

    def create_payment_intent(self, amount):
        intent_id = f"pi_{hashlib.md5(str(amount + datetime.now().timestamp()).encode()).hexdigest()[:10]}"
        return {"id": intent_id, "client_secret": f"cs_test_{intent_id}", "amount": int(amount * 100)}

    def blockchain_hash(self, data):
        return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()

    def ai_cashflow_forecast(self, receipts):
        if len(receipts) < 3:
            return "📈 Need 3+ transactions for forecast"
        recent = receipts[:7]
        avg_daily = sum(float(r['amount']) for r in recent) / len(recent)
        forecast = avg_daily * 90
        risk = sum(1 for r in recent if float(r['balance']) > 1000) / len(recent) * 100
        return {
            "90_day_forecast": f"${forecast:,.0f}",
            "risk_score": f"{risk:.1f}%",
            "avg_daily": f"${avg_daily:.0f}",
            "recommendation": "OPTIMAL" if risk < 20 else "MONITOR HIGH BALANCES"
        }

ng = NGVectorEnterprise()

def enterprise_save():
    save_json(ng.db_path, st.session_state.receipts)
    save_json(ng.clients_path, st.session_state.clients)

# ============================================================
# --- 6. ARCHITECT LEDGER ENGINE ---
# ============================================================
class AnomalyLedger:
    def __init__(self, filename=FILES["anomaly"]):
        self.filename = filename
        self.data = load_json(filename, {
            "identity": "Nicholas", "frequency": "001",
            "balance": 0.0, "salary": 0.0,
            "history": [], "tasks": [], "notes": []
        })

    def save(self):
        save_json(self.filename, self.data)

    def process_transaction(self, amount, category, description):
        self.data["balance"] -= amount
        self.data["history"].append({
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "type": "DEBIT", "amount": amount,
            "category": category, "description": description,
            "remaining": self.data["balance"]
        })
        self.save()

    def set_salary(self, amount):
        self.data["salary"] = amount
        self.data["balance"] += amount
        self.data["history"].append({
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "type": "INCOME_CREDIT", "amount": amount,
            "category": "Salary", "description": "Base Salary Input",
            "remaining": self.data["balance"]
        })
        self.save()

    def delete_entry(self, timestamp):
        for i, entry in enumerate(self.data["history"]):
            if entry["timestamp"] == timestamp:
                if entry["type"] == "DEBIT":
                    self.data["balance"] += entry["amount"]
                else:
                    self.data["balance"] -= entry["amount"]
                    self.data["salary"] -= entry["amount"]
                self.data["history"].pop(i)
                self.save()
                return True
        return False

# ============================================================
# --- 7. EXECUTIVE INVOICE GENERATOR ---
# ============================================================
def generate_executive_invoice(receipt, client_info):
    if not PIL_AVAILABLE:
        st.warning("PIL not installed — invoice image unavailable.")
        return None
    img = Image.new('RGB', (1000, 1400), (248, 250, 252))
    d = ImageDraw.Draw(img)
    # Gradient header
    gradient = np.linspace((25, 28, 42), (65, 105, 225), 200).astype(int)
    for i, color in enumerate(gradient):
        d.rectangle([0, i, 1000, i+1], fill=tuple(color))
    try:
        fnt_lg = ImageFont.truetype("arial.ttf", 32)
        fnt_md = ImageFont.truetype("arial.ttf", 18)
        fnt_sm = ImageFont.truetype("arial.ttf", 14)
        fnt_xl = ImageFont.truetype("arial.ttf", 24)
        fnt_xxl= ImageFont.truetype("arial.ttf", 28)
        fnt_22 = ImageFont.truetype("arial.ttf", 22)
        fnt_16 = ImageFont.truetype("arial.ttf", 16)
        fnt_12 = ImageFont.truetype("arial.ttf", 12)
    except:
        fnt_lg = fnt_md = fnt_sm = fnt_xl = fnt_xxl = fnt_22 = fnt_16 = fnt_12 = ImageFont.load_default()

    d.text((70, 60), "⚡ NG VECTOR ENTERPRISE", fill=(255,255,255), font=fnt_lg)
    d.text((70, 110), "EXECUTIVE RECEIPT SYSTEM", fill=(220,220,220), font=fnt_md)
    y = 280
    d.rectangle([70, y-10, 480, y+120], fill=(255,255,255), outline=(200,200,200), width=2)
    d.text((85, y), "CLIENT", fill=(100,100,100), font=fnt_sm)
    d.text((85, y+35), receipt['store'].upper(), fill=(0,0,0), font=fnt_md)
    d.text((85, y+70), client_info.get('address',''),fill=(120,120,120), font=fnt_12)
    d.rectangle([520, y-10, 930, y+120], fill=(255,255,255), outline=(200,200,200), width=2)
    d.text((540, y), "REFERENCE", fill=(100,100,100), font=fnt_sm)
    d.text((540, y+35), f"#{receipt['id']}", fill=(65,105,225), font=fnt_xl)
    d.text((540, y+70), receipt['date'], fill=(0,0,0), font=fnt_16)
    y_t = 450
    d.rectangle([70, y_t, 930, y_t+100], fill=(255,255,255), outline=(220,220,220), width=2)
    d.text((90, y_t+20), f"SERVICE: {receipt['category']}", fill=(0,0,0), font=fnt_16)
    d.text((90, y_t+50), f"NOTES: {receipt['note'][:60]}", fill=(120,120,120), font=fnt_sm)
    d.text((800, y_t+20), f"TOTAL: ${float(receipt['amount']):,.2f}", fill=(40,167,69), font=fnt_22)
    y_f = 650
    d.text((700, y_f), "SUBTOTAL", fill=(150,150,150), font=fnt_sm)
    d.text((900, y_f), f"${float(receipt['amount']):,.2f}", fill=(0,0,0), font=fnt_16)
    d.text((700, y_f+35), "PAID", fill=(150,150,150), font=fnt_sm)
    d.text((900, y_f+35), f"${float(receipt['paid']):,.2f}", fill=(40,167,69), font=fnt_16)
    balance = float(receipt['balance'])
    bal_col = (220,53,69) if balance > 0 else (40,167,69)
    d.rectangle([650, y_f+80, 980, y_f+140], fill=(255,255,255), outline=(0,0,0), width=3)
    d.text((670, y_f+95), "OUTSTANDING BALANCE", fill=(0,0,0), font=fnt_16)
    d.text((900, y_f+95), f"${balance:,.2f}", fill=bal_col, font=fnt_xxl)
    h = ng.blockchain_hash(receipt)
    d.text((70, 1100), f"BLOCKCHAIN ID: {h[:16]}...", fill=(65,105,225), font=fnt_12)
    return img

# ============================================================
# --- 8. EXPIRY COLOR HELPER ---
# ============================================================
def get_expiry_color(date_str, category=""):
    try:
        exp_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        days_left = (exp_date - datetime.now().date()).days
        if category == "SPICES":
            return "exp-red" if days_left <= 14 else "exp-green"
        if days_left <= 30: return "exp-red"
        if days_left <= 150: return "exp-yellow"
        return "exp-green"
    except:
        return "exp-green"

# ============================================================
# --- 9. SOLE TRADER VAULT HELPER ---
# ============================================================
def ensure_sole_trader_vault():
    if not os.path.exists(FILES["sole_trader"]):
        pd.DataFrame(columns=["Timestamp","Category","Item","Amount","Notes"]).to_csv(FILES["sole_trader"], index=False)

# ============================================================
# --- 10. SECURITY GATE ---
# ============================================================
if 'auth' not in st.session_state:
    st.session_state.auth = False

if not st.session_state.auth:
    st.markdown("""
    <div style='text-align:center;padding:3rem;'>
        <div style='font-size:4rem;'>⚡</div>
        <h1 style='color:white;font-size:2.5rem;font-weight:800;letter-spacing:3px;'>VECTOR MASTER SYSTEM</h1>
        <p style='color:rgba(255,255,255,0.6);'>UNIFIED COMMAND PLATFORM</p>
    </div>
    """, unsafe_allow_html=True)
    col_, c, _col = st.columns([1, 1.2, 1])
    with c:
        id_in = st.text_input("IDENTITY", placeholder="vector")
        key_in = st.text_input("ACCESS KEY", placeholder="••••••••", type="password")
        if st.button("⚡ UNLOCK SYSTEM"):
            if id_in.lower() == "vector" and key_in == "Vector_01":
                st.session_state.auth = True
                st.rerun()
            else:
                st.error("❌ ACCESS DENIED")
    st.stop()

# ============================================================
# --- 11. SESSION STATE INIT ---
# ============================================================
if 'enterprise_init' not in st.session_state:
    st.session_state.receipts = load_json(ng.db_path, [])
    st.session_state.clients = load_json(ng.clients_path, {})
    st.session_state.analytics = {}
    st.session_state.enterprise_init = True

if 'engine' not in st.session_state:
    st.session_state.engine = AnomalyLedger()

if 'form_id' not in st.session_state:
    st.session_state.form_id = 0

if 'logo_mem' not in st.session_state:
    if PIL_AVAILABLE and os.path.exists(FILES["logo"]):
        st.session_state.logo_mem = Image.open(FILES["logo"])
    else:
        st.session_state.logo_mem = None

engine = st.session_state.engine
ensure_sole_trader_vault()

# ============================================================
# --- 12. LOAD ALL PERSONAL FINANCE DATA ---
# ============================================================
vault = load_json(FILES["vault"], [])
finances = load_json(FILES["finances"], {
    "salary":3800.0,"ttec":450.0,"wasa":180.0,
    "bmobile":299.0,"internet":350.0,
    "total_historical_spent":0.0,"mission_preset":636.36
})
bill_log = load_json(FILES["bill_log"], {})
m_stash = load_json(FILES["mission"], {"total_saved":0.0,"this_month_committed":False})
stash = load_json(FILES["stash"], {"total":0.0})

# Financial calculations
actual_payments = sum(bill_log.values())
planned_bills = finances['ttec']+finances['wasa']+finances['bmobile']+finances['internet']
bill_variance = actual_payments - planned_bills
mission_val = finances.get('mission_preset', 636.36)
mission_expense = mission_val if m_stash['this_month_committed'] else 0.0
total_out = planned_bills + finances['total_historical_spent'] + bill_variance + mission_expense
surplus = finances['salary'] - total_out

# Blaze & Bite data
blaze_data = load_json(FILES["blaze"], {
    "inventory":{}, "recipes":{},
    "overhead":{"labor":0,"utilities":0,"transport":0},
    "sales":[], "config":{"logo_path":None}
})

# ============================================================
# --- 13. SIDEBAR ---
# ============================================================
with st.sidebar:
    st.markdown("""
    <div style='text-align:center;padding:1.5rem 1rem;background:linear-gradient(145deg,rgba(102,126,234,0.2),rgba(118,75,162,0.2));border-radius:16px;margin:0.5rem 0 1rem;'>
        <div style='font-size:2.5rem;'>⚡</div>
        <h2 style='color:white;font-size:1.4rem;margin:0.3rem 0;font-weight:800;'>VECTOR MASTER</h2>
        <p style='color:rgba(255,255,255,0.7);margin:0;font-size:0.8rem;'>UNIFIED COMMAND SYSTEM</p>
    </div>
    """, unsafe_allow_html=True)

    # --- Module Navigation ---
    module = st.radio("📡 SELECT MODULE", [
        "🛡️ Command Center",
        "⚡ Enterprise Console",
        "🔥 Blaze & Bite POS",
        "🏛️ Architect Ledger",
        "📋 Sole Trader OS"
    ])

    st.markdown("---")

    # --- Shared sidebar tools based on module ---
    if module == "🛡️ Command Center":
        st.markdown("### 🛠️ SYSTEM TOOLS")
        if st.button("🔄 FORCE REFRESH"):
            st.rerun()

        st.markdown("### 📑 MANIFEST PRINTER")
        if vault:
            manifest_text = f"--- VECTOR INVENTORY ---\nDATE: {datetime.now().strftime('%Y-%m-%d')}\n\n"
            for item in vault:
                manifest_text += f"[{item['qty']}x] {item['name']} - ${item['price']}\n"
            manifest_text += f"\nTOTAL SPENT: ${finances['total_historical_spent']:,.2f}"
            st.markdown(f"<div class='print-box'>{manifest_text.replace(chr(10),'<br>')}</div>", unsafe_allow_html=True)
            st.download_button("💾 DOWNLOAD MANIFEST", manifest_text, "inventory.txt")

        st.markdown("---")
        with st.expander("⚙️ MONTHLY CONFIG"):
            finances['salary'] = st.number_input("Salary", value=finances['salary'])
            finances['mission_preset'] = st.number_input("Mission Preset", value=finances.get('mission_preset', 636.36))
            finances['ttec'] = st.number_input("T&TEC", value=finances['ttec'])
            finances['wasa'] = st.number_input("WASA", value=finances['wasa'])
            finances['bmobile'] = st.number_input("BMobile", value=finances['bmobile'])
            finances['internet'] = st.number_input("Internet", value=finances['internet'])
            if st.button("SAVE CONFIG"):
                save_json(FILES["finances"], finances)
                st.rerun()

        if st.button("🔄 NEW MONTH"):
            history = load_json(FILES["history"], [])
            history.append({
                "month": datetime.now().strftime("%B %Y"),
                "spent": finances['total_historical_spent'],
                "bills": bill_log.copy(),
                "mission": m_stash['total_saved']
            })
            save_json(FILES["history"], history)
            m_stash['this_month_committed'] = False
            finances['total_historical_spent'] = 0.0
            save_json(FILES["finances"], finances)
            save_json(FILES["bill_log"], {})
            save_json(FILES["mission"], m_stash)
            st.rerun()

        if st.button("🚨 RESET ALL DATA"):
            for k in ["vault","finances","bill_log","mission","stash","history"]:
                p = FILES[k]
                if os.path.exists(p): os.remove(p)
            st.rerun()

    elif module == "⚡ Enterprise Console":
        st.markdown("""
        <div style='text-align:center;padding:1rem;background:linear-gradient(145deg,rgba(102,126,234,0.2),rgba(118,75,162,0.2));border-radius:12px;margin-bottom:1rem;'>
            <div style='font-size:2rem;'>⚡</div>
            <h3 style='color:white;margin:0.3rem 0;'>NG VECTOR</h3>
            <p style='color:rgba(255,255,255,0.7);margin:0;font-size:0.75rem;'>ENTERPRISE PLATFORM</p>
        </div>
        """, unsafe_allow_html=True)

        with st.expander("👥 MANAGE CLIENTS", expanded=False):
            with st.form("client_form"):
                c1, c2 = st.columns(2)
                with c1: cli_name = st.text_input("🏢 Company")
                with c2: cli_phone = st.text_input("📱 WhatsApp")
                cli_addr = st.text_area("📍 Address")
                if st.form_submit_button("➕ ADD CLIENT", use_container_width=True):
                    st.session_state.clients[cli_name] = {"phone": cli_phone, "address": cli_addr}
                    enterprise_save()
                    st.success("✅ Client added")
                    st.rerun()

        st.markdown("---")
        k1,k2,k3,k4 = st.columns(4)
        k1.metric("💰 REVENUE", f"${sum(float(r['amount']) for r in st.session_state.receipts):,.0f}")
        k2.metric("👥 CLIENTS", len(st.session_state.clients))
        k3.metric("📋 RECEIPTS", len(st.session_state.receipts))
        k4.metric("⚠️ RISKS", sum(1 for r in st.session_state.receipts if float(r['balance']) > 500))

        if st.session_state.receipts:
            analytics = ng.ai_cashflow_forecast(st.session_state.receipts)
            if isinstance(analytics, dict):
                st.markdown("### 🤖 AI FORECAST")
                st.metric("90-Day Projection", analytics['90_day_forecast'])
                st.metric("Portfolio Risk", analytics['risk_score'])
                st.info(analytics['recommendation'])

    elif module == "🏛️ Architect Ledger":
        st.markdown("### ARCHITECT: NICHOLAS")
        st.caption("FREQUENCY: 001")

        with st.expander("INPUT SALARY", expanded=False):
            with st.form("salary_form", clear_on_submit=True):
                sal_amt = st.number_input("Salary Volume", min_value=0.0, step=100.0)
                if st.form_submit_button("Confirm Credit"):
                    engine.set_salary(sal_amt)
                    st.rerun()

        with st.expander("LOG EXPENDITURE", expanded=False):
            with st.form("spend_form", clear_on_submit=True):
                exp_amt = st.number_input("Amount", min_value=0.0, step=10.0)
                exp_cat = st.text_input("Category", value="General")
                exp_desc = st.text_input("Description", value="No descriptor")
                if st.form_submit_button("Execute Debit"):
                    engine.process_transaction(exp_amt, exp_cat, exp_desc)
                    st.rerun()

        if engine.data["history"]:
            with st.expander("DELETE ENTRY", expanded=False):
                ts_list = [e["timestamp"] for e in reversed(engine.data["history"])]
                to_delete = st.selectbox("Select Timestamp", ts_list)
                if st.button("WIPE DATA POINT", type="primary"):
                    if engine.delete_entry(to_delete):
                        st.success("Entry Purged.")
                        st.rerun()

        st.divider()
        if st.button("Clear Finished Tasks"):
            engine.data["tasks"] = [t for t in engine.data["tasks"] if t["status"] == "Active"]
            engine.save()
            st.rerun()

    elif module == "📋 Sole Trader OS":
        st.markdown("### Settings & Security")
        uploaded_logo = st.file_uploader("Upload Business Logo", type=["png","jpg","jpeg"])
        if uploaded_logo and PIL_AVAILABLE:
            st.session_state.logo_mem = Image.open(uploaded_logo)
            st.session_state.logo_mem.save(FILES["logo"])
            st.success("Logo Updated!")
        if st.session_state.logo_mem is not None:
            st.image(st.session_state.logo_mem, use_column_width=True)
        else:
            st.info("No logo uploaded yet.")
        st.markdown("---")
        sole_pwd = st.text_input("Enter Admin Key", type="password")
        if sole_pwd == "6191":
            st.session_state.sole_auth = True
        else:
            st.session_state.sole_auth = False
            if sole_pwd:
                st.error("Access Denied")

    if st.button("🚪 LOGOUT"):
        st.session_state.auth = False
        st.rerun()

# ============================================================
# --- 14. MAIN CONTENT AREA ---
# ============================================================

# ────────────────────────────────────────────────────────────
# MODULE A: COMMAND CENTER (VECTOR OMNI v5.8 + VECTOR_PRO)
# ────────────────────────────────────────────────────────────
if module == "🛡️ Command Center":
    st.markdown("""
    <div style='text-align:center;padding:1.5rem;background:rgba(255,255,255,0.03);border-radius:16px;margin-bottom:1rem;'>
        <h1 style='color:white;font-size:2rem;font-weight:800;letter-spacing:2px;'>🛡️ VECTOR COMMAND CENTER</h1>
    </div>
    """, unsafe_allow_html=True)

    # Top metrics
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("SURPLUS", f"${surplus:,.2f}")
    c2.metric("MISSION", f"${m_stash['total_saved']:,.2f}")
    c3.metric("SPENT", f"${finances['total_historical_spent']:,.2f}")
    c4.metric("STASH", f"${stash['total']:,.2f}")
    st.progress(min(total_out / finances['salary'], 1.0))

    col1, col2 = st.columns(2)
    col1.metric("Planned Bills", f"${planned_bills:,.0f}")
    col2.metric("Actual Paid", f"${actual_payments:,.0f}", f"${bill_variance:,.0f}")

    st.markdown("---")

    # Tabs: Vault | Log Item | Bills | Stash
    t1, t2, t3, t4 = st.tabs(["📦 Vault", "➕ Log Item", "🧾 Bills", "💰 Stash"])

    # --- VAULT TAB ---
    with t1:
        if not vault:
            st.info("Vault is empty. Add items in the Log tab.")
        for i, item in enumerate(vault):
            color_class = get_expiry_color(item.get('expiry','2099-01-01'), item.get('category',''))
            with st.expander(f"{item['name']} | QTY: {item['qty']} | {item.get('category','')}"):
                st.markdown(f"**Category:** {item.get('category','—')}")
                st.markdown(f"**Price:** ${item.get('price',0)}")
                exp_str = item.get('expiry','N/A')
                st.markdown(f"**Expiry:** <span class='{color_class}'>{exp_str}</span>", unsafe_allow_html=True)
                col_a, col_b = st.columns(2)
                if col_a.button("CONSUME", key=f"consume_{i}"):
                    if vault[i]['qty'] > 1:
                        vault[i]['qty'] -= 1
                    else:
                        vault.pop(i)
                    save_json(FILES["vault"], vault)
                    st.rerun()
                if col_b.button("REMOVE", key=f"remove_{i}"):
                    vault.pop(i)
                    save_json(FILES["vault"], vault)
                    st.rerun()

    # --- LOG ITEM TAB ---
    with t2:
        with st.form("add_item", clear_on_submit=True):
            name = st.text_input("Item Name")
            cat = st.selectbox("Category", ["VEGES","LAUNDRY","SOFT DRINKS","DRY GOODS","MEATS","SPICES","MISC","BAKERY"])
            colp, colq = st.columns(2)
            price = colp.number_input("Price", min_value=0.0)
            qty = colq.number_input("Qty", min_value=1, step=1)
            exp = st.date_input("Expiry Date")
            if st.form_submit_button("🔒 LOCK TO VAULT"):
                if name:
                    vault.append({"name": name.upper(), "category": cat, "price": price, "qty": qty, "expiry": str(exp)})
                    finances['total_historical_spent'] += (price * qty)
                    save_json(FILES["vault"], vault)
                    save_json(FILES["finances"], finances)
                    st.rerun()

    # --- BILLS TAB ---
    with t3:
        # Mission section
        if not m_stash['this_month_committed']:
            st.warning(f"🚀 Mission Transfer Ready: ${mission_val:,.2f}")
            if st.button("EXECUTE MISSION TRANSFER"):
                m_stash['total_saved'] += mission_val
                m_stash['this_month_committed'] = True
                save_json(FILES["mission"], m_stash)
                st.rerun()
        else:
            st.success(f"✅ Mission Committed: ${mission_val:,.2f}")

        st.divider()

        # Utility cards
        util_cols = st.columns(4)
        for idx, b in enumerate(["ttec","wasa","bmobile","internet"]):
            with util_cols[idx]:
                paid = bill_log.get(b, 0)
                diff = paid - finances[b]
                icon = "✅" if paid > 0 else "❌"
                cls = "status-paid" if paid > 0 else "status-pending"
                status_txt = "PAID" if paid > 0 else "PENDING"
                var_html = f"<br><span style='font-size:0.8em;color:{'#10b981' if diff>=0 else '#ef4444'}'>Var: ${diff:,.2f}</span>" if paid > 0 else ""
                st.markdown(f"""
                    <div class="utility-card">
                        <div style='font-size:0.9em;font-weight:bold;'>{b.upper()} {icon}</div>
                        <div class='{cls}' style='font-size:0.7em;margin:5px 0;'>{status_txt}</div>
                        <div style='font-size:1.1em;'>${paid:,.2f}</div>
                        {var_html}
                    </div>
                """, unsafe_allow_html=True)

        st.divider()
        sc1, sc2, sc3 = st.columns([2,2,1])
        b_select = sc1.selectbox("Bill", ["ttec","wasa","bmobile","internet"])
        amt_pay = sc2.number_input("Amount Paid", min_value=0.0)
        if sc3.button("SETTLE"):
            bill_log[b_select] = amt_pay
            save_json(FILES["bill_log"], bill_log)
            st.rerun()

    # --- STASH TAB ---
    with t4:
        st.subheader("💰 STASH VAULT")
        st.metric("Current Stash", f"${stash['total']:,.2f}")
        stash_amt = st.number_input("Inject Amount", min_value=0.0)
        if st.button("CONFIRM STASH INJECTION"):
            stash["total"] += stash_amt
            save_json_locked(FILES["stash"], stash)
            st.rerun()

        # Cycle history
        st.divider()
        st.subheader("📅 Cycle History")
        history = load_json(FILES["history"], [])
        if history:
            df_hist = pd.DataFrame(history)
            st.dataframe(df_hist, use_container_width=True)
        else:
            st.info("No history yet. Use 'NEW MONTH' to archive cycles.")


# ────────────────────────────────────────────────────────────
# MODULE B: ENTERPRISE CONSOLE (NG Vector Enterprise v3.0)
# ────────────────────────────────────────────────────────────
elif module == "⚡ Enterprise Console":
    st.markdown("""
    <div style='text-align:center;padding:2rem;background:rgba(255,255,255,0.05);backdrop-filter:blur(20px);border-radius:24px;margin-bottom:1.5rem;'>
        <h1 style='font-size:2.5rem;font-weight:800;background:linear-gradient(135deg,#667eea,#764ba2);-webkit-background-clip:text;-webkit-text-fill-color:transparent;margin:0;'>EXECUTIVE CONSOLE</h1>
        <p style='color:rgba(255,255,255,0.7);margin:0.5rem 0 0;'>Enterprise Receipt Management System</p>
    </div>
    """, unsafe_allow_html=True)

    form_key = f"enterprise_form_{st.session_state.get('form_count', 0)}"
    col_left, col_right = st.columns([1, 1], gap="large")

    with col_left:
        st.markdown("### 🏢 TRANSACTION SETUP")
        store = st.selectbox("Client", options=[""] + list(st.session_state.clients.keys()), key=f"store_{form_key}")
        category = st.selectbox("Type", ["Rent","Utilities","Maintenance","Transport","Security"], key=f"cat_{form_key}")
        amount = st.number_input("💎 Invoice Amount", min_value=0.0, format="%.2f", key=f"amt_{form_key}")
        paid_e = st.number_input("💳 Paid Today", min_value=0.0, format="%.2f", key=f"paid_{form_key}")
        notes_e = st.text_area("📝 Notes", key=f"notes_{form_key}")
        intent = None
        if amount > 0:
            intent = ng.create_payment_intent(amount)
            st.caption(f"🧾 Stripe Intent: `{intent['id']}`")

    with col_right:
        st.markdown("### ✍️ EXECUTIVE SIGNATURE")
        if CANVAS_AVAILABLE:
            canvas = st_canvas(
                fill_color="rgba(0,0,0,0)", stroke_width=5, stroke_color="#000",
                background_color="#f8f9fa", height=250, width=550, key=f"canvas_{form_key}"
            )
        else:
            st.info("streamlit-drawable-canvas not installed. Signature unavailable.")
            canvas = None
        sig_title = st.selectbox("Signatory", ["CEO","CFO","Authorized Officer"], key=f"sig_{form_key}")

    if st.button("⚡ EXECUTE ENTERPRISE TRANSACTION", type="primary", use_container_width=True):
        sig_ok = (canvas is not None and CANVAS_AVAILABLE and np.any(canvas.image_data[:, :, 3] > 0)) or (not CANVAS_AVAILABLE)
        if store and sig_ok and intent:
            receipt = {
                "id": f"NG{len(st.session_state.receipts)+1:04d}",
                "store": store,
                "amount": amount,
                "paid": paid_e,
                "balance": amount - paid_e,
                "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "category": category,
                "note": notes_e,
                "sig": canvas.image_data.tolist() if (canvas and CANVAS_AVAILABLE) else [],
                "sig_title": sig_title,
                "stripe_intent": intent['id'],
                "blockchain_hash": ng.blockchain_hash({"store":store,"amount":amount,"timestamp":datetime.now().isoformat()})
            }
            st.session_state.receipts.insert(0, receipt)
            enterprise_save()
            st.session_state.form_count = st.session_state.get('form_count', 0) + 1
            st.balloons()
            st.success(f"✅ EXECUTED #{receipt['id']} | Hash: {receipt['blockchain_hash'][:12]}...")
            st.rerun()
        else:
            st.warning("Select a client and sign the canvas to proceed.")

    # Enterprise Ledger
    st.markdown("---")
    st.markdown("<h2 style='text-align:center;color:white;'>📋 ENTERPRISE LEDGER</h2>", unsafe_allow_html=True)

    if not st.session_state.receipts:
        st.info("No transactions yet. Execute your first transaction above.")

    for receipt in st.session_state.receipts:
        with st.expander(f"⚡ #{receipt['id']} • {receipt['store']} • Balance: ${float(receipt['balance']):,.0f}", expanded=False):
            client_data = st.session_state.clients.get(receipt['store'], {})
            invoice_img = generate_executive_invoice(receipt, client_data)
            if invoice_img:
                st.image(invoice_img, use_column_width=True)

            col1, col2, col3 = st.columns([3, 2, 1])
            if invoice_img:
                buf = BytesIO()
                invoice_img.save(buf, format='PNG')
                col1.download_button(
                    "💾 DOWNLOAD INVOICE", buf.getvalue(),
                    f"NG-ENTERPRISE-{receipt['id']}.png", "image/png",
                    use_container_width=True
                )

            if client_data.get('phone'):
                msg = urllib.parse.quote(
                    f"⚡ ENTERPRISE RECEIPT #{receipt['id']}\n\n"
                    f"🏢 {receipt['store']}\n"
                    f"💰 Balance: ${receipt['balance']}\n"
                    f"🔗 {receipt['blockchain_hash'][:16]}...\n\nDownload attached."
                )
                wa_url = f"https://wa.me/{client_data['phone']}?text={msg}"
                col2.markdown(
                    f'<a href="{wa_url}" target="_blank"><button style="width:100%;background:linear-gradient(135deg,#25D366,#128C7E);color:white;border:none;padding:0.6rem;border-radius:8px;font-weight:600;">📱 WHATSAPP</button></a>',
                    unsafe_allow_html=True
                )

            if col3.button("🗑️ PURGE", key=f"purge_{receipt['id']}"):
                st.session_state.receipts = [r for r in st.session_state.receipts if r['id'] != receipt['id']]
                enterprise_save()
                st.rerun()

    st.markdown("---")
    st.markdown("""
    <div style='text-align:center;padding:1rem;color:rgba(255,255,255,0.5);font-size:0.8rem;'>
        <strong>NG Vector Enterprise v3.0</strong> | Blockchain Secured | Stripe Integrated | AI Analytics
    </div>
    """, unsafe_allow_html=True)


# ────────────────────────────────────────────────────────────
# MODULE C: BLAZE & BITE POS
# ────────────────────────────────────────────────────────────
elif module == "🔥 Blaze & Bite POS":
    st.markdown("""
    <div style='background:#1a1a1a;padding:1.5rem;border-left:5px solid #D32F2F;border-radius:8px;margin-bottom:1rem;'>
        <h1 style='color:#FFD700;font-family:Impact,sans-serif;margin:0;'>🔥 BLAZE & BITE POS</h1>
        <p style='color:#aaa;margin:0;'>Food Business Management System</p>
    </div>
    """, unsafe_allow_html=True)

    blaze_menu = st.radio("📋 Navigate", ["Dashboard","Recipe & Production","Inventory & Costs","Sales & Receipts","Collections Calendar"], horizontal=True)

    if blaze_menu == "Dashboard":
        total_spent = sum(item['price'] for item in blaze_data['inventory'].values()) + sum(blaze_data['overhead'].values())
        total_sales = len(blaze_data['sales'])
        pending = sum(1 for s in blaze_data['sales'] if s.get('status') == 'Pending')
        c1, c2, c3 = st.columns(3)
        c1.metric("Total Expenditure", f"${total_spent:,.2f}")
        c2.metric("Total Sales", total_sales)
        c3.metric("Pending Payments", pending)
        st.info("📈 Stock Prediction: Based on current raw ingredients, production capacity is calculated from recipe vs. inventory data.")

    elif blaze_menu == "Inventory & Costs":
        st.header("Raw Ingredients & Overhead")
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("Ingredients")
            ing_name = st.text_input("Ingredient Name")
            ing_qty = st.number_input("Quantity in Stock", min_value=0.0)
            ing_price = st.number_input("Total Price Paid ($)", min_value=0.0)
            if st.button("Update Inventory"):
                blaze_data["inventory"][ing_name] = {
                    "qty": ing_qty,
                    "price": ing_price,
                    "unit_cost": ing_price / ing_qty if ing_qty > 0 else 0
                }
                save_json(FILES["blaze"], blaze_data)
                st.success(f"{ing_name} updated!")
        with col2:
            st.subheader("Monthly Overhead")
            blaze_data["overhead"]["labor"] = st.number_input("Labor ($)", value=blaze_data["overhead"]["labor"])
            blaze_data["overhead"]["utilities"] = st.number_input("Utilities/Gas ($)", value=blaze_data["overhead"]["utilities"])
            blaze_data["overhead"]["transport"] = st.number_input("Transport ($)", value=blaze_data["overhead"].get("transport", 0))
            if st.button("Save Expenses"):
                save_json(FILES["blaze"], blaze_data)
                st.success("Overhead saved!")
        if blaze_data["inventory"]:
            st.subheader("Current Inventory")
            st.dataframe(pd.DataFrame(blaze_data["inventory"]).T, use_container_width=True)

    elif blaze_menu == "Recipe & Production":
        st.header("Recipe Architect")
        recipe_name = "Blaze and Bite Original"
        if recipe_name not in blaze_data["recipes"]:
            blaze_data["recipes"][recipe_name] = {}
        if blaze_data["inventory"]:
            selected_ing = st.selectbox("Add Ingredient to Recipe", list(blaze_data["inventory"].keys()))
            amt_needed = st.number_input("Amount per Batch", min_value=0.0)
            if st.button("Add to Recipe"):
                blaze_data["recipes"][recipe_name][selected_ing] = amt_needed
                save_json(FILES["blaze"], blaze_data)
                st.success("Ingredient added to recipe!")
            if blaze_data["recipes"][recipe_name]:
                st.table(pd.DataFrame.from_dict(blaze_data["recipes"][recipe_name], orient='index', columns=['Amt per Batch']))
        else:
            st.info("Add ingredients in Inventory & Costs first.")

    elif blaze_menu == "Sales & Receipts":
        st.header("New Sale / Receipt Maker")
        c_name = st.text_input("Customer/Business Name")
        c_phone = st.text_input("Phone Number")
        pay_term = st.selectbox("Terms", ["Cash/Paid","30 Days","60 Days"])
        sale_amt = st.number_input("Sale Amount ($)", min_value=0.0)

        st.subheader("Authorization Signature")
        if CANVAS_AVAILABLE:
            canvas_blaze = st_canvas(
                fill_color="rgba(255,165,0,0.3)", stroke_width=3, stroke_color="#FFD700",
                background_color="#111", height=150, key="canvas_blaze"
            )
        else:
            st.info("Canvas not available.")
            canvas_blaze = None

        if st.button("Finalize Sale & Generate Receipt"):
            days = int(pay_term.split()[0]) if "Days" in pay_term else 0
            due_date = datetime.now() + timedelta(days=days)
            sale = {
                "customer": c_name,
                "phone": c_phone,
                "terms": pay_term,
                "amount": sale_amt,
                "timestamp": datetime.now().isoformat(),
                "due_date": due_date.isoformat(),
                "status": "Paid" if "Paid" in pay_term else "Pending"
            }
            blaze_data["sales"].append(sale)
            save_json(FILES["blaze"], blaze_data)
            st.success(f"Receipt for {c_name} — Due: {due_date.strftime('%Y-%m-%d')}")
            st.balloons()

    elif blaze_menu == "Collections Calendar":
        st.header("Debt Management & Collections")
        if blaze_data["sales"]:
            sales_df = pd.DataFrame(blaze_data["sales"])
            sales_df['due_date'] = pd.to_datetime(sales_df['due_date'])
            pending_df = sales_df[sales_df['status'] == "Pending"]
            if not pending_df.empty:
                st.subheader("Pending Payments")
                st.dataframe(pending_df[['customer','due_date','phone','amount']], use_container_width=True)
                overdue = pending_df[pending_df['due_date'] < datetime.now()]
                if not overdue.empty:
                    st.error(f"⚠️ ATTENTION: {len(overdue)} payment(s) OVERDUE!")
            else:
                st.success("✅ No pending payments!")
            st.subheader("All Sales History")
            st.dataframe(sales_df[['customer','amount','terms','status','due_date']], use_container_width=True)
        else:
            st.info("No sales recorded yet.")


# ────────────────────────────────────────────────────────────
# MODULE D: ARCHITECT LEDGER (Anomaly + Sole Trader merged)
# ────────────────────────────────────────────────────────────
elif module == "🏛️ Architect Ledger":
    st.markdown("""
    <div style='text-align:center;padding:1.5rem;background:rgba(255,255,255,0.03);border-radius:16px;margin-bottom:1rem;'>
        <h1 style='color:white;font-size:2rem;font-weight:800;'>🏛️ ARCHITECT COMMAND CENTER</h1>
        <p style='color:rgba(255,255,255,0.6);'>FREQUENCY: 001 | IDENTITY: NICHOLAS</p>
    </div>
    """, unsafe_allow_html=True)

    arch_tab = st.radio("Navigate", ["Ledger Dashboard","Tasks","Notes","Calculator"], horizontal=True)

    if arch_tab == "Ledger Dashboard":
        balance = engine.data['balance']
        salary = engine.data.get("salary", 0)
        st.metric("LIQUIDITY REMAINING", f"${balance:,.2f}")
        if salary > 0:
            ratio = max(0, min(balance / salary, 1))
            st.progress(ratio)
            st.caption(f"Status: {int(ratio*100)}% of salary remaining")
        st.subheader("SYSTEM HISTORY")
        if engine.data["history"]:
            df = pd.DataFrame(engine.data["history"])
            st.dataframe(df.iloc[::-1], use_container_width=True)
        else:
            st.info("No transactions logged yet.")

    elif arch_tab == "Tasks":
        st.header("Task Manager")
        with st.form("new_task", clear_on_submit=True):
            task_text = st.text_input("Task Name")
            task_level = st.selectbox("Importance", ["Normal","Urgent"])
            if st.form_submit_button("Add Task"):
                engine.data["tasks"].append({
                    "name": task_text, "importance": task_level,
                    "status": "Active", "time": datetime.now().strftime("%Y-%m-%d %H:%M")
                })
                engine.save()
                st.rerun()
        for i, item in enumerate(engine.data["tasks"]):
            if item["status"] == "Active":
                col1, col2 = st.columns([0.8, 0.2])
                col1.write(f"**{item['importance']}**: {item['name']}")
                if col2.button("Done", key=f"btn_{i}"):
                    engine.data["tasks"][i]["status"] = "Finished"
                    engine.save()
                    st.rerun()

    elif arch_tab == "Notes":
        st.header("Note Archive")
        new_note = st.text_area("Write something to save:")
        if st.button("Save Note"):
            engine.data["notes"].append({
                "text": new_note, "date": datetime.now().strftime("%Y-%m-%d %H:%M")
            })
            engine.save()
            st.rerun()
        st.divider()
        for n in reversed(engine.data["notes"]):
            st.info(n["text"])
            st.caption(f"Saved on: {n['date']}")

    elif arch_tab == "Calculator":
        st.header("Basic Math")
        val1 = st.number_input("First Number", value=0.0)
        val2 = st.number_input("Second Number", value=0.0)
        op = st.selectbox("Operation", ["Multiply","Add","Subtract","Divide"])
        if op == "Multiply": result = val1 * val2
        elif op == "Add": result = val1 + val2
        elif op == "Subtract": result = val1 - val2
        elif op == "Divide": result = val1 / val2 if val2 != 0 else 0
        st.subheader(f"Result: {result:,.4f}")


# ────────────────────────────────────────────────────────────
# MODULE E: SOLE TRADER OS
# ────────────────────────────────────────────────────────────
elif module == "📋 Sole Trader OS":
    st.markdown("""
    <div style='text-align:center;padding:1.5rem;background:rgba(255,255,255,0.03);border-radius:16px;margin-bottom:1rem;'>
        <h1 style='color:white;font-size:2rem;font-weight:800;'>🏛️ ARCHITECT SOLE TRADER OS</h1>
        <p style='color:rgba(255,255,255,0.6);'>Secure Entry Portal</p>
    </div>
    """, unsafe_allow_html=True)

    with st.form(key=f"vault_entry_form_{st.session_state.form_id}"):
        col1, col2 = st.columns(2)
        with col1:
            category = st.selectbox("Category", ["Income/Sales","Expense","Inventory/Stock"])
            item_name = st.text_input("Item/Client Name")
        with col2:
            amount_st = st.number_input("Transaction Amount", min_value=0.0, step=0.01, format="%.2f")
            notes_st = st.text_area("Internal Notes")
        submit_button = st.form_submit_button("🔒 Lock Transaction & Flush Memory")

    if submit_button:
        if not item_name or amount_st <= 0:
            st.error("Structural Error: Entry must have a name and a value greater than zero.")
        else:
            new_record = {
                "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "Category": category,
                "Item": item_name,
                "Amount": amount_st,
                "Notes": notes_st
            }
            df_new = pd.DataFrame([new_record])
            df_new.to_csv(FILES["sole_trader"], mode='a', header=False, index=False)
            st.session_state.form_id += 1
            st.success("✅ Data Locked. Memory Purged.")
            st.rerun()

    st.markdown("---")
    sole_auth = st.session_state.get("sole_auth", False)
    if sole_auth:
        st.subheader("📊 Business Intelligence Vault")
        vault_df = pd.read_csv(FILES["sole_trader"])
        if not vault_df.empty:
            income = vault_df[vault_df['Category'] == 'Income/Sales']['Amount'].sum()
            expenses = vault_df[vault_df['Category'] == 'Expense']['Amount'].sum()
            net = income - expenses
            m1, m2, m3 = st.columns(3)
            m1.metric("Total Income", f"${income:,.2f}")
            m2.metric("Total Expenses", f"${expenses:,.2f}")
            m3.metric("Net Position", f"${net:,.2f}", delta=net)
            st.dataframe(vault_df.sort_values(by="Timestamp", ascending=False), use_container_width=True)
            st.download_button(
                "📥 Download Full Ledger",
                vault_df.to_csv(index=False),
                f"Ledger_Export_{datetime.now().strftime('%Y-%m-%d')}.csv",
                "text/csv"
            )
        else:
            st.write("Vault is empty. Add your first record above.")
    else:
        st.info("🔒 Enter your Admin Key (6191) in the sidebar to reveal financial records.")

# ============================================================
# --- FOOTER ---
# ============================================================
st.markdown("---")
st.markdown("""
<div style='text-align:center;padding:1rem;color:rgba(255,255,255,0.4);font-size:0.75rem;'>
    <strong>VECTOR MASTER SYSTEM v1.0</strong> | 
    VECTOR_PRO + NG Enterprise + VECTOR OMNI + Blaze & Bite + Architect OS | 
    Blockchain Secured | AI Analytics | All Rights Reserved
</div>
""", unsafe_allow_html=True)

