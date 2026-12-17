# ==============================================================================
#  INFORMASI KEUANGAN KELUARGA  (Streamlit + TiDB Cloud)
# ==============================================================================
import io
import re
import html
import queue
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, date, timedelta, timezone
from xml.sax.saxutils import escape as xesc

import pandas as pd
import pymysql
import streamlit as st
from dateutil.relativedelta import relativedelta

st.set_page_config(page_title="Keuangan Keluarga", page_icon="💰", layout="centered")
ss = st.session_state
E = html.escape


def chart_ink():
    return "#e8edf4" if ss.get("ui_dark") else "#1f2937"

# ==============================================================================
#  KONSTANTA (ubah di sini bila perlu)
# ==============================================================================
USERS = ["Fajar Hotman Manullang", "Wina Reaputri Siahaan", "Kei Elrodo Laguna Manullang"]
ADMIN = "Keluarga"
DEFAULT_OWNER = USERS[0]            # semua data lama otomatis menjadi milik Fajar
SHORT = {u: u.split()[0] for u in USERS}
ALL_VIEW = "Seluruh Keluarga"

QUIZ = {
    ADMIN: {"tanya": "Siapa saja keluargamu?",
            "jawab": ["Fajar, Wina, dan Kei"]},
    USERS[0]: {"tanya": "Siapa Fajar Hotman Manullang?",
               "jawab": ["calon miliarder"]},
    USERS[1]: {"tanya": "Siapa Wina Reaputri Siahaan?",
               "jawab": ["Manusia ciptaan Tuhan"]},
    USERS[2]: {"tanya": "Siapa Kei Elrodo Laguna Manullang?",
               "jawab": ["anak Fajar Hotman Manullang dan Wina Reaputri Siahaan",
                         "anak Fajar Hotman Manullang dan Wina Reputri Siahaan"]},
}

LIST_WALLET = ['Cash', 'Dana', 'Gopay', 'Jago', 'Mandiri', 'OVO', 'ShopeePay']
BANK_WALLETS = ['Jago', 'Mandiri']          # masuk "Tabungan Bank"; sisanya masuk "Cash"
KAT_PENGELUARAN = ['Transportasi & Servis Kendaraan', 'Makanan & Minuman', 'Jajan',
                   'Listrik, Air & Internet', 'Belanja Bulanan', 'Hiburan, Kesehatan & Pendidikan',
                   'Sumbangan & Keagamaan', 'Bulanan Keluarga', 'Minsoc SB2', 'Lain-lain']
KAT_PEMASUKAN = ['Gapok', 'Tukin', 'Uang Makan', 'Kas Minsoc SB2', 'Lainnya']
ALL_KAT = list(dict.fromkeys(KAT_PENGELUARAN + KAT_PEMASUKAN))
JENIS_ASET = ['Emas', 'Deposito', 'Reksadana', 'Saham', 'Koin Crypto', 'Investasi Lainnya']
AKSI_ASET = ['Beli', 'Jual', 'Penyesuaian Nilai']
AKSI_UTANG = ['Pinjam', 'Bayar', 'Utang Lama']
WALLET_OPT = LIST_WALLET + ['-']
BLN = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des']
BRAND_PALETTE = ['#7f1d1d', '#b45309', '#1d4ed8', '#111827', '#92610a', '#1e3a8a']
DARK_PALETTE = ['#f28b8b', '#fbbf24', '#93c5fd', '#c8d3e0', '#f0c35c', '#bfdbfe']
DARK_CSS = """
:root{
  --bg:#101a29; --card:#18263a; --card2:#21344e; --line:#2d405c; --line-soft:#263850;
  --ink:#ffffff; --muted:#c8d3e0; --faint:#8ea0b8;
  --red:#f28b8b; --red-2:#f87171; --red-soft:#33202a;
  --gold:#f0c35c; --gold-2:#fbbf24; --gold-soft:#2e2a18;
  --blue:#93c5fd; --blue-2:#bfdbfe; --blue-soft:#1a2a47;
  --black:#0b0f14;
  --hero:#1a2a47; --hero-ink:#ffffff; --hero-muted:#c8d3e0; --hero-tile:#243654;
}
[data-testid="stAppViewContainer"]{background:var(--bg) !important;}
[data-testid="stMarkdownContainer"]{color:var(--ink) !important;}
[data-testid="stMarkdownContainer"] p{color:inherit;}
[data-testid="stTextInput"] input,[data-testid="stNumberInput"] input,[data-testid="stDateInput"] input,
[data-testid="stSelectbox"] > div > div,[data-testid="stTextArea"] textarea{
  background:var(--card2) !important; color:var(--ink) !important; border-color:var(--line) !important;}
[data-testid="stSelectbox"] [role="listbox"],[data-testid="stSelectbox"] ul{background:var(--card2) !important; color:var(--ink) !important;}
[data-testid="stTextInput"] input::placeholder,[data-testid="stNumberInput"] input::placeholder{color:var(--faint) !important;}
[data-testid="stSelectbox"] *{color:var(--ink) !important;}
[data-testid="stAlert"]{background:var(--card2) !important; color:var(--ink) !important; border:1px solid var(--line) !important;}
.stSuccess,.stError,.stWarning,.stInfo{background:var(--card2) !important; color:var(--ink) !important; border:1px solid var(--line) !important;}
[data-testid="stSpinner"]{color:var(--ink) !important;}
.stTabs [data-baseweb="tab-list"]{background:var(--card); border-radius:12px; padding:3px;}
.stTabs [data-baseweb="tab"]{color:var(--muted) !important;}
.warnbox{background:var(--red-soft) !important; border-color:var(--line) !important; color:#fca5a5 !important;}
[data-testid="stHorizontalBlock"] div.stButton>button{background:var(--card) !important; color:var(--ink) !important;}
[data-testid="stForm"] div[data-testid="stFormSubmitButton"]>button,
[data-testid="stForm"] div.stButton>button{background:var(--red-2) !important; color:#1f0709 !important; border-color:var(--red-2) !important;}
[role="radiogroup"]>label:has(input:checked){background:var(--red-2) !important; color:#1f0709 !important;}
[data-testid="stDownloadButton"]>button{background:var(--card) !important; color:var(--ink) !important; border-color:var(--line) !important;}
.stTabs [data-baseweb="tab"][aria-selected="true"]{color:var(--red-2) !important; font-weight:700;}
[data-testid="stToast"]{background:var(--card) !important; color:var(--ink) !important; border:1px solid var(--line) !important;}
[data-testid="stNumberInput"] button{color:var(--muted) !important;}
[data-testid="stDateInputCalendar"],[data-testid="stCalendar"]{background:var(--card2) !important; color:var(--ink) !important;}
[data-testid="stSelectbox"] li:hover{background:var(--blue-soft) !important;}
hr{border-color:var(--line) !important;}
"""

PAGE = 30                                   # jumlah baris riwayat per halaman (supaya cepat)
WIB = timezone(timedelta(hours=7))


def now_wib():
    return datetime.now(WIB)


def today_wib():
    return now_wib().date()


