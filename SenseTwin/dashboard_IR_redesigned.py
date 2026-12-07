import os
import json
import math
from datetime import datetime

import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go

try:
    from streamlit_autorefresh import st_autorefresh
except ImportError:
    st_autorefresh = None

# ============================================================
# TOOLBOX DIGITAL TWIN — REDESIGNED WEB DASHBOARD
# Reads the existing backend files. Does not modify the engines.
# ============================================================

st.set_page_config(
    page_title="Toolbox | Digital Twin Command Center",
    page_icon="🛰️",
    layout="wide",
    initial_sidebar_state="expanded",
)

FILES = {
    "current": "current_state.json",
    "trust": "trust_scores.json",
    "correlation": "correlation_state.json",
    "identity": "sensor_identity_profile.json",
    "live": "live_data.csv",
    "events": "event_log.csv",
    "correlation_events": "correlation_events.csv",
}

# --------------------------- VISUAL SYSTEM ---------------------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap');

:root {
  --bg: #080d18;
  --panel: #101a2b;
  --panel2: #121f33;
  --line: rgba(151,177,216,.14);
  --muted: #8ea2bf;
  --text: #eef4ff;
  --cyan: #53d8e8;
  --mint: #69e2b2;
  --amber: #ffbf69;
  --red: #ff7185;
}
html, body, [class*="css"] { font-family: 'Manrope', sans-serif; }
.stApp {
  background:
    radial-gradient(ellipse at 12% 0%, rgba(31,91,132,.24), transparent 32%),
    radial-gradient(ellipse at 90% 8%, rgba(38,91,95,.17), transparent 28%),
    linear-gradient(145deg, #070c16 0%, #0a1220 48%, #08101d 100%);
  color: var(--text);
}
[data-testid="stHeader"] { background: rgba(8,13,24,.75); }
.block-container { padding-top: 1.35rem; padding-bottom: 3rem; max-width: 1500px; }
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #0c1626 0%, #0a1220 100%);
  border-right: 1px solid var(--line);
}
[data-testid="stSidebar"] * { color: #dce8fa; }
[data-testid="stSidebar"] [data-testid="stRadio"] label { padding: .3rem 0; }
h1,h2,h3 { letter-spacing: -.035em; color: #f2f7ff; }
h1 { font-weight: 800 !important; }
p, label, span { color: inherit; }
small, .muted { color: var(--muted) !important; }
div[data-testid="stMetric"] {
  background: linear-gradient(145deg, rgba(20,34,55,.96), rgba(14,25,42,.96));
  border: 1px solid var(--line);
  border-radius: 17px;
  padding: 16px 18px;
  box-shadow: 0 12px 30px rgba(0,0,0,.14);
}
div[data-testid="stMetric"] label { color: #9fb2cd !important; font-size: .76rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; }
div[data-testid="stMetric"] [data-testid="stMetricValue"] { color: #f3f7ff; font-weight: 800; }
div[data-testid="stMetric"] [data-testid="stMetricDelta"] { font-size: .78rem; }
div[data-testid="stPlotlyChart"], div[data-testid="stDataFrame"] {
  background: rgba(16,26,43,.72);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 8px;
}
hr { border-color: var(--line) !important; }
.stButton button, .stDownloadButton button {
  border: 1px solid rgba(83,216,232,.35);
  background: linear-gradient(100deg, rgba(39,128,151,.28), rgba(51,111,124,.16));
  color: #eafaff; border-radius: 11px; font-weight: 700;
}
.stButton button:hover, .stDownloadButton button:hover { border-color: var(--cyan); color: white; }
section[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] { background: #111f32; }
div[data-testid="stAlert"] { border-radius: 13px; }
.hero {
  padding: 26px 28px; border-radius: 22px; margin: 4px 0 20px;
  background:
    radial-gradient(circle at 84% 20%, rgba(83,216,232,.17), transparent 28%),
    linear-gradient(120deg, rgba(20,43,67,.98), rgba(13,29,48,.96));
  border: 1px solid rgba(100,177,207,.22);
  box-shadow: 0 18px 45px rgba(0,0,0,.20);
}
.eyebrow { color: #76d9e5; font: 600 11px 'DM Mono', monospace; letter-spacing: .16em; text-transform: uppercase; }
.hero-title { font-size: clamp(27px, 3.1vw, 42px); line-height: 1.1; font-weight: 800; margin: 8px 0; color: #f4f8ff; }
.hero-sub { color: #a9bdd6; font-size: 14px; max-width: 760px; }
.pill {
  display: inline-block; padding: 6px 10px; border-radius: 999px;
  border: 1px solid rgba(105,226,178,.28); background: rgba(105,226,178,.10);
  color: #8ef0c7; font: 600 11px 'DM Mono', monospace; letter-spacing: .04em;
}
.pill.warn { border-color: rgba(255,191,105,.3); background: rgba(255,191,105,.1); color: #ffd08d; }
.pill.bad { border-color: rgba(255,113,133,.3); background: rgba(255,113,133,.1); color: #ff9cac; }
.section-head { display:flex; align-items:center; justify-content:space-between; margin: 22px 0 12px; }
.section-head h3 { margin:0; font-size:19px; }
.section-kicker { color:#8298b7; font: 11px 'DM Mono', monospace; letter-spacing:.12em; text-transform:uppercase; }
.sensor-card {
  background: linear-gradient(150deg, rgba(20,34,55,.98), rgba(13,24,41,.98));
  border: 1px solid var(--line); border-radius: 17px; padding: 17px 18px;
  min-height: 145px; box-shadow: 0 10px 25px rgba(0,0,0,.12);
}
.sensor-top { display:flex; justify-content:space-between; align-items:center; color:#9fb2cd; font-size:12px; font-weight:700; letter-spacing:.08em; }
.sensor-value { font-size:29px; line-height:1.25; font-weight:800; color:#f1f6ff; margin:13px 0 5px; }
.sensor-foot { color:#8ea2bf; font-size:12px; }
.dot { display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:7px; background:#69e2b2; box-shadow:0 0 12px currentColor; }
.dot.warn { background:#ffbf69; } .dot.bad { background:#ff7185; }
.panel {
  background: linear-gradient(145deg, rgba(17,29,48,.92), rgba(12,22,38,.92));
  border:1px solid var(--line); border-radius:18px; padding:18px 20px; margin-bottom:12px;
}
.panel-title { color:#eaf2ff; font-weight:800; font-size:15px; margin-bottom:5px; }
.panel-note { color:#8ea2bf; font-size:12px; }
.big-state { font-size:23px; font-weight:800; color:#eaf7ff; margin:6px 0; }
.kv { display:flex; justify-content:space-between; gap:12px; padding:9px 0; border-bottom:1px solid rgba(151,177,216,.10); font-size:13px; }
.kv:last-child { border-bottom:0; }
.kv span:first-child { color:#91a6c2; } .kv span:last-child { color:#eaf2ff; font-weight:700; text-align:right; }
.footer { color:#6f84a3; font:11px 'DM Mono',monospace; text-align:center; padding:24px 0 4px; letter-spacing:.04em; }
code { color:#81e4ee !important; }
</style>
""", unsafe_allow_html=True)

# --------------------------- DATA ACCESS ---------------------------
def load_json(path):
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return None

def load_csv(path):
    if not os.path.exists(path):
        return pd.DataFrame()
    try:
        return pd.read_csv(path, on_bad_lines="skip")
    except (pd.errors.EmptyDataError, pd.errors.ParserError, OSError, UnicodeDecodeError):
        return pd.DataFrame()

current = load_json(FILES["current"])
trust = load_json(FILES["trust"])
correlation = load_json(FILES["correlation"])
identity = load_json(FILES["identity"])
live_df = load_csv(FILES["live"])
events_df = load_csv(FILES["events"])
corr_events_df = load_csv(FILES["correlation_events"])

def num(v, default=None):
    try:
        x = float(v)
        return x if math.isfinite(x) else default
    except (TypeError, ValueError):
        return default

def fmt(v, suffix="", digits=1):
    x = num(v)
    return f"{x:.{digits}f}{suffix}" if x is not None else "—"

def sensor_trust(name):
    return (trust or {}).get("sensors", {}).get(name, {})

def score(name):
    return num(sensor_trust(name).get("trust_score"))

def level(v):
    if v is None: return "UNAVAILABLE"
    if v >= 85: return "HIGH"
    if v >= 60: return "MODERATE"
    return "LOW"

def tone(v):
    if v is None: return "warn"
    if v >= 85: return ""
    if v >= 60: return "warn"
    return "bad"

def status_ok(v):
    return isinstance(v, str) and v.lower() == "ok"

def section(title, note=""):
    st.markdown(f'<div class="section-head"><h3>{title}</h3><span class="section-kicker">{note}</span></div>', unsafe_allow_html=True)

def sensor_card(title, value, detail, state="ok"):
    dot_class = "dot" if state == "ok" else ("dot warn" if state == "warn" else "dot bad")
    st.markdown(f"""
    <div class="sensor-card">
      <div class="sensor-top"><span>{title}</span><span><i class="{dot_class}"></i>{state.upper()}</span></div>
      <div class="sensor-value">{value}</div>
      <div class="sensor-foot">{detail}</div>
    </div>""", unsafe_allow_html=True)

def plot_style(fig, height=300):
    fig.update_layout(
        height=height, paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)", font=dict(color="#b8c9df", family="Manrope"),
        margin=dict(l=12,r=12,t=38,b=12),
        legend=dict(orientation="h", y=1.12, x=0),
        xaxis=dict(gridcolor="rgba(151,177,216,.10)", zerolinecolor="rgba(151,177,216,.10)"),
        yaxis=dict(gridcolor="rgba(151,177,216,.10)", zerolinecolor="rgba(151,177,216,.10)"),
        title_font=dict(size=14, color="#edf5ff"),
    )
    return fig

def metric_chart(df, col, title, color="#53d8e8"):
    if df.empty or col not in df.columns:
        st.info("No historical readings are available for this chart yet.")
        return
    data = df.copy()
    if "pc_timestamp" in data.columns:
        data["pc_timestamp"] = pd.to_datetime(data["pc_timestamp"], errors="coerce")
        data = data.dropna(subset=["pc_timestamp"])
        data[col] = pd.to_numeric(data[col], errors="coerce")
        data = data.dropna(subset=[col]).tail(500)
        fig = px.area(data, x="pc_timestamp", y=col, title=title)
        fig.update_traces(line_color=color, fillcolor="rgba(83,216,232,.10)")
        st.plotly_chart(plot_style(fig, 310), use_container_width=True)
    else:
        st.info("The live-data file does not contain timestamps.")

# --------------------------- STATE DERIVATION ---------------------------
current = current if isinstance(current, dict) else {}
twin = current.get("digital_twin", {}) if isinstance(current.get("digital_twin"), dict) else {}
motion = current.get("motion_analysis", {}) if isinstance(current.get("motion_analysis"), dict) else {}
scores = {k: score(k) for k in ("MPU", "HALL", "DHT22", "IR")}
available_scores = [v for v in scores.values() if v is not None]
overall = sum(available_scores) / len(available_scores) if available_scores else None
seq = current.get("seq", "—")
temp = current.get("temperature_c")
humidity = current.get("humidity_pct")
hall_ao, hall_do = current.get("hall_ao"), current.get("hall_do")
ir_value = current.get("ir_value")
ir_state = twin.get("ir_object_state", "OBJECT_DETECTED" if ir_value == 0 else "NO_OBJECT_DETECTED" if ir_value == 1 else "UNKNOWN")
lid = twin.get("lid_state", current.get("lid_state", "UNKNOWN"))
twin_state = twin.get("twin_state", current.get("twin_state", "UNAVAILABLE"))
movement = twin.get("movement_state", current.get("movement_state", "UNKNOWN"))
magnetic = twin.get("magnetic_state", current.get("magnetic_state", "UNKNOWN"))
health = twin.get("sensor_health", current.get("sensor_health", "UNKNOWN"))
corr_state = (correlation or {}).get("correlation_state", "UNAVAILABLE")
corr_conf = num((correlation or {}).get("correlation_confidence"))
generated = current.get("pc_timestamp", "Timestamp unavailable")
try:
    stamp = datetime.fromisoformat(generated)
    age = max(0, (datetime.now() - stamp).total_seconds())
except (TypeError, ValueError):
    age = None
freshness = "LIVE" if age is not None and age <= 10 else "STALE" if age is not None else "UNKNOWN"
fresh_tone = "ok" if freshness == "LIVE" else "warn"

# --------------------------- SIDEBAR ---------------------------
with st.sidebar:
    st.markdown('<div class="eyebrow">TOOLBOX / INTELLIGENCE</div>', unsafe_allow_html=True)
    st.markdown("## 🛰️ Command Center")
    st.caption("Digital Shadow · Digital Twin · Adaptive Trust")
    st.markdown("---")
    page = st.radio(
        "WORKSPACE",
        ["Overview", "Live Sensors", "Digital Twin", "Adaptive Trust",
         "Sensor Identity", "Correlation", "Analytics", "Event Timeline", "Data Health"],
        label_visibility="visible",
    )
    st.markdown("---")
    refresh = st.selectbox("Refresh cadence", [2, 3, 5, 10, 15], index=2, format_func=lambda x: f"{x} seconds")
    if st_autorefresh:
        st_autorefresh(interval=refresh * 1000, key="toolbox_live_refresh")
    else:
        st.warning("Install streamlit-autorefresh for automatic updates.")
    st.markdown(f"""
    <div class="panel">
      <div class="panel-title">DEVICE STATUS</div>
      <div class="big-state">{freshness}</div>
      <div class="panel-note">toolbox_01 · Sequence {seq}</div>
    </div>
    """, unsafe_allow_html=True)
    st.caption("Files are read-only. Backend algorithms are not modified.")

# --------------------------- HEADER ---------------------------
st.markdown(f"""
<div class="hero">
  <div class="eyebrow">PREDICTIVE MONITORING / SENSOR INTELLIGENCE</div>
  <div class="hero-title">Toolbox Digital Twin</div>
  <div class="hero-sub">A live command center for physical-state awareness, sensor trust, identity references and cross-sensor correlation. Built around your existing ESP32 data pipeline.</div>
  <div style="margin-top:17px"><span class="pill">{freshness} FEED</span>&nbsp;&nbsp;<span class="pill">DEVICE · TOOLBOX_01</span>&nbsp;&nbsp;<span class="pill">SEQUENCE · {seq}</span></div>
</div>
""", unsafe_allow_html=True)

if not current:
    st.error("No current_state.json data found. Start the Digital Shadow engine first.")
    st.stop()

# --------------------------- OVERVIEW ---------------------------
if page == "Overview":
    section("System at a glance", "LIVE SNAPSHOT")
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("Overall sensor trust", fmt(overall, "/100"), level(overall))
    c2.metric("Digital Twin state", twin_state)
    c3.metric("Sensor health", health)
    c4.metric("Latest sequence", seq)

    section("Sensor telemetry", "LATEST VALUES")
    cols = st.columns(4)
    sensor_card("MPU6050 · MOTION", fmt(motion.get("motion_magnitude_dps"), " °/s", 2),
                movement, "ok" if status_ok(current.get("mpu_status")) else "bad")
    sensor_card("HALL · MAGNETIC", str(hall_ao) if hall_ao is not None else "—",
                f"Digital output {hall_do} · {magnetic}", "ok" if hall_ao is not None else "bad")
    sensor_card("DHT22 · CLIMATE", fmt(temp, " °C", 1),
                f"Humidity {fmt(humidity, '%', 1)}", "ok" if status_ok(current.get("dht_status")) else "bad")
    sensor_card("IR · LID DETECTION", str(ir_value) if ir_value is not None else "—",
                f"{ir_state} · Lid {lid}", "ok" if status_ok(current.get("ir_status")) else "bad")
    section("Trust profile", "RULE-BASED SCORES")
    trust_cols = st.columns(4)
    for col, name in zip(trust_cols, ("MPU","HALL","DHT22","IR")):
        with col:
            st.metric(name, fmt(scores[name], "/100"), level(scores[name]))
            if scores[name] is not None: st.progress(int(max(0,min(100,scores[name]))))
    left,right = st.columns([1.35,1])
    with left:
        section("Recent sensor activity", "LAST 250 SAMPLES")
        metric_chart(live_df, "motion_magnitude_dps", "Motion magnitude", "#53d8e8")
    with right:
        section("Operational state", "CURRENT")
        st.markdown(f"""
        <div class="panel">
          <div class="kv"><span>Movement</span><span>{movement}</span></div>
          <div class="kv"><span>Magnetic condition</span><span>{magnetic}</span></div>
          <div class="kv"><span>IR object state</span><span>{ir_state}</span></div>
          <div class="kv"><span>Toolbox lid</span><span>{lid}</span></div>
          <div class="kv"><span>Correlation</span><span>{corr_state}</span></div>
          <div class="kv"><span>Feed age</span><span>{fmt(age, ' sec', 1) if age is not None else '—'}</span></div>
        </div>""", unsafe_allow_html=True)
    section("Latest events", "RECENT ACTIVITY")
    if not events_df.empty:
        st.dataframe(events_df.tail(8).iloc[::-1], use_container_width=True, hide_index=True)
    else:
        st.info("No events have been recorded yet.")

# --------------------------- LIVE SENSORS ---------------------------
elif page == "Live Sensors":
    section("Live sensor console", "REAL-TIME TELEMETRY")
    a,b,c,d = st.columns(4)
    a.metric("Temperature", fmt(temp," °C",2))
    b.metric("Humidity", fmt(humidity,"%",2))
    c.metric("Hall analog", hall_ao if hall_ao is not None else "—")
    d.metric("Motion magnitude", fmt(motion.get("motion_magnitude_dps")," °/s",3))
    a,b,c,d = st.columns(4)
    a.metric("Hall digital", hall_do if hall_do is not None else "—")
    b.metric("IR output", ir_value if ir_value is not None else "—")
    c.metric("Object detection", ir_state)
    d.metric("Lid state", lid)
    section("Sensor channels", "COMMUNICATION STATUS")
    rows = [
        ("MPU6050", current.get("mpu_status"), "WHO_AM_I", current.get("mpu_who_am_i")),
        ("Hall", "ok" if hall_ao is not None and hall_do in (0,1) else "invalid", "AO / DO", f"{hall_ao} / {hall_do}"),
        ("DHT22", current.get("dht_status"), "Temperature / humidity", f"{fmt(temp,' °C')} / {fmt(humidity,'%')}"),
        ("IR receiver", current.get("ir_status"), "Binary output", ir_value),
    ]
    st.dataframe(pd.DataFrame(rows, columns=["Sensor","Communication","Additional detail","Current value"]), use_container_width=True, hide_index=True)
    left,right = st.columns(2)
    with left: metric_chart(live_df,"temperature_c","Temperature history","#ffbf69")
    with right: metric_chart(live_df,"humidity_pct","Humidity history","#69e2b2")
    with st.expander("Inspect latest raw sensor packet"):
        st.json(current)

# --------------------------- DIGITAL TWIN ---------------------------
elif page == "Digital Twin":
    section("Physical state model", "EXPECTED VS OBSERVED")
    c1,c2,c3 = st.columns(3)
    c1.metric("Twin state", twin_state)
    c2.metric("Movement", movement)
    c3.metric("Magnetic condition", magnetic)
    left,right = st.columns([1.15,1])
    with left:
        st.markdown(f"""
        <div class="panel">
          <div class="eyebrow">DIGITAL TWIN INTERPRETATION</div>
          <div class="big-state">{twin_state}</div>
          <div class="kv"><span>Expected behaviour</span><span>{twin.get('expected_behaviour','—')}</span></div>
          <div class="kv"><span>Observed behaviour</span><span>{twin.get('observed_behaviour','—')}</span></div>
          <div class="kv"><span>Movement</span><span>{movement}</span></div>
          <div class="kv"><span>Magnetic condition</span><span>{magnetic}</span></div>
          <div class="kv"><span>IR object state</span><span>{ir_state}</span></div>
          <div class="kv"><span>Lid state</span><span>{lid}</span></div>
        </div>""", unsafe_allow_html=True)
    with right:
        st.markdown("""
        <div class="panel">
          <div class="panel-title">How to read this model</div>
          <div class="panel-note">The Digital Shadow receives the physical sensor packet. The Twin interprets movement, magnetic behaviour and the IR lid indication into a higher-level operational state.</div>
          <br><div class="kv"><span>MPU</span><span>Movement evidence</span></div>
          <div class="kv"><span>Hall</span><span>Magnetic variation</span></div>
          <div class="kv"><span>IR</span><span>Object / lid indication</span></div>
          <div class="kv"><span>DHT22</span><span>Environmental context</span></div>
        </div>""", unsafe_allow_html=True)
    st.warning("The IR-to-lid mapping depends on physical alignment. The current CLOSED/OPEN interpretation follows the tested binary logic and should be confirmed against the actual lid position.")

# --------------------------- ADAPTIVE TRUST ---------------------------
elif page == "Adaptive Trust":
    section("Adaptive sensor trust", "RULE-BASED RELIABILITY INDICATORS")
    st.caption("Scores represent configured validation checks. They are not probabilities or cryptographic proof of sensor identity.")
    cols = st.columns(4)
    for col,name in zip(cols,("MPU","HALL","DHT22","IR")):
        with col:
            st.metric(name,fmt(scores[name],"/100"),level(scores[name]))
            if scores[name] is not None: st.progress(int(max(0,min(100,scores[name]))))
    for name in ("MPU","HALL","DHT22","IR"):
        result = sensor_trust(name)
        with st.expander(f"{name} · {level(scores[name])} · {fmt(scores[name],'/100')}"):
            factors = result.get("evaluation_factors",{})
            if isinstance(factors,dict):
                factor_rows=[]
                for k,v in factors.items():
                    factor_rows.append({"Evaluation factor":k.replace("_"," ").title(),"Result":json.dumps(v) if isinstance(v,(dict,list)) else v})
                if factor_rows: st.dataframe(pd.DataFrame(factor_rows),use_container_width=True,hide_index=True)
            if result.get("assessment_note"): st.info(result["assessment_note"])
            if result.get("calibration_status"): st.caption(f"IR reference status: {result['calibration_status']}")
    if trust:
        st.markdown("**Trust model limitations**")
        for item in trust.get("trust_model",{}).get("limitations",[]): st.markdown(f"- {item}")

# --------------------------- SENSOR IDENTITY ---------------------------
elif page == "Sensor Identity":
    section("Experimental identity references", "PROFILE DATA")
    if not identity:
        st.warning("sensor_identity_profile.json is not available.")
    else:
        profiles=identity.get("sensors",{})
        st.metric("Experimental records",identity.get("experimental_record_count","—"))
        mpu=profiles.get("MPU",{})
        hall=profiles.get("HALL",{})
        dht=profiles.get("DHT22",{})
        ir=profiles.get("IR",{})
        st.subheader("MPU6050 reference")
        st.caption(f"Reported WHO_AM_I: {mpu.get('reported_who_am_i','—')}")
        baseline=mpu.get("stationary_baseline",{})
        if baseline:
            st.dataframe(pd.DataFrame([{"Measurement":k,"Mean":v.get("mean"),"Std dev":v.get("std_dev"),"Minimum":v.get("minimum"),"Maximum":v.get("maximum")} for k,v in baseline.items() if isinstance(v,dict)]),use_container_width=True,hide_index=True)
        st.subheader("Hall sensor reference")
        href=hall.get("unmanipulated_reference",{})
        hrange=hall.get("overall_analog_response",{})
        x,y,z=st.columns(3)
        x.metric("Reference mean",fmt(href.get("mean"),digits=2))
        y.metric("Observed minimum",fmt(hrange.get("minimum"),digits=0))
        z.metric("Observed maximum",fmt(hrange.get("maximum"),digits=0))
        st.subheader("DHT22 environmental reference")
        x,y=st.columns(2)
        x.metric("Temperature mean",fmt(dht.get("temperature_profile",{}).get("mean")," °C",2))
        y.metric("Humidity mean",fmt(dht.get("humidity_profile",{}).get("mean"),"%",2))
        st.subheader("IR receiver observed reference")
        ir_obs=ir.get("observed_output_distribution",{})
        x,y,z=st.columns(3)
        x.metric("Valid records",ir.get("valid_readings", "—"))
        x.metric("Output 0 count",ir_obs.get("output_0_count","—"))
        y.metric("Output 1 count",ir_obs.get("output_1_count","—"))
        z.metric("Reference status",ir.get("profile_status","OBSERVED DATA"))
        st.warning("The IR reference is an observed live dataset, not a physical calibration or proof of sensor authenticity.")

# --------------------------- CORRELATION ---------------------------
elif page == "Correlation":
    section("Cross-sensor correlation", "MULTI-SENSOR EVIDENCE")
    if not correlation:
        st.warning("correlation_state.json is not available.")
    else:
        a,b,c=st.columns(3)
        a.metric("Correlation state",corr_state)
        b.metric("Correlation confidence",fmt(corr_conf,"%",1))
        b.metric("Source sequence",correlation.get("source_sequence","—"))
        st.markdown(f'<div class="panel"><div class="panel-title">Interpretation</div><div class="panel-note">{correlation.get("interpretation","—")}</div></div>',unsafe_allow_html=True)
        evidence=correlation.get("sensor_evidence",{})
        if evidence:
            rows=[{"Sensor":k,"Valid":v.get("valid"),"Usable":v.get("usable"),"Trust score":v.get("trust_score")} for k,v in evidence.items()]
            st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
        st.caption(correlation.get("security_conclusion",""))
        st.info("Correlation confidence is an algorithmic confidence measure based on the configured evidence. It is not an event probability or proof of security.")

# --------------------------- ANALYTICS ---------------------------
elif page == "Analytics":
    section("Historical analytics", "RECORDED TELEMETRY")
    if live_df.empty:
        st.info("No live_data.csv records are available yet.")
    else:
        df=live_df.copy()
        if "pc_timestamp" in df.columns:
            df["pc_timestamp"]=pd.to_datetime(df["pc_timestamp"],errors="coerce")
            df=df.dropna(subset=["pc_timestamp"])
        st.metric("Recorded samples",len(df))
        numeric=[c for c in ["temperature_c","humidity_pct","hall_ao","motion_magnitude_dps","gyro_x_dps","gyro_y_dps","gyro_z_dps","accel_x_g","accel_y_g","accel_z_g"] if c in df.columns]
        chosen=st.selectbox("Choose a measurement",numeric,index=0 if numeric else None)
        if chosen: metric_chart(df,chosen,f"{chosen.replace('_',' ').title()} over time")
        l,r=st.columns(2)
        with l: metric_chart(df,"hall_ao","Hall analog response","#ffbf69")
        with r: metric_chart(df,"motion_magnitude_dps","Motion magnitude","#69e2b2")
        st.download_button("Export live sensor history",df.to_csv(index=False),file_name="live_sensor_history.csv",mime="text/csv")

# --------------------------- EVENT TIMELINE ---------------------------
elif page == "Event Timeline":
    section("System event timeline", "OBSERVED TRANSITIONS")
    if events_df.empty:
        st.info("No Digital Shadow events recorded.")
    else:
        df=events_df.copy()
        types=sorted(df["event_type"].dropna().unique()) if "event_type" in df.columns else []
        selected=st.multiselect("Filter event types",types,default=types)
        if "event_type" in df.columns: df=df[df["event_type"].isin(selected)]
        st.metric("Total Digital Shadow events",len(events_df))
        st.dataframe(df.iloc[::-1],use_container_width=True,hide_index=True)
        st.download_button("Download event history",events_df.to_csv(index=False),file_name="event_history.csv",mime="text/csv")
    st.divider()
    st.subheader("Correlation events")
    if not corr_events_df.empty:
        st.dataframe(corr_events_df.iloc[::-1],use_container_width=True,hide_index=True)
        st.download_button("Download correlation events",corr_events_df.to_csv(index=False),file_name="correlation_events.csv",mime="text/csv")
    else: st.info("No correlation event records available.")

# --------------------------- DATA HEALTH ---------------------------
elif page == "Data Health":
    section("Pipeline and file health", "READ-ONLY DIAGNOSTICS")
    checks=[
        ("MPU6050",current.get("mpu_status"),current.get("mpu_who_am_i")),
        ("Hall","ok" if hall_ao is not None and hall_do in (0,1) else "invalid",f"{hall_ao} / {hall_do}"),
        ("DHT22",current.get("dht_status"),f"{temp} °C / {humidity}%"),
        ("IR",current.get("ir_status"),ir_value),
    ]
    st.dataframe(pd.DataFrame(checks,columns=["Sensor","Status","Current reading"]),use_container_width=True,hide_index=True)
    st.subheader("Output file availability")
    for key,path in FILES.items():
        exists=os.path.exists(path)
        st.markdown(f'<div class="kv"><span>{key.replace("_"," ").title()}</span><span>{"AVAILABLE" if exists else "MISSING"} · {path}</span></div>',unsafe_allow_html=True)
    st.subheader("Current packet metadata")
    st.json({"device_id":current.get("device_id"),"sequence":seq,"uptime_ms":current.get("uptime_ms"),"timestamp":generated,"feed_age_seconds":age})

st.markdown('<div class="footer">TOOLBOX DIGITAL TWIN · EXPERIMENTAL PROTOTYPE · READ-ONLY MONITORING INTERFACE</div>',unsafe_allow_html=True)
