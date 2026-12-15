import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime
import pytz

st.set_page_config(
    page_title="Dashboard WIP Finishing",
    page_icon="📊",
    layout="wide"
)

SPREADSHEET_ID = "1Mfb4gXbdpWGoHhBGh4c90uVhRlOLXbJe3wGTMgBvEhs"

BULAN_ID = {
    1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr",
    5: "Mei", 6: "Jun", 7: "Jul", 8: "Agu",
    9: "Sep", 10: "Okt", 11: "Nov", 12: "Des"
}

def get_today_sheet_name():
    tz = pytz.timezone("Asia/Jakarta")
    now = datetime.now(tz)
    return f"{now.day} {BULAN_ID[now.month]}"

@st.cache_resource
def init_gspread():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets.readonly",
        "https://www.googleapis.com/auth/drive.readonly"
    ]

    # 1. Coba pakai Streamlit Secrets jika tersedia
    try:
        if "gcp_service_account" in st.secrets:
            creds_dict = dict(st.secrets["gcp_service_account"])
            creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
            return gspread.authorize(creds)
    except Exception:
        pass

    # 2. Fallback jika dijalankan di Google Colab (bukan Streamlit Cloud)
    try:
        from google.colab import auth
        from google.auth import default
        auth.authenticate_user()
        creds, _ = default()
        return gspread.authorize(creds)
    except Exception as e:
        st.error(
            "Kredensial Google Sheets belum ditemukan. "
            "Jika di Streamlit Cloud, isi `[gcp_service_account]` pada **Settings > Secrets**."
        )
        st.exception(e)
        st.stop()

@st.cache_data(ttl=60)
def load_sheet_raw_data(sheet_name):
    client = init_gspread()
    sh = client.open_by_key(SPREADSHEET_ID)
    worksheet = sh.worksheet(sheet_name)
    all_values = worksheet.get_all_values()
    return all_values, [ws.title for ws in sh.worksheets()]

def style_wip_table(df):
    def highlight_rows(row):
        row_str = " ".join(str(v) for v in row.values).upper()
        if "TOTAL WIP FINISH" in row_str or "TOTAL PO/PU PROCESS" in row_str:
            return ["background-color: #ffd966; font-weight: bold; color: black"] * len(row)
        elif "TOTAL" in row_str:
            return ["background-color: #fff2cc; font-weight: bold; color: black"] * len(row)
        elif "BARANG FINISH" in row_str:
            return ["background-color: #d9ead3; font-weight: bold; color: black"] * len(row)
        elif "NO" in str(row.iloc[0]).upper() and "PROSES" in str(row.iloc[1]).upper():
            return ["background-color: #cfe2f3; font-weight: bold; color: black"] * len(row)
        return [""] * len(row)

    return df.style.apply(highlight_rows, axis=1)