# ==============================================================================
#  CSS
# ==============================================================================
st.markdown("""
<style>
:root{
  --bg:#ffffff; --card:#ffffff; --card2:#f6f8fa; --line:#e5e7eb; --line-soft:#eef1f4;
  --ink:#0b0f14; --muted:#3f4854; --faint:#6b7280;
  --red:#7f1d1d; --red-2:#991b1b; --red-soft:#f6ecec;
  --gold:#92610a; --gold-2:#a16207; --gold-soft:#f7f1e2;
  --blue:#1d4ed8; --blue-2:#1e3a8a; --blue-soft:#eaf1fd;
  --black:#0b0f14;
  --hero:#ffffff; --hero-ink:#0b0f14; --hero-muted:#3f4854; --hero-tile:#f6f8fa;
}
html, body, [data-testid="stAppViewContainer"], [data-testid="stMainBlockContainer"] {
  font-family: 'Plus Jakarta Sans', 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif;
}
html, body { max-width: 100%; overflow-x: hidden; }
[data-testid="stAppViewContainer"] { background: var(--bg); }
[data-testid="stMarkdownContainer"] { color: var(--ink); }
[data-testid="stMarkdownContainer"] p { color: inherit; }
.stApp a.element-header-anchor, a.element-header-anchor,
[data-testid="stMarkdownContainer"] a.element-header-anchor { display: none !important; }
h1,h2,h3,h4,h5,h6 { pointer-events: none !important; }
[data-testid="stAppDeployButton"], [data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"], footer, header { display: none !important; }
[data-testid="stMainBlockContainer"] { padding: .65rem .7rem 1.8rem !important; }
@media (min-width: 768px) {
  [data-testid="stMainBlockContainer"] { padding: 1.2rem 1.2rem 3rem !important; }
}

/* kolom tetap sebaris, boleh menyusut di HP */
[data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; gap: 6px !important; }
[data-testid="stHorizontalBlock"] > div { min-width: 0 !important; }
div.stButton { display: flex; justify-content: flex-end; }

/* kepala brand */
.brand-head { text-align: center; margin: 2px 0 12px; }
.brand-kicker { font-size: 9px; letter-spacing: .24em; color: var(--red); font-weight: 700; }
.brand-title { font-size: 19px; font-weight: 800; color: var(--ink); margin-top: 3px; letter-spacing: -.01em; }
.brand-sub { font-size: 10.5px; color: var(--muted); margin-top: 2px; }
@media (min-width: 768px) { .brand-title { font-size: 23px; } }

/* tombol dasar */
div.stButton > button, div.stDownloadButton > button,
div[data-testid="stFormSubmitButton"] > button {
  background: var(--card); color: var(--ink); border: 1px solid var(--line); border-radius: 11px;
  font-weight: 600; font-size: 12px; padding: 7px 12px; min-height: 36px;
  box-shadow: none; transition: all .15s ease;
}
div.stButton > button:hover, div.stDownloadButton > button:hover,
div[data-testid="stFormSubmitButton"] > button:hover {
  background: var(--red-soft); border-color: var(--red); color: var(--red);
}
[data-testid="stForm"] div.stButton > button,
[data-testid="stForm"] div[data-testid="stFormSubmitButton"] > button {
  background: var(--red) !important; color: #fff !important; border-color: var(--red) !important;
}
[data-testid="stForm"] div.stButton > button:hover,
[data-testid="stForm"] div[data-testid="stFormSubmitButton"] > button:hover {
  background: var(--red-2) !important; border-color: var(--red-2) !important; color: #fff !important;
}

/* navigasi cepat */
[data-testid="stHorizontalBlock"] div.stButton > button {
  width: 100%; font-size: 11px !important; padding: 8px 4px !important;
  min-height: 38px !important; white-space: normal; line-height: 1.25;
}

/* baris pengguna + tombol tema + keluar */
.user-chip {
  display: inline-flex; align-items: center; gap: 5px; max-width: 100%;
  background: var(--card); border: 1px solid var(--line); border-radius: 999px;
  padding: 5px 13px; font-size: 12px; font-weight: 600; color: var(--ink);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}

/* ===== bento kartu ===== */
.kartu-wrap { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin: 4px 0 10px; }
.kartu {
  background: var(--card); border: 1px solid var(--line); border-radius: 16px;
  padding: 12px; box-shadow: none; text-align: center;
}
.kartu p { margin: 0; }
.kartu-lebar { grid-column: 1 / -1; }
.kartu.hero {
  background: var(--hero) !important; border: 1px solid var(--line) !important;
  color: var(--hero-ink); text-align: left; padding: 16px;
}
.k-judul { font-size: 10px; font-weight: 700; letter-spacing: .06em; color: var(--muted); text-transform: uppercase; }
.hero .k-judul { color: var(--hero-muted); }
.k-nilai { margin-top: 5px; font-size: 17px; font-weight: 800; color: var(--ink); font-variant-numeric: tabular-nums; }
.hero .k-nilai { color: var(--hero-ink); font-size: 23px; }
.k-besar { font-size: inherit; }
.k-foot { margin-top: 5px; font-size: 10px; color: var(--muted); }
.hero .k-foot { color: var(--hero-muted); }
.k-foot b { color: var(--ink); }
.hero .k-foot b { color: var(--hero-ink); }
.mini-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; margin-top: 10px; }
.mini { background: var(--card2); border: 1px solid var(--line-soft); border-radius: 12px; padding: 8px 10px; text-align: left; }
.hero .mini { background: var(--hero-tile); border-color: transparent; }
.mini-l { font-size: 9.5px; color: var(--muted); font-weight: 600; }
.hero .mini-l { color: var(--hero-muted); }
.mini-v { font-size: 12px; font-weight: 700; color: var(--ink); margin-top: 2px; font-variant-numeric: tabular-nums; }
.hero .mini-v { color: var(--hero-ink); }
.tint-red { border-top: 3px solid var(--red); }
.tint-gold { border-top: 3px solid var(--gold-2); }
@media (min-width: 768px) { .hero .k-nilai { font-size: 26px; } .k-nilai { font-size: 19px; } }
@media (max-width: 768px) {
  .kartu { padding: 10px; }
  .k-nilai { font-size: 16px; } .hero .k-nilai { font-size: 21px; }
}

/* ===== baris riwayat ===== */
[class*="st-key-row_"] { margin-bottom: 10px; }
.rowinfo {
  background: var(--card); border: 1px solid var(--line); border-radius: 14px;
  padding: 9px 11px; margin-bottom: 4px; font-size: 12px;
}
.rowtop { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; flex-wrap: wrap; }
.rowtitle { font-weight: 700; color: var(--ink); font-size: 12.5px; }
.rowamt { font-weight: 800; white-space: nowrap; font-size: 12.5px; font-variant-numeric: tabular-nums; }
.rowmeta { color: var(--muted); font-size: 10.5px; margin-top: 3px; overflow-wrap: anywhere; }
.rowid { color: var(--gold-2); font-weight: 700; }
.rmb { color: var(--red); font-size: 9.5px; font-weight: 600; }
[class*="st-key-row_"] div[data-testid="stHorizontalBlock"] { gap: 6px; align-items: center; }
[class*="st-key-row_"] div[data-testid="stHorizontalBlock"] > div:nth-of-type(2),
[class*="st-key-row_"] div[data-testid="stHorizontalBlock"] > div:nth-of-type(3) {
  flex: 0 0 36px !important; width: 36px !important; min-width: 36px !important;
}
[class*="st-key-row_"] div.stButton > button {
  background: var(--card2) !important; border: 1px solid var(--line) !important; color: var(--muted) !important;
  min-width: 36px !important; min-height: 36px !important; width: 36px !important;
  padding: 0 !important; border-radius: 10px !important; font-size: 14px !important; box-shadow: none !important;
}
@media (max-width: 768px) {
  [class*="st-key-row_"] div[data-testid="stHorizontalBlock"] > div:first-child { flex: 1 1 auto; min-width: 0 !important; }
  .rowamt { font-size: 12px; }
}

/* judul section */
.sec-title { color: var(--red); font-weight: 700; font-size: 13.5px; margin: 0 0 8px 0; padding-left: 9px; border-left: 3px solid var(--red); }
.sub-title { color: var(--ink); font-weight: 700; font-size: 11.5px; margin: 9px 0 5px 0; }
.edit-title { color: var(--red); font-weight: 700; font-size: 11.5px; margin: 0 0 8px 0; }

/* formulir & input */
[data-testid="stForm"] { background: var(--card); border: 1px solid var(--line); border-radius: 16px; padding: 12px; box-shadow: none; }
label[data-testid="stWidgetLabel"] p { font-size: 11.5px !important; font-weight: 600 !important; color: var(--muted) !important; }
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input, [data-testid="stDateInput"] input,
[data-testid="stSelectbox"] > div > div, [data-testid="stTextArea"] textarea {
  background: var(--card); border: 1px solid var(--line); border-radius: 10px; color: var(--ink);
}
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input, [data-testid="stDateInput"] input {
  padding: 5px 10px; font-size: 12.5px;
}
[data-testid="stTextInput"] input:focus, [data-testid="stNumberInput"] input:focus,
[data-testid="stDateInput"] input:focus, [data-testid="stSelectbox"] > div > div:focus-within {
  border-color: var(--red); box-shadow: 0 0 0 3px rgba(127,29,29,.08);
}
.stTabs [data-baseweb="tab"] { font-size: 11.5px !important; padding: 7px 10px !important; color: var(--muted); }
[data-testid="stCaptionContainer"] { font-size: 11px !important; color: var(--muted) !important; }

/* chip & peringatan */
.chips { display: flex; flex-wrap: wrap; gap: 7px; margin-bottom: 8px; }
.chip {
  background: var(--card); border: 1px solid var(--line); border-radius: 999px;
  padding: 5px 12px; font-size: 11.5px; display: inline-flex; gap: 6px; align-items: center; box-shadow: none;
}
.chip-l { color: var(--muted); font-weight: 600; }
.chip-v { font-weight: 700; }
.warnbox { background: var(--red-soft); border: 1px solid #fecaca; color: var(--red); padding: 9px 12px; border-radius: 10px; margin: 8px 0; font-size: 11.5px; }
[data-testid="stAlert"] { border-radius: 10px; }
[data-testid="stAlert"] p, [data-testid="stAlert"] div { font-size: 12px !important; }

/* empty state */
.empty-state { text-align: center; background: var(--card); border: 1px dashed var(--line); border-radius: 16px; padding: 20px 14px; margin: 10px 0; }
.empty-emo { font-size: 26px; margin-bottom: 5px; }
.empty-title { font-weight: 700; color: var(--ink); font-size: 13px; }
.empty-sub { color: var(--muted); font-size: 11px; margin-top: 3px; }

/* radio pill */
[role="radiogroup"] { gap: 6px; flex-wrap: wrap; }
[role="radiogroup"] > label { background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 5px 11px; font-size: 11.5px; margin: 0; color: var(--ink); }
[role="radiogroup"] > label:has(input:checked) { background: var(--red); color: #fff; border-color: var(--red); }

/* dropdown, tab, toast */
[data-testid="stSelectbox"] [role="listbox"], [data-testid="stSelectbox"] ul { background: #ffffff; color: var(--ink); border: 1px solid var(--line); }
[data-testid="stSelectbox"] li:hover { background: var(--red-soft); }
.stTabs [data-baseweb="tab"][aria-selected="true"] { color: var(--red) !important; font-weight: 700; }
[data-testid="stNumberInput"] button { color: var(--muted); }
[data-testid="stToast"] { background: var(--card) !important; color: var(--ink) !important; border: 1px solid var(--line) !important; }
[data-testid="stDateInputCalendar"], [data-testid="stCalendar"] { background: #ffffff; color: var(--ink); }

/* grafik */
[data-testid="stPlotlyChart"] { max-width: 100%; }
</style>
""", unsafe_allow_html=True)


# ==============================================================================
#  UTILITAS UMUM
# ==============================================================================
def rp(x):
    x = int(x)
    return ("-" if x < 0 else "") + "Rp " + f"{abs(x):,}"


def norm(s):
    """Normalisasi jawaban: huruf kecil, tanpa tanda baca, tanpa kata 'dan'."""
    s = re.sub(r"[^\w\s]", " ", str(s).lower())
    return " ".join(w for w in s.split() if w != "dan")


def with_val(options, val):
    return options if val in options else list(options) + [val]


def month_aligned(s, e):
    """Jumlah bulan penuh bila rentang s..e persis awal-bulan s.d. akhir-bulan; selain itu None."""
    if s.day != 1 or (e + timedelta(days=1)).day != 1 or e < s:
        return None
    return (e.year - s.year) * 12 + e.month - s.month + 1


def comparison_periods(s, e):
    """Periode terpilih, periode sebelumnya (panjang sama), dan periode yang sama tahun lalu."""
    k = month_aligned(s, e)
    if k:
        prev_s = s - relativedelta(months=k)
        prev_e = s - timedelta(days=1)
        ly_s = s - relativedelta(years=1)
        ly_e = ly_s + relativedelta(months=k) - timedelta(days=1)
    else:
        n = (e - s).days + 1
        prev_e = s - timedelta(days=1)
        prev_s = prev_e - timedelta(days=n - 1)
        ly_s = s - relativedelta(years=1)
        ly_e = e - relativedelta(years=1)
    return (s, e), (prev_s, prev_e), (ly_s, ly_e)


def label_period(s, e, br="<br/>"):
    k = month_aligned(s, e)
    if k:
        if k == 1:
            return f"{BLN[s.month - 1]} {s.year}"
        if s.year == e.year:
            return f"{BLN[s.month - 1]}-{BLN[e.month - 1]} {e.year}"
        return f"{BLN[s.month - 1]} {s.year}-{BLN[e.month - 1]} {e.year}"
    return f"{s.strftime('%d-%m-%Y')}{br}s/d {e.strftime('%d-%m-%Y')}"


def in_range(df, start=None, end=None):
    if df.empty:
        return df
    m = pd.Series(True, index=df.index)
    if start is not None:
        m &= df['tanggal'] >= start
    if end is not None:
        m &= df['tanggal'] <= end
    return df[m]


def total(df, col='jumlah', **eq):
    if df.empty:
        return 0
    m = pd.Series(True, index=df.index)
    for k, v in eq.items():
        m &= (df[k] == v)
    return int(df.loc[m, col].sum())


# ==============================================================================
#  DATABASE  (pool koneksi + cache -> jauh lebih cepat)
# ==============================================================================
DDL = [
    """CREATE TABLE IF NOT EXISTS transaksi (
        id_transaksi INT AUTO_INCREMENT PRIMARY KEY,
        pengguna VARCHAR(60) NOT NULL DEFAULT 'Fajar Hotman Manullang',
        jenis ENUM('Pemasukan','Pengeluaran') NOT NULL,
        tanggal DATE NOT NULL,
        wallet VARCHAR(30) NOT NULL,
        kategori VARCHAR(50) NOT NULL,
        jumlah BIGINT NOT NULL DEFAULT 0,
        reimburse VARCHAR(10) NOT NULL DEFAULT 'Tidak',
        keterangan TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS transfer (
        id_transfer INT AUTO_INCREMENT PRIMARY KEY,
        pengguna VARCHAR(60) NOT NULL DEFAULT 'Fajar Hotman Manullang',
        tanggal DATE NOT NULL,
        dari_wallet VARCHAR(30) NOT NULL,
        ke_wallet VARCHAR(30) NOT NULL,
        jumlah BIGINT NOT NULL DEFAULT 0,
        keterangan TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS aset (
        id_aset INT AUTO_INCREMENT PRIMARY KEY,
        pengguna VARCHAR(60) NOT NULL,
        tanggal DATE NOT NULL,
        jenis_aset VARCHAR(30) NOT NULL,
        aksi VARCHAR(30) NOT NULL,
        wallet VARCHAR(30) NOT NULL DEFAULT '-',
        jumlah BIGINT NOT NULL DEFAULT 0,
        keterangan TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS utang (
        id_utang INT AUTO_INCREMENT PRIMARY KEY,
        pengguna VARCHAR(60) NOT NULL,
        tanggal DATE NOT NULL,
        pihak VARCHAR(80) NOT NULL,
        aksi VARCHAR(20) NOT NULL,
        wallet VARCHAR(30) NOT NULL DEFAULT '-',
        jumlah BIGINT NOT NULL DEFAULT 0,
        keterangan TEXT
    )""",
]


def _cfg():
    s = st.secrets["db"]
    return {"host": s["host"], "user": s["user"], "password": s["password"],
            "ca": s["ca_data"], "port": 4000, "dbname": "keuangan_rt"}


def _connect(cfg, dbname=None):
    return pymysql.connect(
        host=cfg["host"], user=cfg["user"], password=cfg["password"],
        database=cfg["dbname"] if dbname is None else dbname, port=cfg["port"],
        ssl={"cadata": cfg["ca"]}, charset="utf8mb4", autocommit=True,
        connect_timeout=15, read_timeout=60, write_timeout=60,
    )


