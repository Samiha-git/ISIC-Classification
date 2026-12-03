"""Visual identity: palette, CSS, KPI card. System fonts only (no external request: local-first)."""
import streamlit as st
import config
from utils.i18n import tr

C = config.COLORS

CSS = """
<style>
:root{--navy:#15365B;--blue:#1769AA;--blue2:#258CCB;--turq:#10B7B0;--turq-l:#E7F7F6;--orange:#F59A23;
--text:#172C4D;--muted:#64748B;--line:#E3EBF4}
html,body,.stApp{font-family:"Segoe UI",Inter,system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif}
.stApp{background:linear-gradient(180deg,#EDF4FB 0%,#F7FAFD 100%);color:var(--text)}
[data-testid=stSidebar],[data-testid=collapsedControl],[data-testid=stSidebarCollapsedControl]{display:none}
[data-testid=stHeader]{background:transparent}
#MainMenu,footer{visibility:hidden}
.block-container{max-width:1500px;padding-top:1rem;padding-bottom:3rem}
h1,h2,h3{color:var(--navy);letter-spacing:-.01em}

/* top bar */
.st-key-topbar{background:#fff;border:1px solid var(--line);border-radius:18px;padding:.55rem 1.1rem;
  box-shadow:0 6px 22px rgba(21,54,91,.07);margin-bottom:1rem}
.brand{display:flex;align-items:center;gap:.85rem}
.logo{width:44px;height:44px;border-radius:13px;background:linear-gradient(135deg,var(--navy),var(--blue2));
  display:grid;place-items:center;font-size:1.35rem;box-shadow:0 6px 14px rgba(23,105,170,.35)}
.brand b{font-size:1.15rem;color:var(--navy);display:block;line-height:1.1}
.brand small{color:var(--muted)}
.chip{display:inline-flex;gap:.35rem;align-items:center;padding:.25rem .75rem;border-radius:999px;margin-right:.4rem;
  background:var(--turq-l);color:#0b7f7a;font-size:.8rem;font-weight:600}
.chip.ver{background:#E8F1FA;color:var(--blue)}
.st-key-topbar [role=radiogroup]{justify-content:flex-end;gap:.3rem}
.st-key-topbar [role=radiogroup] label{background:#EEF3F9;border-radius:999px;padding:.15rem .8rem;border:1px solid var(--line)}
.st-key-topbar [role=radiogroup] label:has(input:checked){background:var(--navy);color:#fff}
.st-key-topbar [role=radiogroup] label:has(input:checked) *{color:#fff!important}
.st-key-topbar [role=radiogroup] label>div:first-child{display:none}

/* hero */
.hero{position:relative;overflow:hidden;border-radius:26px;padding:2.7rem 2.5rem;color:#fff;margin-bottom:1.2rem;
  background:linear-gradient(120deg,#15365B 0%,#1769AA 55%,#258CCB 100%);box-shadow:0 20px 44px rgba(21,54,91,.28)}
.hero:before{content:"";position:absolute;right:-90px;top:-120px;width:380px;height:380px;border-radius:50%;
  background:radial-gradient(circle,rgba(16,183,176,.6),transparent 65%)}
.hero:after{content:"";position:absolute;right:150px;bottom:-140px;width:320px;height:320px;border-radius:50%;
  background:radial-gradient(circle,rgba(245,154,35,.38),transparent 65%)}
.hero>*{position:relative;z-index:2}
.hero h1{font-size:2.5rem;letter-spacing:.05em;margin:0 0 .3rem;color:#fff;font-weight:800}
.hero p{max-width:780px;color:#dcecf9;font-size:1.08rem;margin:.2rem 0 1.1rem}
.pills span{display:inline-block;margin:0 .5rem .4rem 0;padding:.3rem .85rem;border-radius:999px;font-size:.82rem;
  background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.28)}

/* section titles */
.sec{display:flex;align-items:baseline;gap:.8rem;margin:1.5rem 0 .7rem;flex-wrap:wrap}
.sec h2{margin:0;font-size:1.35rem}.sec span{color:var(--muted);font-size:.9rem}

/* module cards (home) : the whole card is the click target */
.mcard{position:relative;min-height:215px;background:#fff;border:1px solid var(--line);border-radius:20px;
  padding:1.1rem;transition:all .22s ease;box-shadow:0 3px 12px rgba(21,54,91,.06)}
.mstep{position:absolute;top:.9rem;right:1rem;font-size:.72rem;font-weight:700;color:var(--blue);
  background:#E8F1FA;border-radius:999px;padding:.1rem .55rem}
.micon{font-size:1.9rem;width:56px;height:56px;border-radius:16px;display:grid;place-items:center;margin-bottom:.8rem;
  background:linear-gradient(135deg,#E7F7F6,#E8F1FA)}
.mtitle{font-weight:700;color:var(--navy);font-size:1rem;line-height:1.2}
.mdesc{color:var(--muted);font-size:.84rem;margin:.4rem 0 .8rem;line-height:1.4}
.mstat{font-size:.74rem;font-weight:600;border-radius:999px;display:inline-block;padding:.15rem .65rem}
.ok{background:#E7F7F6;color:#0b7f7a}.warn{background:#FFF1DC;color:#b36b00}.idle{background:#EEF2F7;color:#64748B}
/* Navigation controls stay real, visible Streamlit buttons. Avoid invisible overlay
   buttons: their hit area depends on Streamlit's internal DOM and can swallow clicks. */
div[class*="st-key-card_"] .stButton>button,
div[class*="st-key-bar_"] .stButton>button{position:static;width:100%;min-height:2.35rem;height:auto;
  opacity:1;cursor:pointer;border-radius:10px;background:#E8F1FA;color:var(--navy);
  border:1px solid #D5E3F1;font-weight:700}
div[class*="st-key-card_"] .stButton>button:hover,
div[class*="st-key-bar_"] .stButton>button:hover{background:var(--navy);color:#fff;border-color:var(--navy)}
div[class*="st-key-card_"]:hover .mcard{transform:translateY(-6px);border-color:var(--turq);
  box-shadow:0 18px 32px rgba(21,54,91,.17)}

/* module bar (open module): the active module expands */
.bitem{display:flex;align-items:center;gap:.65rem;background:#fff;border:1px solid var(--line);border-radius:16px;
  padding:.6rem .85rem;min-height:62px;transition:all .3s ease}
.bitem .bi{font-size:1.3rem}
.bitem b{font-size:.82rem;color:var(--navy);line-height:1.15;display:block}
.bitem small{display:none;color:#dcecf9;font-size:.78rem;line-height:1.3}
.bitem.active{background:linear-gradient(120deg,var(--navy),var(--blue));border-color:transparent;
  box-shadow:0 12px 26px rgba(21,54,91,.3)}
.bitem.active b{color:#fff;font-size:1rem}.bitem.active small{display:block}
div[class*="st-key-bar_"]:hover .bitem:not(.active){border-color:var(--turq);transform:translateY(-2px)}
.st-key-home button{height:62px;border-radius:16px;font-size:1.3rem;background:#fff;border:1px solid var(--line)}
.st-key-home button:hover{border-color:var(--turq)}
.crumb{color:var(--muted);margin:.9rem 0 .3rem;font-size:.9rem}.crumb b{color:var(--navy)}
div[class*="st-key-stage_"]{animation:openstage .45s cubic-bezier(.2,.8,.2,1)}
@keyframes openstage{from{opacity:0;transform:translateY(14px) scale(.985)}to{opacity:1;transform:none}}

/* KPI cards */
.card{background:#fff;border:1px solid var(--line);border-left:5px solid var(--turq);border-radius:16px;
  padding:1rem 1.15rem;box-shadow:0 3px 12px rgba(21,54,91,.06)}
.card h3{margin:0;color:var(--navy);font-size:1.9rem}.card span{color:var(--muted);font-size:.85rem}
.empty{color:var(--muted);font-style:italic}

/* widgets */
.stButton>button,.stDownloadButton>button{border-radius:12px;font-weight:600;border:1px solid var(--line)}
.stButton>button[kind=primary]{background:linear-gradient(120deg,var(--turq),#0fa39d);border:none;color:#fff}
.stTabs [data-baseweb=tab-list]{gap:.3rem}
.stTabs [data-baseweb=tab]{border-radius:10px 10px 0 0;font-weight:600}
[data-testid=stMetric]{background:#fff;border:1px solid var(--line);border-radius:14px;padding:.8rem 1rem}
[data-testid=stExpander]{background:#fff;border-radius:14px;border:1px solid var(--line)}
[data-testid=stDataFrame]{border-radius:12px;overflow:hidden}
</style>
"""


def css() -> str:
    return CSS


def kpi(col, value, label):
    col.markdown(f"<div class='card'><h3>{value}</h3><span>{tr(label)}</span></div>", unsafe_allow_html=True)