def main():
    default_sheet = get_today_sheet_name()

    with st.sidebar:
        st.header("⚙️ Pengaturan Sheet")
        mode_tanggal = st.radio(
            "Mode Pemilihan Sheet:",
            ["Otomatis (Tanggal Hari Ini)", "Pilih Manual"],
            index=0
        )
        if st.button("🔄 Refresh Data Sekarang"):
            st.cache_data.clear()
            st.rerun()

    client = init_gspread()
    sh = client.open_by_key(SPREADSHEET_ID)
    available_sheets = [ws.title for ws in sh.worksheets()]

    if mode_tanggal == "Otomatis (Tanggal Hari Ini)":
        target_sheet = default_sheet
        if target_sheet not in available_sheets:
            st.warning(
                f"Sheet untuk hari ini (**{target_sheet}**) belum ditemukan. "
                f"Menampilkan sheet pertama yang tersedia (**{available_sheets[0]}**)."
            )
            target_sheet = available_sheets[0]
    else:
        default_idx = available_sheets.index(default_sheet) if default_sheet in available_sheets else 0
        target_sheet = st.sidebar.selectbox("Pilih Nama Sheet:", available_sheets, index=default_idx)

    raw_data, _ = load_sheet_raw_data(target_sheet)
    if not raw_data:
        st.warning("Sheet kosong.")
        return

    max_cols = max(len(r) for r in raw_data)
    padded_data = [r + [""] * (max_cols - len(r)) for r in raw_data]
    df_full = pd.DataFrame(padded_data)

    date_val = df_full.iloc[1, 1] if len(df_full) > 1 and max_cols > 1 else target_sheet
    time_val = df_full.iloc[2, 1] if len(df_full) > 2 and max_cols > 1 else "-"

    st.title(f"📋 WIP FINISHING — Sheet: {target_sheet}")
    col_info1, col_info2, col_info3 = st.columns(3)
    col_info1.metric("📅 Date (Sheet)", date_val if date_val else target_sheet)
    col_info2.metric("⏰ Time Update", time_val if time_val else "-")
    col_info3.metric("📄 Active Tab", target_sheet)

    st.divider()

    tab_gabungan, tab_terpisah = st.tabs([
        "🖥️ Tampilan Persis Sheet (Kiri & Kanan)",
        "📑 Tampilan Per Blok Tabel"
    ])

    with tab_gabungan:
        col_kiri, col_kanan = st.columns([1.35, 1])

        with col_kiri:
            st.subheader("1. Data WIP Finishing & Barang Finish")
            df_left = df_full.iloc[3:, :11].copy()
            headers_left = [
                "NO", "PROSES", "No. PO", "COLOUR", "S/G",
                "GRADE", "THICKNESS", "SIZE", "LBR", "SF", "KET"
            ]
            df_left.columns = headers_left
            df_left = df_left.iloc[2:].reset_index(drop=True)
            df_left = df_left[df_left.apply(lambda r: any(str(x).strip() != "" for x in r), axis=1)]

            st.dataframe(
                style_wip_table(df_left),
                use_container_width=True,
                height=850,
                hide_index=True
            )

        with col_kanan:
            st.subheader("2. Summary PO/PU per Article")
            if max_cols >= 26:
                df_right = df_full.iloc[4:, 12:26].copy()
                headers_right = [
                    str(h).strip() if str(h).strip() != "" else f"Col_{i}"
                    for i, h in enumerate(df_right.iloc[0])
                ]
                df_right.columns = headers_right
                df_right = df_right.iloc[1:].reset_index(drop=True)
                df_right = df_right[df_right.apply(lambda r: any(str(x).strip() != "" for x in r), axis=1)]

                st.dataframe(
                    style_wip_table(df_right),
                    use_container_width=True,
                    height=850,
                    hide_index=True
                )
            else:
                st.info("Kolom Summary Article (M-Z) tidak ditemukan pada sheet ini.")

    with tab_terpisah:
        split_idx = None
        for idx, row in df_left.iterrows():
            if "BARANG FINISH" in " ".join(str(v) for v in row.values).upper():
                split_idx = idx
                break

        if split_idx is not None:
            df_wip_only = df_left.iloc[:split_idx].copy()
            df_finish_only = df_left.iloc[split_idx + 2:].copy()
            df_finish_only.columns = [
                "NO", "TGL KIRIM", "No. PO", "COLOUR", "S/G",
                "GRADE", "THICKNESS", "SIZE", "LBR", "SF", "KET"
            ]

            st.subheader("A. Tabel WIP Finishing")
            st.dataframe(style_wip_table(df_wip_only), use_container_width=True, height=550, hide_index=True)

            st.subheader("B. Tabel Barang Finish (Reproses / Embos)")
            st.dataframe(style_wip_table(df_finish_only), use_container_width=True, height=350, hide_index=True)
        else:
            st.dataframe(style_wip_table(df_left), use_container_width=True, height=700, hide_index=True)

if __name__ == "__main__":
    main()