def _init_schema(cfg):
    try:
        conn = _connect(cfg)
    except pymysql.err.OperationalError as ex:
        if ex.args and ex.args[0] == 1049:          # database belum ada
            c0 = _connect(cfg, "sys")
            with c0.cursor() as cur:
                cur.execute(f"CREATE DATABASE IF NOT EXISTS {cfg['dbname']}")
            c0.close()
            conn = _connect(cfg)
        else:
            raise
    with conn.cursor() as cur:
        for ddl in DDL:
            cur.execute(ddl)
        cur.execute("SHOW COLUMNS FROM transaksi LIKE 'reimburse'")
        if not cur.fetchone():
            cur.execute("ALTER TABLE transaksi ADD COLUMN reimburse VARCHAR(10) NOT NULL DEFAULT 'Tidak'")
        for tb in ("transaksi", "transfer"):        # migrasi: data lama -> milik Fajar
            cur.execute(f"SHOW COLUMNS FROM {tb} LIKE 'pengguna'")
            if not cur.fetchone():
                cur.execute(f"ALTER TABLE {tb} ADD COLUMN pengguna VARCHAR(60) NOT NULL "
                            f"DEFAULT '{DEFAULT_OWNER}'")
    conn.close()


class DB:
    """Pool koneksi kecil yang dipakai ulang (membuka koneksi TLS baru itu mahal)."""

    def __init__(self, cfg, size=4):
        self.cfg, self.size, self.created = cfg, size, 0
        self.pool = queue.Queue()
        self.lock = threading.Lock()

    def _acquire(self):
        try:
            return self.pool.get_nowait()
        except queue.Empty:
            pass
        make = False
        with self.lock:
            if self.created < self.size:
                self.created += 1
                make = True
        if make:
            try:
                return _connect(self.cfg)
            except Exception:
                with self.lock:
                    self.created -= 1
                raise
        return self.pool.get(timeout=30)

    def _discard(self, conn):
        try:
            conn.close()
        except Exception:
            pass
        with self.lock:
            self.created -= 1

    @staticmethod
    def _is_conn_error(ex):
        if isinstance(ex, (pymysql.err.InterfaceError, OSError, EOFError)):
            return True
        return bool(ex.args) and ex.args[0] in (0, 2003, 2006, 2013, 2014, 2055)

    def run(self, sql, params=None, fetch=False):
        last = None
        for _ in range(2):
            conn = self._acquire()
            try:
                with conn.cursor() as cur:
                    cur.execute(sql, params)
                    if fetch:
                        res = ([d[0] for d in cur.description], list(cur.fetchall()))
                    else:
                        res = cur.rowcount
                self.pool.put(conn)
                return res
            except Exception as ex:                     # noqa: BLE001
                if self._is_conn_error(ex):
                    self._discard(conn)                 # koneksi putus -> coba sekali lagi
                    last = ex
                    continue
                self.pool.put(conn)
                raise
        raise last

    def fetch_df(self, sql, params=None):
        cols, rows = self.run(sql, params, fetch=True)
        return pd.DataFrame(rows, columns=cols)

    def execute(self, sql, params=None):
        return self.run(sql, params, fetch=False)


@st.cache_resource(show_spinner="Menyiapkan database...")
def get_db():
    cfg = _cfg()
    _init_schema(cfg)
    return DB(cfg)


def _clean(df, texts):
    df = df.copy()
    df['tanggal'] = df['tanggal'].apply(lambda x: x if isinstance(x, date) else pd.to_datetime(x).date())
    df['jumlah'] = pd.to_numeric(df['jumlah'], errors='coerce').fillna(0).astype('int64')
    for c in texts:
        df[c] = df[c].fillna('').astype(str)
    return df


@st.cache_data(ttl=900, show_spinner=False)
def load_data(scope):
    """Satu kali muat untuk 4 tabel (paralel) lalu di-cache sampai ada perubahan data."""
    db = get_db()
    ph = ",".join(["%s"] * len(scope))
    params = list(scope)
    qs = [
        f"SELECT id_transaksi, pengguna, jenis, tanggal, wallet, kategori, jumlah, reimburse, keterangan "
        f"FROM transaksi WHERE pengguna IN ({ph}) ORDER BY tanggal DESC, id_transaksi DESC",
        f"SELECT id_transfer, pengguna, tanggal, dari_wallet, ke_wallet, jumlah, keterangan "
        f"FROM transfer WHERE pengguna IN ({ph}) ORDER BY tanggal DESC, id_transfer DESC",
        f"SELECT id_aset, pengguna, tanggal, jenis_aset, aksi, wallet, jumlah, keterangan "
        f"FROM aset WHERE pengguna IN ({ph}) ORDER BY tanggal DESC, id_aset DESC",
        f"SELECT id_utang, pengguna, tanggal, pihak, aksi, wallet, jumlah, keterangan "
        f"FROM utang WHERE pengguna IN ({ph}) ORDER BY tanggal DESC, id_utang DESC",
    ]
    with ThreadPoolExecutor(max_workers=4) as ex:
        r = list(ex.map(lambda q: db.fetch_df(q, params), qs))
    return (
        _clean(r[0], ['pengguna', 'jenis', 'wallet', 'kategori', 'reimburse', 'keterangan']),
        _clean(r[1], ['pengguna', 'dari_wallet', 'ke_wallet', 'keterangan']),
        _clean(r[2], ['pengguna', 'jenis_aset', 'aksi', 'wallet', 'keterangan']),
        _clean(r[3], ['pengguna', 'pihak', 'aksi', 'wallet', 'keterangan']),
    )


def do_write(sql, params, msg):
    try:
        get_db().execute(sql, params)
    except Exception as ex:                             # noqa: BLE001
        st.error(f"❌ Gagal menyimpan: {ex}")
        return
    st.cache_data.clear()
    ss['data_ver'] = ss.get('data_ver', 0) + 1
    ss['flash'] = msg
    st.rerun()


# ==============================================================================
#  HITUNGAN HARTA, UTANG, WALLET  (semua otomatis dari transaksi)
# ==============================================================================
def compute_positions(df_t, df_tf, df_a, df_u, as_of=None):
    df_t, df_tf = in_range(df_t, None, as_of), in_range(df_tf, None, as_of)
    df_a, df_u = in_range(df_a, None, as_of), in_range(df_u, None, as_of)
    wallet = {w: 0 for w in LIST_WALLET}

    def add(w, v):
        wallet[w] = wallet.get(w, 0) + int(v)

    if not df_t.empty:
        for (w, j), v in df_t.groupby(['wallet', 'jenis'])['jumlah'].sum().items():
            add(w, v if j == 'Pemasukan' else -v)
    if not df_tf.empty:
        for w, v in df_tf.groupby('ke_wallet')['jumlah'].sum().items():
            add(w, v)
        for w, v in df_tf.groupby('dari_wallet')['jumlah'].sum().items():
            add(w, -v)
    if not df_a.empty:
        x = df_a[df_a['aksi'].isin(['Beli', 'Jual'])]
        if not x.empty:
            for (w, ak), v in x.groupby(['wallet', 'aksi'])['jumlah'].sum().items():
                add(w, -v if ak == 'Beli' else v)
    if not df_u.empty:
        x = df_u[df_u['aksi'].isin(['Pinjam', 'Bayar'])]
        if not x.empty:
            for (w, ak), v in x.groupby(['wallet', 'aksi'])['jumlah'].sum().items():
                add(w, v if ak == 'Pinjam' else -v)

    aset = {j: 0 for j in JENIS_ASET}
    if not df_a.empty:
        for (ja, ak), v in df_a.groupby(['jenis_aset', 'aksi'])['jumlah'].sum().items():
            aset[ja] = aset.get(ja, 0) + (-int(v) if ak == 'Jual' else int(v))

    names, amt = {}, {}
    for r in df_u.itertuples(index=False):
        k = str(r.pihak).strip().lower()
        names.setdefault(k, str(r.pihak).strip())
        amt[k] = amt.get(k, 0) + (-int(r.jumlah) if r.aksi == 'Bayar' else int(r.jumlah))
    utang_pihak = {names[k]: v for k, v in amt.items()}

    bank = sum(v for w, v in wallet.items() if w in BANK_WALLETS) + aset.get('Deposito', 0)
    cash = sum(v for w, v in wallet.items() if w not in BANK_WALLETS)
    emas = aset.get('Emas', 0)
    invest = sum(aset.get(k, 0) for k in ('Reksadana', 'Saham', 'Koin Crypto', 'Investasi Lainnya'))
    harta = cash + bank + emas + invest
    utang = sum(utang_pihak.values())
    return {"wallet": wallet, "cash": cash, "bank": bank, "emas": emas, "invest": invest,
            "aset_rinci": aset, "harta": harta, "utang": utang,
            "utang_pihak": utang_pihak, "net": harta - utang}


def balance_check(df_t, df_a, df_u, as_of=None):
    """Kekayaan bersih harus = pemasukan - pengeluaran + penyesuaian aset - utang lama."""
    t, a, u = in_range(df_t, None, as_of), in_range(df_a, None, as_of), in_range(df_u, None, as_of)
    return (total(t, jenis='Pemasukan') - total(t, jenis='Pengeluaran')
            + total(a, aksi='Penyesuaian Nilai') - total(u, aksi='Utang Lama'))


# ==============================================================================
#  LOGIN BERTAHAP: (1) username+password  (2) nama lengkap  (3) pertanyaan
# ==============================================================================
ss.setdefault('auth_stage', 0)
ss.setdefault('login_user', None)

TITLE_HTML = ("<div class='brand-head' style='margin-top:12px;'>"
              "<div class='brand-kicker'>BUKU KAS KELUARGA</div>"
              "<div class='brand-title'>Informasi Keuangan Keluarga</div>"
              "<div class='brand-sub'>Catat setiap pemasukan & pengeluaran keluarga</div></div>")

if ss.auth_stage < 3:
    st.markdown(TITLE_HTML, unsafe_allow_html=True)

    if ss.auth_stage == 0:
        st.markdown(
            "<div style='margin:0 auto 14px auto; padding:11px 14px; background:var(--card); border:1px solid var(--line);"
            "border-left:3px solid var(--red); border-radius:10px;'>"
            "<p style='margin:0; font-size:12px; line-height:1.6; color:var(--muted); font-style:italic;'>"
            "\"Cari uang yang banyak, simpan yang banyak, pakai seperlunya. "
            "Semoga lekas uangmu bisa bekerja untukmu.\"</p></div>",
            unsafe_allow_html=True)
        with st.form("form_login"):
            u_in = st.text_input("Username")
            p_in = st.text_input("Password", type="password")
            go = st.form_submit_button("Masuk", use_container_width=True)
        if go:
            if u_in == st.secrets["login"]["username"] and p_in == st.secrets["login"]["password"]:
                ss.auth_stage = 1
                st.rerun()
            else:
                st.error("Upsss, anda bukan keluarga kami!")

    elif ss.auth_stage == 1:
        with st.form("form_nama"):
            nama_in = st.text_input("Masukan nama lengkapmu!")
            go = st.form_submit_button("Lanjut", use_container_width=True)
        if go:
            valid = {norm(n): n for n in [ADMIN] + USERS}
            hit = valid.get(norm(nama_in))
            if hit:
                ss.login_user = hit
                ss.auth_stage = 2
                st.rerun()
            else:
                st.error("🚨 Kamu Bukan Keluarga Kami!!!")
                st.toast("Kamu Bukan Keluarga Kami!!!", icon="🚨")

    else:
        q = QUIZ[ss.login_user]
        with st.form("form_quiz"):
            jwb_in = st.text_input(q["tanya"])
            c1, c2 = st.columns(2)
            go = c1.form_submit_button("Masuk", use_container_width=True)
            back = c2.form_submit_button("Kembali", use_container_width=True)
        if back:
            ss.auth_stage, ss.login_user = 1, None
            st.rerun()
        if go:
            if norm(jwb_in) in {norm(a) for a in q["jawab"]}:
                ss.auth_stage = 3
                st.rerun()
            else:
                st.error("Jawaban salah, coba lagi!")
    st.stop()

