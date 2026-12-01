
import os
import pandas as pd
from flask import Flask, render_template, jsonify, request, Response

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


# ==========================================
# LOAD DATA
# ==========================================

def load_csv(filename):
    file_path = os.path.join(BASE_DIR, filename)

    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File tidak ditemukan: {filename}")

    return pd.read_csv(file_path)


# ==========================================
# VALIDATION DATA
# ==========================================

def get_validation_data():
    df = load_csv("hasil_validasi_mape.csv")

    if "MAPE (%)" not in df.columns:
        raise ValueError(
            "Kolom 'MAPE (%)' tidak ditemukan dalam hasil_validasi_mape.csv"
        )

    df["MAPE (%)"] = pd.to_numeric(
        df["MAPE (%)"], errors="coerce"
    )

    df = df.dropna(subset=["MAPE (%)"]).copy()

    # Mencari kolom nama variabel secara otomatis
    variable_candidates = [
        "Variabel", "variabel", "Variable",
        "variable", "Nama Variabel", "nama_variabel"
    ]

    variable_column = next(
        (col for col in variable_candidates if col in df.columns),
        None
    )

    if variable_column is None:
        variable_column = next(
            (col for col in df.columns if col != "MAPE (%)"),
            None
        )

    if variable_column:
        variables = df[variable_column].astype(str).tolist()
    else:
        variables = [
            f"Variabel {i+1}" for i in range(len(df))
        ]

    mape_values = df["MAPE (%)"].astype(float).tolist()

    hasil_tabel = []

    for i, (_, row) in enumerate(df.iterrows()):
        hasil_tabel.append({
            "variabel": variables[i],
            "mape": float(row["MAPE (%)"]),
            "kategori": (
                "Sangat Baik" if row["MAPE (%)"] < 10
                else "Baik" if row["MAPE (%)"] < 20
                else "Cukup" if row["MAPE (%)"] < 50
                else "Kurang"
            )
        })

    statistik_validasi = {
        "rata_rata": float(df["MAPE (%)"].mean()),
        "terendah": float(df["MAPE (%)"].min()),
        "tertinggi": float(df["MAPE (%)"].max()),
        "jumlah_variabel": len(df)
    }

    grafik_validasi = {
        "variabel": variables,
        "mape": mape_values
    }

    return statistik_validasi, grafik_validasi, hasil_tabel


# ==========================================
# DASHBOARD
# ==========================================

@app.route("/")
def dashboard():

    df_hist = load_csv("data_model_final_2020_2025.csv")
    df_proyeksi = load_csv("hasil_proyeksi_ikan_2026_2035.csv")
    df_skenario = load_csv("hasil_analisis_skenario.csv")

    statistik_validasi, _, _ = get_validation_data()

    data_terakhir = df_hist.iloc[-1]

    statistik = {
        "tahun_terakhir": int(data_terakhir["tahun"]),
        "produksi": float(data_terakhir["produksi_ikan_total_ton"]),
        "tangkap": float(data_terakhir["tangkap_ton"]),
        "budidaya": float(data_terakhir["budidaya_ikan_tanpa_rl_ton"]),
        "rata_rata_mape": statistik_validasi["rata_rata"],
        "tahun_awal": int(df_hist["tahun"].min()),
        "tahun_akhir": int(df_proyeksi["tahun"].max())
    }

    grafik_historis = {
        "tahun": df_hist["tahun"].astype(int).tolist(),
        "tangkap": df_hist["tangkap_ton"].tolist(),
        "budidaya": df_hist["budidaya_ikan_tanpa_rl_ton"].tolist()
    }

    grafik_proyeksi = {
        "tahun": df_proyeksi["tahun"].astype(int).tolist(),
        "baseline": df_proyeksi["neraca_baseline"].tolist(),
        "budidaya": df_proyeksi["budidaya_ikan_tanpa_rl_ton"].tolist(),
        "skenario_5": df_proyeksi["neraca_5"].tolist(),
        "skenario_10": df_proyeksi["neraca_10"].tolist()
    }

    grafik_skenario = {
        "tahun": df_skenario["tahun"].astype(int).tolist(),
        "baseline": df_skenario["neraca_baseline"].tolist(),
        "skenario_5": df_skenario["neraca_5"].tolist(),
        "skenario_10": df_skenario["neraca_10"].tolist()
    }

    return render_template(
        "index.html",
        statistik=statistik,
        grafik_historis=grafik_historis,
        grafik_proyeksi=grafik_proyeksi,
        grafik_skenario=grafik_skenario
    )