# ------------------------------------------------------------------------------
#  SUDAH LOGIN
# ------------------------------------------------------------------------------
me = ss.login_user
is_admin = (me == ADMIN)

st.markdown(
    "<link href='https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=Inter:wght@400;500;600;700&display=swap' rel='stylesheet'>"
    "<div class='brand-head'>"
    "<div class='brand-kicker'>BUKU KAS KELUARGA</div>"
    "<div class='brand-title'>Informasi Keuangan Keluarga</div>"
    "<div class='brand-sub'>Catat transaksi, pantau harta, unduh laporan kapan saja</div>"
    "</div>", unsafe_allow_html=True)

with st.container(key="userbar"):
    cu1, cu2, cu3 = st.columns([3.1, .55, 1.25])
    cu1.markdown(f"<div class='user-chip'>👤 {E(me)}</div>", unsafe_allow_html=True)
    if cu2.button("☀️" if ss.get("ui_dark") else "🌙", key="ui_dark_btn", help="Mode gelap / terang"):
        ss.ui_dark = not ss.get("ui_dark", False)
        st.rerun()
    if cu3.button("🚪 Keluar", key="btn_logout", use_container_width=False, help="Keluar dari sesi ini"):
        ss.clear()
        st.rerun()

if ss.get("ui_dark"):
    st.markdown(f"<style>{DARK_CSS}</style>", unsafe_allow_html=True)

if is_admin:
    view = st.selectbox("Tampilkan data:", [ALL_VIEW] + USERS, key="view_scope")
    scope = tuple(USERS) if view == ALL_VIEW else (view,)
else:
    scope = (me,)
SHOW_USER = len(scope) > 1


def owner_input(key, default=None):
    """Pemilik data: admin boleh memilih, pengguna biasa otomatis dirinya sendiri."""
    if is_admin:
        d = default if default in USERS else (scope[0] if len(scope) == 1 else USERS[0])
        return st.selectbox("Pengguna Uang", USERS, index=USERS.index(d), key=key)
    return me


try:
    df_t, df_tf, df_a, df_u = load_data(scope)
except Exception as ex:                                 # noqa: BLE001
    st.error(f"❌ Tidak bisa terhubung ke database: {ex}")
    st.stop()

if ss.get('flash'):
    _m = ss.pop('flash')
    st.success(_m)
    st.toast(_m, icon="✅")

pos = compute_positions(df_t, df_tf, df_a, df_u)
_today = today_wib()
_m1 = _today.replace(day=1)
_m2 = _m1 + relativedelta(months=1) - timedelta(days=1)
keluar_bulan = total(in_range(df_t, _m1, _m2), jenis='Pengeluaran')


def mini(lbl, val):
    return f"<div class='mini'><div class='mini-l'>{lbl}</div><div class='mini-v'>{rp(val)}</div></div>"


_n_pihak = sum(1 for v in pos['utang_pihak'].values() if v > 0)
st.markdown(
    "<div class='kartu-wrap'>"
    "<div class='kartu kartu-lebar hero'><p class='k-judul'>Informasi Harta</p>"
    f"<p class='k-nilai k-besar'>{rp(pos['harta'])}</p>"
    "<div class='mini-grid'>"
    f"{mini('Cash', pos['cash'])}{mini('Emas', pos['emas'])}"
    f"{mini('Tabungan Bank', pos['bank'])}{mini('Investasi', pos['invest'])}</div>"
    f"<p class='k-foot'>Harta bersih setelah utang: <b>{rp(pos['net'])}</b></p></div>"
    f"<div class='kartu tint-red'><p class='k-judul'>Informasi Utang</p><p class='k-nilai'>{rp(pos['utang'])}</p>"
    f"<p class='k-foot'>{_n_pihak} pihak pemberi utang</p></div>"
    f"<div class='kartu tint-gold'><p class='k-judul'>Pengeluaran Bulan Ini</p><p class='k-nilai'>{rp(keluar_bulan)}</p>"
    f"<p class='k-foot'>{BLN[_today.month - 1]} {_today.year}</p></div>"
    "</div>", unsafe_allow_html=True)

# ------------------------------------------------------------------------------
#  NAVIGASI
# ------------------------------------------------------------------------------
ss.setdefault('menu_aktif', None)
with st.container(key="navbar"):
    nc = st.columns(5)
    for col, (lbl, key) in zip(nc, [("➕ Tambah", 'tambah'), ("📥 Unduh", 'unduh'), ("📋 Riwayat", 'riwayat'),
                                    ("📊 Rekap", 'rekap'), ("💳 Wallet", 'wallet')]):
        if col.button(lbl, key=f"nav_{key}", use_container_width=True):
            ss.menu_aktif = key
st.markdown("<hr style='margin:6px 0 16px 0; border-color:var(--line);'>", unsafe_allow_html=True)


def title(txt):
    st.markdown(f"<p class='sec-title'>{txt}</p>", unsafe_allow_html=True)


def subtitle(txt):
    st.markdown(f"<p class='sub-title'>{txt}</p>", unsafe_allow_html=True)

def empty_box(emoji, judul, sub=""):
    sub_html = f"<div class='empty-sub'>{sub}</div>" if sub else ""
    st.markdown(
        f"<div class='empty-state'><div class='empty-emo'>{emoji}</div>"
        f"<div class='empty-title'>{judul}</div>{sub_html}</div>", unsafe_allow_html=True)


# ==============================================================================
#  MENU: TAMBAH
# ==============================================================================
def view_tambah():
    title("➕ Tambah Catatan Baru")
    jenis = st.radio("Pilih Jenis:", ["Pengeluaran", "Pemasukan", "Transfer Wallet", "Aset", "Utang"],
                     horizontal=True, key="tambah_jenis")

    if jenis in ("Pengeluaran", "Pemasukan"):
        with st.form(f"f_tx_{jenis}", clear_on_submit=True):
            owner = owner_input(f"o_tx_{jenis}")
            tgl = st.date_input("Tanggal Transaksi", today_wib(), format="DD-MM-YYYY")
            wlt = st.selectbox("Pilih Wallet / Dompet", LIST_WALLET)
            kat = st.selectbox("Kategori", KAT_PENGELUARAN if jenis == "Pengeluaran" else KAT_PEMASUKAN)
            jml = st.number_input("Jumlah Nominal (Rp)", min_value=0, step=1000)
            remb = st.radio("Reimburse:", ["Tidak", "Ya"], horizontal=True) if jenis == "Pengeluaran" else "Tidak"
            ket = st.text_input("Keterangan Tambahan")
            ok = st.form_submit_button("Simpan Catatan")
        if ok:
            if jml <= 0:
                st.error("Jumlah input harus lebih besar dari Rp 0!")
            else:
                do_write("INSERT INTO transaksi (pengguna, jenis, tanggal, wallet, kategori, jumlah, reimburse, keterangan) "
                         "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                         (owner, jenis, tgl, wlt, kat, int(jml), remb, ket.strip()),
                         f"{jenis} {rp(jml)} berhasil disimpan!")

    elif jenis == "Transfer Wallet":
        with st.form("f_tf", clear_on_submit=True):
            owner = owner_input("o_tf")
            tgl = st.date_input("Tanggal Transfer", today_wib(), format="DD-MM-YYYY")
            c1, c2 = st.columns(2)
            dari = c1.selectbox("Dari Wallet", LIST_WALLET)
            ke = c2.selectbox("Ke Wallet", LIST_WALLET, index=1)
            jml = st.number_input("Jumlah Transfer (Rp)", min_value=0, step=1000)
            ket = st.text_input("Keterangan Transfer")
            ok = st.form_submit_button("Simpan Transfer")
        if ok:
            if dari == ke:
                st.error("Wallet asal dan tujuan tidak boleh sama.")
            elif jml <= 0:
                st.error("Jumlah transfer harus lebih dari Rp 0.")
            else:
                do_write("INSERT INTO transfer (pengguna, tanggal, dari_wallet, ke_wallet, jumlah, keterangan) "
                         "VALUES (%s,%s,%s,%s,%s,%s)",
                         (owner, tgl, dari, ke, int(jml), ket.strip()),
                         f"Transfer {rp(jml)} dari {dari} ke {ke} tersimpan!")

    elif jenis == "Aset":
        aksi = st.radio("Jenis catatan aset:", AKSI_ASET, horizontal=True, key="aksi_aset")
        st.caption({
            "Beli": "Uang KELUAR dari wallet → nilai aset BERTAMBAH.",
            "Jual": "Uang MASUK ke wallet → nilai aset BERKURANG sebesar nominal jual "
                    "(catat dulu 'Penyesuaian Nilai' bila harga sudah naik/turun).",
            "Penyesuaian Nilai": "Ubah nilai aset TANPA mutasi wallet. Pakai untuk mencatat emas/investasi yang "
                                 "sudah dimiliki sejak awal atau naik-turun harga. Boleh minus.",
        }[aksi])
        with st.form("f_aset", clear_on_submit=True):
            owner = owner_input("o_aset")
            tgl = st.date_input("Tanggal", today_wib(), format="DD-MM-YYYY")
            ja = st.selectbox("Jenis Aset", JENIS_ASET)
            wlt = st.selectbox("Wallet", LIST_WALLET) if aksi in ("Beli", "Jual") else "-"
            if aksi == "Penyesuaian Nilai":
                jml = st.number_input("Nominal (Rp, boleh minus)", step=1000, value=0)
            else:
                jml = st.number_input("Nominal (Rp)", min_value=0, step=1000)
            ket = st.text_input("Keterangan (mis. Emas Antam 10 gr)")
            ok = st.form_submit_button("Simpan Aset")
        if ok:
            if aksi == "Penyesuaian Nilai" and jml == 0:
                st.error("Nominal penyesuaian tidak boleh 0.")
            elif aksi != "Penyesuaian Nilai" and jml <= 0:
                st.error("Nominal harus lebih dari Rp 0.")
            else:
                do_write("INSERT INTO aset (pengguna, tanggal, jenis_aset, aksi, wallet, jumlah, keterangan) "
                         "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                         (owner, tgl, ja, aksi, wlt, int(jml), ket.strip()),
                         f"{aksi} {ja} {rp(jml)} tersimpan!")

    else:  # Utang
        aksi = st.radio("Jenis catatan utang:", AKSI_UTANG, horizontal=True, key="aksi_utang",
                        format_func=lambda a: {"Pinjam": "Pinjam (uang masuk)",
                                               "Bayar": "Bayar (uang keluar)",
                                               "Utang Lama": "Catat Utang Lama"}[a])
        st.caption({
            "Pinjam": "Anda berutang baru: uang MASUK ke wallet, total utang BERTAMBAH.",
            "Bayar": "Anda membayar utang: uang KELUAR dari wallet, total utang BERKURANG "
                     "(bukan pengeluaran, jadi tidak masuk 'Pengeluaran Bulan Ini').",
            "Utang Lama": "Mencatat utang yang sudah ada sebelum aplikasi dipakai, TANPA mutasi wallet.",
        }[aksi])
        if pos['utang_pihak']:
            st.caption("Utang berjalan: " + "; ".join(f"{k} {rp(v)}" for k, v in pos['utang_pihak'].items() if v != 0))
        with st.form("f_utang", clear_on_submit=True):
            owner = owner_input("o_utang")
            tgl = st.date_input("Tanggal", today_wib(), format="DD-MM-YYYY")
            pihak = st.text_input("Nama Pihak (pemberi utang / tujuan bayar)")
            wlt = st.selectbox("Wallet", LIST_WALLET) if aksi in ("Pinjam", "Bayar") else "-"
            jml = st.number_input("Nominal (Rp)", min_value=0, step=1000)
            ket = st.text_input("Keterangan")
            ok = st.form_submit_button("Simpan Utang")
        if ok:
            if not pihak.strip():
                st.error("Nama pihak wajib diisi.")
            elif jml <= 0:
                st.error("Nominal harus lebih dari Rp 0.")
            else:
                do_write("INSERT INTO utang (pengguna, tanggal, pihak, aksi, wallet, jumlah, keterangan) "
                         "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                         (owner, tgl, pihak.strip(), aksi, wlt, int(jml), ket.strip()),
                         f"{aksi} utang {rp(jml)} ({pihak.strip()}) tersimpan!")


# ==============================================================================
#  EXPORT: EXCEL & PDF
# ==============================================================================
def scope_label(sc):
    return ALL_VIEW if len(sc) > 1 else SHORT.get(sc[0], sc[0])


def fmt_dates(df):
    d = df.copy()
    d['tanggal'] = d['tanggal'].apply(lambda x: x.strftime('%d-%m-%Y'))
    return d


def build_excel(s, e):
    from openpyxl.utils import get_column_letter
    sheets = {
        "Transaksi": fmt_dates(in_range(df_t, s, e)),
        "Transfer": fmt_dates(in_range(df_tf, s, e)),
        "Aset": fmt_dates(in_range(df_a, s, e)),
        "Utang": fmt_dates(in_range(df_u, s, e)),
    }
    p = compute_positions(df_t, df_tf, df_a, df_u, as_of=e)
    ringkas = pd.DataFrame([
        ["Cash", p['cash']], ["Emas", p['emas']], ["Tabungan Bank & Deposito", p['bank']],
        ["Investasi (Reksadana/Saham/Crypto)", p['invest']], ["TOTAL HARTA", p['harta']],
        ["TOTAL UTANG", p['utang']], ["HARTA BERSIH", p['net']]], columns=["Keterangan", "Nilai (Rp)"])
    out = io.BytesIO()
    with pd.ExcelWriter(out, engine='openpyxl') as w:
        ringkas.to_excel(w, index=False, sheet_name="Posisi Harta")
        for name, d in sheets.items():
            d.to_excel(w, index=False, sheet_name=name)
        for name, d in list(sheets.items()) + [("Posisi Harta", ringkas)]:
            ws = w.sheets[name]
            for i, c in enumerate(d.columns, 1):
                wd = max([len(str(c))] + [len(str(x)) for x in d[c].head(200)]) + 2
                ws.column_dimensions[get_column_letter(i)].width = min(wd, 50)
    return out.getvalue()


def build_pdf(s, e, show_user, label):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, CondPageBreak)

    MAROON, GREEN, RED = colors.HexColor('#8B0000'), colors.HexColor('#2E7D32'), colors.HexColor('#C62828')
    GRID, ZEBRA, GREY, DARK = colors.HexColor('#E5E5E5'), colors.HexColor('#F9F9F9'), colors.HexColor('#666666'), colors.HexColor('#333333')
    TOTBG = colors.HexColor('#F3E5E5')
    W = 540

    def ps(color=DARK, bold=False, align=0, size=8):
        return ParagraphStyle('s', fontName='Helvetica-Bold' if bold else 'Helvetica', fontSize=size,
                              leading=size + 3, textColor=color, alignment=align)

    hdr = ps(colors.white, True, 1)
    st_title = ParagraphStyle('t', fontName='Helvetica-Bold', fontSize=16, textColor=MAROON, alignment=1, spaceAfter=4)
    st_sub = ParagraphStyle('u', fontName='Helvetica', fontSize=9, textColor=colors.HexColor('#444444'), alignment=1, spaceAfter=10)
    st_sec = ParagraphStyle('c', fontName='Helvetica-Bold', fontSize=10, textColor=MAROON, spaceAfter=6, spaceBefore=12)
    st_meta = ParagraphStyle('m', fontName='Helvetica-Oblique', fontSize=8, textColor=GREY, alignment=2)

    def P(txt, style):
        return Paragraph(xesc(str(txt)), style)

    def tbl(data, widths, extra=None, total_row=False):
        t = Table(data, colWidths=widths, repeatRows=1)
        base = [('BACKGROUND', (0, 0), (-1, 0), MAROON), ('GRID', (0, 0), (-1, -1), .5, GRID),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, ZEBRA]), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
                ('LEFTPADDING', (0, 0), (-1, -1), 6), ('RIGHTPADDING', (0, 0), (-1, -1), 6)]
        if total_row:
            base += [('BACKGROUND', (0, -1), (-1, -1), TOTBG), ('LINEABOVE', (0, -1), (-1, -1), 1.2, MAROON)]
        t.setStyle(TableStyle(base + (extra or [])))
        return t

    story = []

    def section(txt):
        story.append(CondPageBreak(90))
        story.append(Paragraph(xesc(txt), st_sec))

    def gen_table(df, specs):
        """specs: (judul, fungsi(row)->teks, lebar, align, warna_fn|None)."""
        sc = W / sum(sp[2] for sp in specs)
        data = [[P(sp[0], hdr) for sp in specs]]
        for r in df.to_dict('records'):
            row = []
            for sp in specs:
                col = sp[4](r) if sp[4] else DARK
                row.append(P(sp[1](r), ps(col, bool(sp[4]), sp[3])))
            data.append(row)
        return tbl(data, [sp[2] * sc for sp in specs])

    def user_spec():
        return [("PENGGUNA", lambda r: SHORT.get(r['pengguna'], r['pengguna']), 46, 1, None)] if show_user else []

    def money_color(r):
        return GREEN if r.get('jenis') == 'Pemasukan' else RED

    wib = (datetime.now(WIB)).strftime("%d-%m-%Y %H:%M WIB")
    story += [Paragraph(f"Waktu Cetak: {wib}", st_meta), Spacer(1, 6),
              Paragraph("LAPORAN KEUANGAN KELUARGA", st_title),
              Paragraph(xesc(f"Pengguna: {label}  |  Periode: {s.strftime('%d-%m-%Y')} s/d {e.strftime('%d-%m-%Y')}"), st_sub)]

    # ---------- RINGKASAN ----------
    dfp = in_range(df_t, s, e)
    tm, tk = total(dfp, jenis='Pemasukan'), total(dfp, jenis='Pengeluaran')
    net = tm - tk
    section("RINGKASAN PERIODE")
    story.append(tbl([[P("Keterangan", hdr), P("Jumlah", hdr)],
                      [P("Total Pemasukan", ps()), P(rp(tm), ps(GREEN, True, 2))],
                      [P("Total Pengeluaran", ps()), P(rp(tk), ps(RED, True, 2))],
                      [P("Selisih (Net)", ps(DARK, True)), P(rp(net), ps(GREEN if net >= 0 else RED, True, 2, 9))]],
                     [320, 220], total_row=True))

    # ---------- POSISI HARTA & UTANG ----------
    p = compute_positions(df_t, df_tf, df_a, df_u, as_of=e)
    section(f"POSISI HARTA & UTANG (per {e.strftime('%d-%m-%Y')})")
    rows = [("Cash (tunai & dompet digital)", p['cash'], False), ("Emas", p['emas'], False),
            ("Tabungan Bank & Deposito", p['bank'], False),
            ("Investasi (Reksadana/Saham/Crypto)", p['invest'], False),
            ("TOTAL HARTA", p['harta'], True), ("TOTAL UTANG", p['utang'], True), ("HARTA BERSIH", p['net'], True)]
    data = [[P("Keterangan", hdr), P("Nilai", hdr)]]
    for lbl, v, b in rows:
        data.append([P(lbl, ps(DARK, b)), P(rp(v), ps(RED if (v < 0 or lbl == "TOTAL UTANG") and v != 0 else DARK, b, 2))])
    story.append(tbl(data, [320, 220], extra=[('BACKGROUND', (0, 5), (-1, 7), TOTBG),
                                             ('LINEABOVE', (0, 5), (-1, 5), 1.2, MAROON)]))
    story.append(Spacer(1, 6))
    wd = [[P("Saldo per Wallet", hdr), P("Saldo", hdr)]]
    for w_, v in p['wallet'].items():
        wd.append([P(w_, ps()), P(rp(v), ps(RED if v < 0 else DARK, False, 2))])
    story.append(tbl(wd, [320, 220]))
    if any(v != 0 for v in p['utang_pihak'].values()):
        story.append(Spacer(1, 6))
        ud = [[P("Utang per Pihak", hdr), P("Sisa Utang", hdr)]]
        for k, v in p['utang_pihak'].items():
            if v != 0:
                ud.append([P(k, ps()), P(rp(v), ps(RED, True, 2))])
        story.append(tbl(ud, [320, 220]))

    # ---------- PERBANDINGAN PER KATEGORI ----------
    (cs, ce), (ps_, pe), (ys, ye) = comparison_periods(s, e)
    d_cur, d_prev, d_ly = in_range(df_t, cs, ce), in_range(df_t, ps_, pe), in_range(df_t, ys, ye)
    l_cur, l_prev, l_ly = label_period(cs, ce), label_period(ps_, pe), label_period(ys, ye)

    def pct(now, prev):
        if prev == 0:
            return "N/A"
        v = (now - prev) / prev * 100
        return f"{'+' if v >= 0 else ''}{v:.1f}%"

    def pct_color(txt, invert):
        if txt == "N/A":
            return GREY
        try:
            v = float(txt.replace('%', '').replace('+', ''))
        except (TypeError, ValueError):
            return GREY
        good = (v <= 0) if invert else (v >= 0)
        return GREEN if good else RED

    def kat_table(jenis, judul):
        section(judul)
        kats = sorted({
            k for d in (d_cur, d_prev, d_ly)
            if not d.empty
            for k in d.loc[d['jenis'] == jenis, 'kategori'].dropna().astype(str).unique()
        })
        if not kats:
            story.append(P("Tidak ada data.", ps()))
            return
        invert = (jenis == 'Pengeluaran')
        head = [P("Kategori", hdr), Paragraph(l_cur, hdr), Paragraph(l_prev, hdr), Paragraph(l_ly, hdr),
                P("vs Periode Lalu", hdr), P("vs Tahun Lalu", hdr)]
        data = [head]
        tc = tp = ty = 0
        for k in kats:
            a, b, c = (total(d_cur, jenis=jenis, kategori=k), total(d_prev, jenis=jenis, kategori=k),
                       total(d_ly, jenis=jenis, kategori=k))
            tc, tp, ty = tc + a, tp + b, ty + c
            p1, p2 = pct(a, b), pct(a, c)
            data.append([P(k, ps()), P(rp(a) if a else "-", ps(DARK, False, 2)), P(rp(b) if b else "-", ps(DARK, False, 2)),
                         P(rp(c) if c else "-", ps(DARK, False, 2)),
                         P(p1, ps(pct_color(p1, invert), True, 1)), P(p2, ps(pct_color(p2, invert), True, 1))])
        p1, p2 = pct(tc, tp), pct(tc, ty)
        data.append([P("TOTAL", ps(DARK, True)), P(rp(tc), ps(DARK, True, 2)), P(rp(tp), ps(DARK, True, 2)),
                     P(rp(ty), ps(DARK, True, 2)),
                     P(p1, ps(pct_color(p1, invert), True, 1)), P(p2, ps(pct_color(p2, invert), True, 1))])
        story.append(tbl(data, [112, 82, 82, 82, 91, 91], total_row=True))

    kat_table('Pemasukan', "PEMASUKAN PER KATEGORI: PERIODE TERPILIH vs PERIODE LALU vs TAHUN LALU")
    kat_table('Pengeluaran', "PENGELUARAN PER KATEGORI: PERIODE TERPILIH vs PERIODE LALU vs TAHUN LALU")

    # ---------- REKAP PER WALLET ----------
    section("REKAP PER WALLET (PERIODE TERPILIH)")
    if dfp.empty:
        story.append(P("Tidak ada data.", ps()))
    else:
        g = dfp.groupby(['wallet', 'jenis'])['jumlah'].sum().unstack(fill_value=0)
        data = [[P("Wallet", hdr), P("Pemasukan", hdr), P("Pengeluaran", hdr), P("Selisih", hdr)]]
        for w_, r in g.iterrows():
            mi, ke = int(r.get('Pemasukan', 0)), int(r.get('Pengeluaran', 0))
            data.append([P(w_, ps(DARK, True)), P(rp(mi), ps(GREEN, False, 2)), P(rp(ke), ps(RED, False, 2)),
                         P(rp(mi - ke), ps(GREEN if mi - ke >= 0 else RED, True, 2))])
        story.append(tbl(data, [120, 140, 140, 140]))

    # ---------- REIMBURSE ----------
    dfe = dfp[dfp['jenis'] == 'Pengeluaran'] if not dfp.empty else dfp
    if not dfe.empty:
        section("REKAP REIMBURSE")
        data = [[P("Status", hdr), P("Jumlah", hdr)]]
        for k, v in dfe.groupby('reimburse')['jumlah'].sum().items():
            data.append([P(f"Reimburse: {k}", ps()), P(rp(v), ps(DARK, True, 2))])
        story.append(tbl(data, [320, 220]))
        ya = dfe[dfe['reimburse'] == 'Ya'].sort_values(['tanggal', 'id_transaksi'])
        if not ya.empty:
            section("RINCIAN REIMBURSE (YA)")
            specs = [("TANGGAL", lambda r: r['tanggal'].strftime('%d-%m-%Y'), 62, 1, None)] + user_spec() + [
                ("WALLET", lambda r: r['wallet'], 62, 0, None), ("KATEGORI", lambda r: r['kategori'], 110, 0, None),
                ("NOMINAL", lambda r: rp(r['jumlah']), 80, 2, None), ("KETERANGAN", lambda r: r['keterangan'] or '-', 150, 0, None)]
            story.append(gen_table(ya, specs))
            story.append(Spacer(1, 3))
            story.append(P(f"Total reimburse (Ya): {rp(ya['jumlah'].sum())}", ps(MAROON, True, 2, 9)))

    # ---------- MUTASI TRANSFER / ASET / UTANG ----------
    dtf = in_range(df_tf, s, e)
    if not dtf.empty:
        section("MUTASI TRANSFER ANTAR WALLET")
        specs = [("TANGGAL", lambda r: r['tanggal'].strftime('%d-%m-%Y'), 62, 1, None)] + user_spec() + [
            ("DARI", lambda r: r['dari_wallet'], 70, 0, None), ("KE", lambda r: r['ke_wallet'], 70, 0, None),
            ("JUMLAH", lambda r: rp(r['jumlah']), 85, 2, None), ("KETERANGAN", lambda r: r['keterangan'] or '-', 150, 0, None)]
        story.append(gen_table(dtf, specs))
    da = in_range(df_a, s, e)
    if not da.empty:
        section("MUTASI ASET (EMAS & INVESTASI)")
        specs = [("TANGGAL", lambda r: r['tanggal'].strftime('%d-%m-%Y'), 62, 1, None)] + user_spec() + [
            ("ASET", lambda r: r['jenis_aset'], 80, 0, None), ("AKSI", lambda r: r['aksi'], 80, 0, None),
            ("WALLET", lambda r: r['wallet'], 52, 0, None), ("NOMINAL", lambda r: rp(r['jumlah']), 80, 2, None),
            ("KETERANGAN", lambda r: r['keterangan'] or '-', 110, 0, None)]
        story.append(gen_table(da, specs))
    du = in_range(df_u, s, e)
    if not du.empty:
        section("MUTASI UTANG")
        specs = [("TANGGAL", lambda r: r['tanggal'].strftime('%d-%m-%Y'), 62, 1, None)] + user_spec() + [
            ("PIHAK", lambda r: r['pihak'], 90, 0, None), ("AKSI", lambda r: r['aksi'], 58, 0, None),
            ("WALLET", lambda r: r['wallet'], 52, 0, None), ("NOMINAL", lambda r: rp(r['jumlah']), 80, 2, None),
            ("KETERANGAN", lambda r: r['keterangan'] or '-', 110, 0, None)]
        story.append(gen_table(du, specs))

    # ---------- DETAIL TRANSAKSI ----------
    section("DETAIL MUTASI TRANSAKSI")
    if dfp.empty:
        story.append(P("Tidak ada transaksi pada periode ini.", ps()))
    else:
        specs = [("TANGGAL", lambda r: r['tanggal'].strftime('%d-%m-%Y'), 56, 1, None),
                 ("ALIRAN", lambda r: "Masuk" if r['jenis'] == 'Pemasukan' else "Keluar", 38, 1, None)] + user_spec() + [
            ("WALLET", lambda r: r['wallet'], 54, 0, None), ("KATEGORI", lambda r: r['kategori'], 92, 0, None),
            ("NOMINAL", lambda r: rp(r['jumlah']), 72, 2, money_color), ("REIMB.", lambda r: r['reimburse'], 40, 1, None),
            ("KETERANGAN", lambda r: r['keterangan'] or '-', 140, 0, None)]
        story.append(gen_table(dfp.sort_values(['tanggal', 'id_transaksi']), specs))

    def footer(cv, doc_):
        cv.saveState()
        cv.setFont('Helvetica', 7)
        cv.setFillColor(GREY)
        cv.drawString(36, 22, "Informasi Keuangan Keluarga")
        cv.drawRightString(letter[0] - 36, 22, f"Halaman {doc_.page}")
        cv.restoreState()

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=letter, rightMargin=36, leftMargin=36, topMargin=40,
                      bottomMargin=40).build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def view_unduh():
    title("📥 Ekspor Laporan Dokumen")
    if df_t.empty and df_tf.empty and df_a.empty and df_u.empty:
        empty_box("📭", "Belum ada data", "Tambahkan transaksi lewat menu Tambah sebelum mengunduh laporan.")
        return
    with st.container(key="dates_unduh"):
        c1, c2 = st.columns(2)
        s = c1.date_input("Mulai Tanggal", _m1, key="eks_awal", format="DD-MM-YYYY")
        e = c2.date_input("Sampai Tanggal", _today, key="eks_akhir", format="DD-MM-YYYY")
    if s > e:
        st.error("Tanggal mulai tidak boleh setelah tanggal akhir.")
        return
    (cs, ce), (ps_, pe), (ys, ye) = comparison_periods(s, e)
    st.caption(f"Pembanding di PDF → periode lalu: {label_period(ps_, pe, ' ')} | tahun lalu: {label_period(ys, ye, ' ')}")
    sig = (scope, s, e, ss.get('data_ver', 0))
    base = f"Laporan_Keuangan_{scope_label(scope)}_{s.strftime('%d-%m-%Y')}_{e.strftime('%d-%m-%Y')}"
    b1, b2 = st.columns(2)
    with b1:
        if st.button("🟢 Siapkan Excel", use_container_width=True, key="prep_xl"):
            ss['xl_file'] = (sig, build_excel(s, e))
        f = ss.get('xl_file')
        if f and f[0] == sig:
            st.download_button("⬇️ Unduh File Excel", f[1], file_name=base + ".xlsx", key="dl_xl",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                               use_container_width=True, on_click="ignore")
    with b2:
        if st.button("🔴 Siapkan PDF", use_container_width=True, key="prep_pdf"):
            with st.spinner("Membuat PDF..."):
                try:
                    ss['pdf_file'] = (sig, build_pdf(s, e, SHOW_USER, scope_label(scope)))
                except Exception as ex:  # noqa: BLE001
                    st.error(f"❌ Gagal membuat PDF: {ex}")
        f = ss.get('pdf_file')
        if f and f[0] == sig:
            st.download_button("⬇️ Unduh File PDF", f[1], file_name=base + ".pdf", key="dl_pdf",
                               mime="application/pdf", use_container_width=True, on_click="ignore")