# ==========================================
# HALAMAN MODEL SISTEM
# ==========================================

@app.route("/model")
def model():
    return render_template("model.html")


# ==========================================
# HALAMAN VALIDASI MODEL
# ==========================================

@app.route("/validasi")
def validasi():

    try:
        statistik_validasi, grafik_validasi, hasil_tabel = (
            get_validation_data()
        )

        return render_template(
            "validasi.html",
            statistik=statistik_validasi,
            grafik=grafik_validasi,
            hasil=hasil_tabel
        )

    except Exception as e:
        return f"Gagal memuat halaman validasi: {str(e)}", 500


# ==========================================
# SIMULATION CALCULATION
# ==========================================

def calculate_simulation(growth):

    df = load_csv("hasil_proyeksi_ikan_2026_2035.csv")

    growth = max(0, min(float(growth), 30))

    df["tambahan_budidaya_ton"] = (
        df["budidaya_ikan_tanpa_rl_ton"] * growth / 100
    )

    df["neraca_simulasi_ton"] = (
        df["neraca_baseline"] + df["tambahan_budidaya_ton"]
    )

    df["peningkatan_juta_ton"] = (
        df["tambahan_budidaya_ton"] / 1_000_000
    )

    df["neraca_juta_ton"] = (
        df["neraca_simulasi_ton"] / 1_000_000
    )

    return df, growth


# ==========================================
# API SIMULASI
# ==========================================

@app.route("/api/simulasi")
def api_simulasi():

    try:
        growth = float(request.args.get("growth", 15))

        if not 0 <= growth <= 30:
            return jsonify({
                "error": "Persentase harus antara 0 sampai 30."
            }), 400

        df, growth = calculate_simulation(growth)

        hasil = {
            "growth": growth,

            "tahun": df["tahun"].astype(int).tolist(),

            "baseline": (
                df["neraca_baseline"] / 1_000_000
            ).tolist(),

            "simulasi": df["neraca_juta_ton"].tolist(),

            "tambahan": df["peningkatan_juta_ton"].tolist(),

            "neraca_akhir": float(
                df["neraca_juta_ton"].iloc[-1]
            ),

            "tambahan_awal": float(
                df["peningkatan_juta_ton"].iloc[0]
            ),

            "rata_rata_dampak": float(
                df["peningkatan_juta_ton"].mean()
            ),

            "status": (
                "Surplus"
                if df["neraca_juta_ton"].iloc[-1] >= 0
                else "Defisit"
            )
        }

        return jsonify(hasil)

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ==========================================
# DOWNLOAD HASIL SIMULASI
# ==========================================

@app.route("/download-simulasi")
def download_simulasi():

    try:
        growth = float(request.args.get("growth", 15))

        if not 0 <= growth <= 30:
            return "Persentase harus antara 0 sampai 30.", 400

        df, growth = calculate_simulation(growth)

        hasil = df[[
            "tahun",
            "neraca_baseline",
            "budidaya_ikan_tanpa_rl_ton",
            "tambahan_budidaya_ton",
            "neraca_simulasi_ton"
        ]].copy()

        hasil.columns = [
            "Tahun",
            "Neraca Baseline (Ton)",
            "Produksi Budidaya (Ton)",
            "Tambahan Budidaya (Ton)",
            "Neraca Simulasi (Ton)"
        ]

        csv_data = hasil.to_csv(index=False)

        return Response(
            csv_data,
            mimetype="text/csv",
            headers={
                "Content-Disposition":
                f"attachment; filename=hasil_simulasi_{growth:g}persen.csv"
            }
        )

    except Exception as e:
        return str(e), 500


# ==========================================
# RUN APPLICATION
# ==========================================

if __name__ == "__main__":
    app.run(debug=True)