# ==============================================================================
#  MENU: RIWAYAT  (edit & hapus)
# ==============================================================================
def who_html(r):
    return f" | 👤 {E(SHORT.get(r['pengguna'], r['pengguna']))}" if SHOW_USER else ""


def info_box(top_l, top_r, meta, idtxt):
    return (f"<div class='rowinfo'><div class='rowtop'><span class='rowtitle'>{top_l}</span>"
            f"<span class='rowamt'>{top_r}</span></div><div class='rowmeta'>{meta} "
            f"<span class='rowid'>#{idtxt}</span></div></div>")


def info_tx(r):
    c = "var(--gold-2)" if r['jenis'] == "Pemasukan" else "var(--red)"
    sg = "+" if r['jenis'] == "Pemasukan" else "-"
    rmb = " • Reimburse" if r['reimburse'] == "Ya" else ""
    return info_box(f"{E(r['kategori'])}<span class='rmb'>{rmb}</span>",
                    f"<span style='color:{c};'>{sg}{rp(r['jumlah'])}</span>",
                    f"📅 {r['tanggal'].strftime('%d-%m-%Y')} | 💳 {E(r['wallet'])}{who_html(r)} | "
                    f"{E(r['keterangan']) if r['keterangan'] else '-'}", r['id_transaksi'])


def info_tf(r):
    return info_box(f"<span style='color:var(--red);'>{E(r['dari_wallet'])}</span> → "
                    f"<span style='color:var(--blue);'>{E(r['ke_wallet'])}</span>", rp(r['jumlah']),
                    f"📅 {r['tanggal'].strftime('%d-%m-%Y')}{who_html(r)} | "
                    f"{E(r['keterangan']) if r['keterangan'] else '-'}", r['id_transfer'])


def info_aset(r):
    c = "var(--red)" if r['aksi'] == 'Beli' else "var(--gold-2)" if r['aksi'] == 'Jual' else "var(--blue)"
    return info_box(f"{E(r['jenis_aset'])} • {E(r['aksi'])}", f"<span style='color:{c};'>{rp(r['jumlah'])}</span>",
                    f"📅 {r['tanggal'].strftime('%d-%m-%Y')} | 💳 {E(r['wallet'])}{who_html(r)} | "
                    f"{E(r['keterangan']) if r['keterangan'] else '-'}", r['id_aset'])


def info_utang(r):
    c = "var(--red)" if r['aksi'] == 'Bayar' else "var(--blue)"
    return info_box(f"{E(r['pihak'])} • {E(r['aksi'])}", f"<span style='color:{c};'>{rp(r['jumlah'])}</span>",
                    f"📅 {r['tanggal'].strftime('%d-%m-%Y')} | 💳 {E(r['wallet'])}{who_html(r)} | "
                    f"{E(r['keterangan']) if r['keterangan'] else '-'}", r['id_utang'])


def do_update(table, idcol, id_, sets, msg):
    cols = ", ".join(f"{k}=%s" for k in sets)
    sql, params = f"UPDATE {table} SET {cols} WHERE {idcol}=%s", list(sets.values()) + [id_]
    if not is_admin:
        sql, params = sql + " AND pengguna=%s", params + [me]
    do_write(sql, params, msg)


def do_delete(table, idcol, id_, msg):
    sql, params = f"DELETE FROM {table} WHERE {idcol}=%s", [id_]
    if not is_admin:
        sql, params = sql + " AND pengguna=%s", params + [me]
    do_write(sql, params, msg)


def edit_owner(r, kind, id_):
    if is_admin:
        o = with_val(USERS, r['pengguna'])
        return st.selectbox("Pengguna Uang", o, index=o.index(r['pengguna']), key=f"eo_{kind}_{id_}")
    return me


def edit_tx(r, id_):
    k = "tx"
    with st.form(f"fe_{k}_{id_}"):
        st.markdown(f"<p class='edit-title'>📝 Edit Data #{id_}</p>", unsafe_allow_html=True)
        owner = edit_owner(r, k, id_)
        n_tgl = st.date_input("Tanggal", r['tanggal'], format="DD-MM-YYYY", key=f"et_{k}_{id_}")
        n_jenis = st.selectbox("Jenis", ["Pemasukan", "Pengeluaran"], index=["Pemasukan", "Pengeluaran"].index(r['jenis']),
                               key=f"ej_{k}_{id_}")
        wo = with_val(LIST_WALLET, r['wallet'])
        n_w = st.selectbox("Wallet", wo, index=wo.index(r['wallet']), key=f"ew_{k}_{id_}")
        ko = with_val(ALL_KAT, r['kategori'])
        n_k = st.selectbox("Kategori (sesuaikan dengan Jenis)", ko, index=ko.index(r['kategori']), key=f"ek_{k}_{id_}")
        n_j = st.number_input("Nominal (Rp)", min_value=0, value=int(r['jumlah']), step=1000, key=f"en_{k}_{id_}")
        n_r = st.radio("Reimburse:", ["Tidak", "Ya"], index=1 if r['reimburse'] == "Ya" else 0, horizontal=True,
                       key=f"er_{k}_{id_}")
        n_ket = st.text_input("Keterangan", value=r['keterangan'], key=f"ek2_{k}_{id_}")
        c1, c2 = st.columns(2)
        ok = c1.form_submit_button("Simpan", use_container_width=True)
        no = c2.form_submit_button("Batal", use_container_width=True)
    if no:
        ss[f"edit_{k}"] = None
        st.rerun()
    if ok:
        valid = KAT_PEMASUKAN if n_jenis == "Pemasukan" else KAT_PENGELUARAN
        if n_k not in valid and not (n_jenis == r['jenis'] and n_k == r['kategori']):
            st.error(f"Kategori '{n_k}' tidak cocok dengan jenis {n_jenis}.")
        elif n_j <= 0:
            st.error("Nominal harus lebih dari Rp 0.")
        else:
            ss[f"edit_{k}"] = None
            do_update("transaksi", "id_transaksi", id_,
                      {"pengguna": owner, "tanggal": n_tgl, "jenis": n_jenis, "wallet": n_w, "kategori": n_k,
                       "jumlah": int(n_j), "reimburse": n_r if n_jenis == "Pengeluaran" else "Tidak",
                       "keterangan": n_ket.strip()}, "Data berhasil diperbarui!")


def edit_tf(r, id_):
    k = "tf"
    with st.form(f"fe_{k}_{id_}"):
        st.markdown(f"<p class='edit-title'>📝 Edit Transfer #{id_}</p>", unsafe_allow_html=True)
        owner = edit_owner(r, k, id_)
        n_tgl = st.date_input("Tanggal", r['tanggal'], format="DD-MM-YYYY", key=f"et_{k}_{id_}")
        c1, c2 = st.columns(2)
        do_ = with_val(LIST_WALLET, r['dari_wallet'])
        ko_ = with_val(LIST_WALLET, r['ke_wallet'])
        n_d = c1.selectbox("Dari Wallet", do_, index=do_.index(r['dari_wallet']), key=f"ed_{k}_{id_}")
        n_k = c2.selectbox("Ke Wallet", ko_, index=ko_.index(r['ke_wallet']), key=f"ek_{k}_{id_}")
        n_j = st.number_input("Jumlah Transfer (Rp)", min_value=0, value=int(r['jumlah']), step=1000, key=f"en_{k}_{id_}")
        n_ket = st.text_input("Keterangan", value=r['keterangan'], key=f"ek2_{k}_{id_}")
        b1, b2 = st.columns(2)
        ok = b1.form_submit_button("Simpan", use_container_width=True)
        no = b2.form_submit_button("Batal", use_container_width=True)
    if no:
        ss[f"edit_{k}"] = None
        st.rerun()
    if ok:
        if n_d == n_k:
            st.error("Wallet asal dan tujuan tidak boleh sama.")
        elif n_j <= 0:
            st.error("Jumlah transfer harus lebih dari Rp 0.")
        else:
            ss[f"edit_{k}"] = None
            do_update("transfer", "id_transfer", id_,
                      {"pengguna": owner, "tanggal": n_tgl, "dari_wallet": n_d, "ke_wallet": n_k,
                       "jumlah": int(n_j), "keterangan": n_ket.strip()}, "Transfer berhasil diperbarui!")


def edit_aset(r, id_):
    k = "aset"
    with st.form(f"fe_{k}_{id_}"):
        st.markdown(f"<p class='edit-title'>📝 Edit Aset #{id_}</p>", unsafe_allow_html=True)
        owner = edit_owner(r, k, id_)
        n_tgl = st.date_input("Tanggal", r['tanggal'], format="DD-MM-YYYY", key=f"et_{k}_{id_}")
        jo = with_val(JENIS_ASET, r['jenis_aset'])
        n_ja = st.selectbox("Jenis Aset", jo, index=jo.index(r['jenis_aset']), key=f"ej_{k}_{id_}")
        ao = with_val(AKSI_ASET, r['aksi'])
        n_ak = st.selectbox("Aksi", ao, index=ao.index(r['aksi']), key=f"ea_{k}_{id_}")
        wo = with_val(WALLET_OPT, r['wallet'])
        n_w = st.selectbox("Wallet (isi '-' untuk Penyesuaian Nilai)", wo, index=wo.index(r['wallet']), key=f"ew_{k}_{id_}")
        n_j = st.number_input("Nominal (Rp; minus hanya untuk Penyesuaian)", value=int(r['jumlah']), step=1000,
                              key=f"en_{k}_{id_}")
        n_ket = st.text_input("Keterangan", value=r['keterangan'], key=f"ek2_{k}_{id_}")
        c1, c2 = st.columns(2)
        ok = c1.form_submit_button("Simpan", use_container_width=True)
        no = c2.form_submit_button("Batal", use_container_width=True)
    if no:
        ss[f"edit_{k}"] = None
        st.rerun()
    if ok:
        if n_ak == "Penyesuaian Nilai":
            n_w = "-"
            err = "Nominal penyesuaian tidak boleh 0." if n_j == 0 else None
        else:
            err = ("Nominal harus lebih dari Rp 0." if n_j <= 0 else
                   "Pilih wallet untuk Beli/Jual." if n_w == "-" else None)
        if err:
            st.error(err)
        else:
            ss[f"edit_{k}"] = None
            do_update("aset", "id_aset", id_,
                      {"pengguna": owner, "tanggal": n_tgl, "jenis_aset": n_ja, "aksi": n_ak, "wallet": n_w,
                       "jumlah": int(n_j), "keterangan": n_ket.strip()}, "Aset berhasil diperbarui!")


def edit_utang(r, id_):
    k = "utang"
    with st.form(f"fe_{k}_{id_}"):
        st.markdown(f"<p class='edit-title'>📝 Edit Utang #{id_}</p>", unsafe_allow_html=True)
        owner = edit_owner(r, k, id_)
        n_tgl = st.date_input("Tanggal", r['tanggal'], format="DD-MM-YYYY", key=f"et_{k}_{id_}")
        n_p = st.text_input("Nama Pihak", value=r['pihak'], key=f"ep_{k}_{id_}")
        ao = with_val(AKSI_UTANG, r['aksi'])
        n_ak = st.selectbox("Aksi", ao, index=ao.index(r['aksi']), key=f"ea_{k}_{id_}")
        wo = with_val(WALLET_OPT, r['wallet'])
        n_w = st.selectbox("Wallet (isi '-' untuk Utang Lama)", wo, index=wo.index(r['wallet']), key=f"ew_{k}_{id_}")
        n_j = st.number_input("Nominal (Rp)", min_value=0, value=int(r['jumlah']), step=1000, key=f"en_{k}_{id_}")
        n_ket = st.text_input("Keterangan", value=r['keterangan'], key=f"ek2_{k}_{id_}")
        c1, c2 = st.columns(2)
        ok = c1.form_submit_button("Simpan", use_container_width=True)
        no = c2.form_submit_button("Batal", use_container_width=True)
    if no:
        ss[f"edit_{k}"] = None
        st.rerun()
    if ok:
        if n_ak == "Utang Lama":
            n_w = "-"
        err = ("Nama pihak wajib diisi." if not n_p.strip() else
               "Nominal harus lebih dari Rp 0." if n_j <= 0 else
               "Pilih wallet untuk Pinjam/Bayar." if (n_ak != "Utang Lama" and n_w == "-") else None)
        if err:
            st.error(err)
        else:
            ss[f"edit_{k}"] = None
            do_update("utang", "id_utang", id_,
                      {"pengguna": owner, "tanggal": n_tgl, "pihak": n_p.strip(), "aksi": n_ak, "wallet": n_w,
                       "jumlah": int(n_j), "keterangan": n_ket.strip()}, "Utang berhasil diperbarui!")


def render_list(kind, df, idcol, table, info_fn, edit_fn, label):
    """Daftar baris + tombol edit/hapus. Hanya PAGE baris pertama yang digambar (cepat)."""
    lim, ek, dk = f"lim_{kind}", f"edit_{kind}", f"del_{kind}"
    ss.setdefault(lim, PAGE)
    ss.setdefault(ek, None)
    ss.setdefault(dk, None)
    if df.empty:
        empty_box("🔍", "Tidak ada yang cocok", "Coba ubah kata kunci pencarian atau rentang tanggal di atas.")
        return
    for r in df.head(ss[lim]).to_dict('records'):
        id_ = int(r[idcol])
        with st.container(key=f"row_{kind}_{id_}"):
            c1, c2, c3 = st.columns([5, 1, 1])
            c1.markdown(info_fn(r), unsafe_allow_html=True)
            if c2.button("📝", key=f"be_{kind}_{id_}", use_container_width=True, help="Edit"):
                ss[ek] = None if ss[ek] == id_ else id_
                ss[dk] = None
                st.rerun()
            if c3.button("🗑️", key=f"bd_{kind}_{id_}", use_container_width=True, help="Hapus"):
                ss[dk] = None if ss[dk] == id_ else id_
                ss[ek] = None
                st.rerun()
        if ss[ek] == id_:
            edit_fn(r, id_)
        if ss[dk] == id_:
            st.markdown(f"<div class='warnbox'>Hapus {label} <b>#{id_} ({rp(r['jumlah'])})</b>?</div>", unsafe_allow_html=True)
            d1, d2 = st.columns(2)
            if d1.button("🔴 Ya, Hapus", key=f"by_{kind}_{id_}", use_container_width=True):
                ss[dk] = None
                do_delete(table, idcol, id_, f"{label.capitalize()} telah dihapus!")
            if d2.button("Batal", key=f"bn_{kind}_{id_}", use_container_width=True):
                ss[dk] = None
                st.rerun()
    if len(df) > ss[lim]:
        if st.button(f"⬇️ Tampilkan {PAGE} lagi ({ss[lim]} dari {len(df)})", key=f"more_{kind}", use_container_width=True):
            ss[lim] += PAGE
            st.rerun()


def filter_block(kind, df, search_cols, placeholder):
    """Pencarian + rentang tanggal. Mengembalikan df terfilter dan placeholder total."""
    cari = st.text_input(placeholder, key=f"cari_{kind}")
    box = st.empty()
    d0 = df['tanggal'].min() if not df.empty else _today
    d1 = df['tanggal'].max() if not df.empty else _today
    with st.container(key=f"dates_{kind}"):
        c1, c2 = st.columns(2)
        a = c1.date_input("Dari", d0, key=f"rw_{kind}_dari", format="DD-MM-YYYY")
        b = c2.date_input("Sampai", d1, key=f"rw_{kind}_sampai", format="DD-MM-YYYY")
    x = in_range(df, a, b)
    if cari and not x.empty:
        m = pd.Series(False, index=x.index)
        for c in search_cols:
            m |= x[c].str.contains(cari, case=False, na=False, regex=False)
        x = x[m]
    st.markdown("<hr style='border-top:1px solid rgba(139,0,0,.15); margin:10px 0;'>", unsafe_allow_html=True)
    return x, box


def view_riwayat():
    title("📋 Riwayat Buku Kas")
    sub = st.radio("Jenis riwayat", ["💸 Transaksi", "🔄 Transfer", "🪙 Aset", "📑 Utang"], horizontal=True,
                   key="riwayat_sub", label_visibility="collapsed")
    if sub == "💸 Transaksi":
        x, box = filter_block("tx", df_t, ['kategori', 'keterangan', 'wallet'], "🔍 Cari Kategori / Keterangan / Wallet:")
        tm, tk = total(x, jenis='Pemasukan'), total(x, jenis='Pengeluaran')
        nc = "var(--gold-2)" if tm - tk >= 0 else "var(--red)"
        box.markdown(
            "<div style='display:flex; justify-content:space-between; gap:6px; font-size:11px; padding:4px 2px 8px 2px;'>"
            f"<span style='white-space:nowrap;'><span style='color:var(--muted);'>Masuk</span> <b style='color:var(--gold-2);'>{rp(tm)}</b></span>"
            f"<span style='white-space:nowrap;'><span style='color:var(--muted);'>Keluar</span> <b style='color:var(--red);'>{rp(tk)}</b></span>"
            f"<span style='white-space:nowrap;'><span style='color:var(--muted);'>Net</span> <b style='color:{nc};'>{rp(tm - tk)}</b></span></div>",
            unsafe_allow_html=True)
        render_list("tx", x, 'id_transaksi', 'transaksi', info_tx, edit_tx, "transaksi")
    elif sub == "🔄 Transfer":
        x, box = filter_block("tf", df_tf, ['dari_wallet', 'ke_wallet', 'keterangan'], "🔍 Cari Wallet / Keterangan:")
        box.markdown(f"<div style='text-align:right; font-size:11px; padding:4px 2px 8px 2px;'><span style='color:var(--muted);'>Total</span> "
                     f"<b style='color:var(--gold-2);'>{rp(total(x))}</b></div>", unsafe_allow_html=True)
        render_list("tf", x, 'id_transfer', 'transfer', info_tf, edit_tf, "transfer")
    elif sub == "🪙 Aset":
        x, box = filter_block("aset", df_a, ['jenis_aset', 'aksi', 'keterangan', 'wallet'], "🔍 Cari Aset / Keterangan:")
        box.markdown(
            "<div style='display:flex; justify-content:space-between; gap:6px; font-size:11px; padding:4px 2px 8px 2px;'>"
            f"<span>Beli <b>{rp(total(x, aksi='Beli'))}</b></span><span>Jual <b>{rp(total(x, aksi='Jual'))}</b></span>"
            f"<span>Penyesuaian <b>{rp(total(x, aksi='Penyesuaian Nilai'))}</b></span></div>", unsafe_allow_html=True)
        render_list("aset", x, 'id_aset', 'aset', info_aset, edit_aset, "catatan aset")
    else:
        x, box = filter_block("utang", df_u, ['pihak', 'aksi', 'keterangan', 'wallet'], "🔍 Cari Pihak / Keterangan:")
        box.markdown(
            "<div style='display:flex; justify-content:space-between; gap:6px; font-size:11px; padding:4px 2px 8px 2px;'>"
            f"<span>Pinjam <b>{rp(total(x, aksi='Pinjam'))}</b></span><span>Bayar <b>{rp(total(x, aksi='Bayar'))}</b></span>"
            f"<span>Lama <b>{rp(total(x, aksi='Utang Lama'))}</b></span></div>", unsafe_allow_html=True)
        render_list("utang", x, 'id_utang', 'utang', info_utang, edit_utang, "catatan utang")


# ==============================================================================
#  MENU: REKAP
# ==============================================================================
def view_rekap():
    import plotly.express as px
    title("📊 Rekap Pemasukan, Pengeluaran, Harta & Utang")
    if df_t.empty and df_a.empty and df_u.empty:
        empty_box("📊", "Belum ada data", "Tambahkan transaksi atau aset dulu untuk melihat rekap.")
        return
    with st.container(key="dates_rekap"):
        c1, c2 = st.columns(2)
        s = c1.date_input("Dari", _m1, key="rk_awal", format="DD-MM-YYYY")
        e = c2.date_input("Sampai", _today, key="rk_akhir", format="DD-MM-YYYY")
    if s > e:
        st.error("Tanggal mulai tidak boleh setelah tanggal akhir.")
        return
    dfp = in_range(df_t, s, e)
    tm, tk = total(dfp, jenis='Pemasukan'), total(dfp, jenis='Pengeluaran')
    st.markdown(f"<div style='padding:5px 0; font-size:11px; border-bottom:1px solid var(--line); margin-bottom:10px;'>"
                f"🟢 <b>Masuk:</b> <span style='color:var(--gold-2);'>{rp(tm)}</span> | "
                f"🔴 <b>Keluar:</b> <span style='color:var(--red);'>{rp(tk)}</span> | "
                f"<b>Net:</b> {rp(tm - tk)}</div>", unsafe_allow_html=True)

    t1, t2, t3, t4 = st.tabs(["💳 Wallet", "🗂️ Kategori", "🔄 Reimburse", "🏦 Harta & Utang"])
    with t1:
        if dfp.empty:
            empty_box("📭", "Belum ada transaksi pada periode ini", "Sesuaikan rentang tanggal di atas.")
        else:
            g = dfp.groupby(['wallet', 'jenis'])['jumlah'].sum().unstack(fill_value=0)
            for w_, r in g.iterrows():
                st.markdown(f"<p style='margin:0; font-size:11px;'>• <b>{E(w_)}</b>: <span style='color:var(--gold-2);'>"
                            f"+{int(r.get('Pemasukan', 0)):,}</span> | <span style='color:var(--red);'>"
                            f"-{int(r.get('Pengeluaran', 0)):,}</span></p>", unsafe_allow_html=True)
    with t2:
        if dfp.empty:
            empty_box("📭", "Belum ada transaksi pada periode ini", "Sesuaikan rentang tanggal di atas.")
        else:
            g = dfp.groupby(['kategori', 'jenis'])['jumlah'].sum().reset_index().sort_values('jumlah', ascending=False)
            for r in g.itertuples(index=False):
                col = "var(--gold-2)" if r.jenis == 'Pemasukan' else "var(--red)"
                st.markdown(f"<p style='margin:0; font-size:11px;'>• [{r.jenis[:3]}] {E(r.kategori)}: "
                            f"<b style='color:{col};'>{rp(r.jumlah)}</b></p>", unsafe_allow_html=True)
            subtitle("📊 Tren Pengeluaran")
            dk = dfp[dfp['jenis'] == 'Pengeluaran'].groupby('kategori')['jumlah'].sum().reset_index()
            if dk.empty:
                empty_box("💸", "Belum ada pengeluaran pada periode ini")
            else:
                dk = dk.sort_values('jumlah', ascending=False)
                dk['mini'] = dk['kategori'].apply(lambda t: t[:10] + "..." if len(t) > 12 else t)
                fig = px.bar(dk, x='mini', y='jumlah', text='jumlah', color='kategori',
                             color_discrete_sequence=(DARK_PALETTE if ss.get("ui_dark") else BRAND_PALETTE))
                fig.update_layout(xaxis_title=None, yaxis_title=None, margin=dict(t=5, b=25, l=5, r=5), height=240,
                                  showlegend=False, paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                                  font=dict(size=10, color=chart_ink()),
                                  xaxis=dict(tickangle=-30, tickfont=dict(size=9, color=chart_ink()), automargin=True),
                                  yaxis=dict(tickfont=dict(size=9, color=chart_ink()), gridcolor='rgba(148,163,184,.15)'))
                fig.update_traces(texttemplate='%{text:,.0f}', textposition='inside', insidetextanchor='middle',
                                  textfont=dict(size=9, color='#111827' if ss.get("ui_dark") else 'white'))
                st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False})
    with t3:
        dfe = dfp[dfp['jenis'] == 'Pengeluaran'] if not dfp.empty else dfp
        st.markdown(f"<p style='margin:0; font-size:11px;'>• <b>Reimburse (Ya):</b> <b style='color:var(--red);'>"
                    f"{rp(total(dfe, reimburse='Ya'))}</b></p>"
                    f"<p style='margin:0; font-size:11px;'>• <b>Pribadi (Tidak):</b> {rp(total(dfe, reimburse='Tidak'))}</p>",
                    unsafe_allow_html=True)
    with t4:
        p = compute_positions(df_t, df_tf, df_a, df_u, as_of=e)
        st.caption(f"Posisi per {e.strftime('%d-%m-%Y')}")
        comp = pd.DataFrame({"Jenis": ["Cash", "Emas", "Tabungan Bank", "Investasi"],
                             "Nilai": [p['cash'], p['emas'], p['bank'], p['invest']]})
        comp = comp[comp['Nilai'] > 0]
        if not comp.empty:
            fig = px.pie(comp, values='Nilai', names='Jenis', hole=.55,
                         color_discrete_sequence=(DARK_PALETTE if ss.get("ui_dark") else BRAND_PALETTE)[:4])
            fig.update_traces(textinfo='percent+label', textfont=dict(size=10, color=chart_ink()))
            fig.update_layout(margin=dict(t=5, b=5, l=5, r=5), height=230, showlegend=False,
                              paper_bgcolor='rgba(0,0,0,0)', font=dict(color=chart_ink()))
            st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False})
        st.markdown(f"<p style='margin:0; font-size:11px;'>• <b>Total Harta:</b> {rp(p['harta'])}</p>"
                    f"<p style='margin:0; font-size:11px;'>• <b>Total Utang:</b> <span style='color:var(--red);'>{rp(p['utang'])}</span></p>"
                    f"<p style='margin:0; font-size:11px;'>• <b>Harta Bersih:</b> {rp(p['net'])}</p>", unsafe_allow_html=True)
        exp = balance_check(df_t, df_a, df_u, as_of=e)
        if exp == p['net']:
            st.success("✅ Seimbang: Harta bersih = Pemasukan − Pengeluaran + Penyesuaian Aset − Utang Lama.")
        else:
            st.warning(f"⚠️ Tidak seimbang. Selisih {rp(p['net'] - exp)}. Periksa wallet yang tidak dikenal.")


# ==============================================================================
#  MENU: WALLET
# ==============================================================================
def chip(lbl, v):
    tc = "var(--red)" if v < 0 else "var(--ink)"
    return (f"<div class='chip'><span class='chip-l'>{E(lbl)}</span> "
            f"<span class='chip-v' style='color:{tc};'>{rp(v)}</span></div>")


def view_wallet():
    title("💳 Harta, Wallet & Utang")
    w = pos['wallet']
    rinci = pos.get('aset_rinci', {})
    subtitle(f"Cash & Dompet Digital — {rp(pos['cash'])}")
    st.markdown("<div class='chips'>" + "".join(chip(k, v) for k, v in w.items() if k not in BANK_WALLETS) + "</div>",
                unsafe_allow_html=True)
    subtitle(f"Tabungan Bank & Deposito — {rp(pos['bank'])}")
    bank_chips = "".join(chip(k, v) for k, v in w.items() if k in BANK_WALLETS)
    if rinci.get('Deposito', 0):
        bank_chips += chip("Deposito", rinci["Deposito"])
    st.markdown("<div class='chips'>" + bank_chips + "</div>", unsafe_allow_html=True)
    subtitle("Emas & Investasi")
    inv_parts = chip("Emas", pos['emas'])
    for k in ("Reksadana", "Saham", "Koin Crypto", "Investasi Lainnya"):
        if rinci.get(k, 0):
            inv_parts += chip(k, rinci[k])
    st.markdown("<div class='chips'>" + inv_parts + "</div>", unsafe_allow_html=True)
    subtitle(f"Utang — {rp(pos['utang'])}")
    aktif = {k: v for k, v in pos['utang_pihak'].items() if v != 0}
    if aktif:
        st.markdown("<div class='chips'>" + "".join(chip(k, -v) for k, v in aktif.items()) + "</div>", unsafe_allow_html=True)
    else:
        st.caption("Tidak ada utang berjalan. 🎉")
    st.markdown(f"<div style='margin-top:10px; font-size:11px;'><b>Total Harta:</b> {rp(pos['harta'])} &nbsp;|&nbsp; "
                f"<b>Harta Bersih:</b> {rp(pos['net'])}</div>", unsafe_allow_html=True)


# ==============================================================================
#  ROUTER
# ==============================================================================
_menu = ss.menu_aktif
if _menu == 'tambah':
    view_tambah()
elif _menu == 'unduh':
    view_unduh()
elif _menu == 'riwayat':
    view_riwayat()
elif _menu == 'rekap':
    view_rekap()
elif _menu == 'wallet':
    view_wallet()
else:
    empty_box("👆", "Belum ada menu yang dibuka", "Pilih salah satu menu di atas untuk mulai mencatat.")
