"""
SmartFinance AI — PostgreSQL Data Bridge (v3-fixed)

PERUBAHAN v3 (perbaikan):
  - Query disesuaikan dengan skema database Express backend:
      transaksi   → transactions
      tanggal     → transaction_date
      jumlah      → amount
      tipe        → type
      'pemasukan' → 'income'
      'pengeluaran'→ 'expense'
      u.id::text  → u.id (sudah UUID)
      kategori    → category_name (JOIN ke tabel categories)
  - user_id di backend adalah UUID, bukan integer
  - Query top_transactions mengambil nama deskripsi aktual (description field)
  - CATEGORY_MAP diperluas untuk handle nama kategori Indonesia dari backend

Jalankan:
  python postgres_bridge.py

Import ke backend Node.js — lihat backend_example_nodejs.js
"""

import os
import json
import logging
from datetime import datetime
from typing import Optional

import httpx
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("smartfinance.bridge")

# ── Konfigurasi ────────────────────────────────────────────────────────────
DB_CONFIG = {
    "host":     os.getenv("DB_HOST", "localhost"),
    "port":     int(os.getenv("DB_PORT", "5432")),
    "dbname":   os.getenv("DB_NAME", "smartfinance_db"),
    "user":     os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", ""),
}

CLASSIFY_API_URL       = os.getenv("CLASSIFY_API_URL", "http://localhost:8002")
SMARTFINANCE_API_KEY   = os.getenv("SMARTFINANCE_API_KEY", "")
API_HEADERS            = {"X-API-Key": SMARTFINANCE_API_KEY} if SMARTFINANCE_API_KEY else {}

BULAN_INDONESIA = {
    1: "Januari",  2: "Februari", 3: "Maret",   4: "April",
    5: "Mei",      6: "Juni",     7: "Juli",     8: "Agustus",
    9: "September",10: "Oktober", 11: "November",12: "Desember",
}

# Mapping nama kategori dari DB backend → field API SmartFinance
# Nama kategori di backend menggunakan format Indonesia snake_case (setelah fix migrate.js)
CATEGORY_MAP = {
    # Format Indonesia (nama di DB setelah fix)
    "makanan_minuman":    "expense_makanan_minuman",
    "transportasi":       "expense_transportasi",
    "hiburan":            "expense_hiburan",
    "belanja_online":     "expense_belanja_online",
    "tagihan_utilitas":   "expense_tagihan_utilitas",
    "kesehatan":          "expense_kesehatan",
    "pendidikan":         "expense_pendidikan",
    "tabungan_investasi": "expense_tabungan_investasi",
    "lainnya":            None,  # tidak dipakai sebagai fitur AI
    # Fallback format Inggris (jika DB belum dimigrasikan)
    "food":           "expense_makanan_minuman",
    "transport":      "expense_transportasi",
    "entertainment":  "expense_hiburan",
    "lifestyle":      "expense_hiburan",
    "shopping":       "expense_belanja_online",
    "bills":          "expense_tagihan_utilitas",
    "utilities":      "expense_tagihan_utilitas",
    "subscription":   "expense_tagihan_utilitas",
    "health":         "expense_kesehatan",
    "education":      "expense_pendidikan",
    "savings":        "expense_tabungan_investasi",
    "investment":     "expense_tabungan_investasi",
    "other":          None,
}


# ── Koneksi Database ───────────────────────────────────────────────────────
def get_connection():
    return psycopg2.connect(**DB_CONFIG)


# ── Query Agregasi (disesuaikan dengan skema Express backend) ──────────────
#
# PERBEDAAN dari versi lama:
#   FROM transaksi          → FROM transactions t
#   t.tanggal               → t.transaction_date
#   t.jumlah                → t.amount
#   t.tipe = 'pemasukan'    → t.type = 'income'
#   t.tipe = 'pengeluaran'  → t.type = 'expense'
#   t.kategori              → JOIN categories c ON c.id = t.category_id, lalu c.name
#   u.id::text              → u.id (sudah UUID, tidak perlu cast)
#
QUERY_MONTHLY_SUMMARY = """
    SELECT
        u.id::text                                         AS user_id,
        EXTRACT(MONTH FROM t.transaction_date)::int        AS bulan,
        EXTRACT(YEAR  FROM t.transaction_date)::int        AS tahun,

        SUM(CASE WHEN t.type = 'income'
                 THEN t.amount ELSE 0 END)                 AS total_income,
        SUM(CASE WHEN t.type = 'expense'
                 THEN t.amount ELSE 0 END)                 AS total_expense,

        -- Agregasi per kategori (JOIN ke tabel categories)
        SUM(CASE WHEN LOWER(c.name) IN ('makanan_minuman','food')
                      AND t.type = 'expense'
                 THEN t.amount ELSE 0 END)                 AS expense_makanan_minuman,
        SUM(CASE WHEN LOWER(c.name) IN ('transportasi','transport')
                      AND t.type = 'expense'
                 THEN t.amount ELSE 0 END)                 AS expense_transportasi,
        SUM(CASE WHEN LOWER(c.name) IN ('hiburan','entertainment','lifestyle')
                      AND t.type = 'expense'
                 THEN t.amount ELSE 0 END)                 AS expense_hiburan,
        SUM(CASE WHEN LOWER(c.name) IN ('belanja_online','shopping')
                      AND t.type = 'expense'
                 THEN t.amount ELSE 0 END)                 AS expense_belanja_online,
        SUM(CASE WHEN LOWER(c.name) IN ('tagihan_utilitas','bills','utilities','subscription')
                      AND t.type = 'expense'
                 THEN t.amount ELSE 0 END)                 AS expense_tagihan_utilitas,
        SUM(CASE WHEN LOWER(c.name) IN ('kesehatan','health')
                      AND t.type = 'expense'
                 THEN t.amount ELSE 0 END)                 AS expense_kesehatan,
        SUM(CASE WHEN LOWER(c.name) IN ('pendidikan','education')
                      AND t.type = 'expense'
                 THEN t.amount ELSE 0 END)                 AS expense_pendidikan,
        SUM(CASE WHEN LOWER(c.name) IN ('tabungan_investasi','savings','investment')
                      AND t.type = 'expense'
                 THEN t.amount ELSE 0 END)                 AS expense_tabungan_investasi,

        -- Top 3 transaksi terbesar bulan ini (untuk memperkaya prompt AI)
        (
            SELECT STRING_AGG(sub.desc_singkat, ', ')
            FROM (
                SELECT CONCAT(
                    COALESCE(t2.description, c2.name, 'Transaksi'),
                    ' Rp ', TO_CHAR(t2.amount, 'FM999,999,999')
                ) AS desc_singkat
                FROM transactions t2
                LEFT JOIN categories c2 ON c2.id = t2.category_id
                WHERE t2.user_id = u.id
                  AND t2.type = 'expense'
                  AND EXTRACT(MONTH FROM t2.transaction_date) = EXTRACT(MONTH FROM t.transaction_date)
                  AND EXTRACT(YEAR  FROM t2.transaction_date) = EXTRACT(YEAR  FROM t.transaction_date)
                ORDER BY t2.amount DESC
                LIMIT 3
            ) sub
        ) AS top_transactions

    FROM users u
    JOIN transactions t  ON t.user_id  = u.id
    LEFT JOIN categories c ON c.id = t.category_id
    WHERE u.id = %(user_id)s
      AND EXTRACT(MONTH FROM t.transaction_date) = %(bulan)s
      AND EXTRACT(YEAR  FROM t.transaction_date) = %(tahun)s
    GROUP BY u.id, bulan, tahun
"""


# ── Fungsi: Ambil Data dari PostgreSQL ────────────────────────────────────
def fetch_user_monthly_data(user_id: str, bulan: int, tahun: int) -> Optional[dict]:
    """
    Ambil dan agregasi data transaksi user dari PostgreSQL backend.

    Args:
        user_id : UUID user (string, contoh: '550e8400-e29b-41d4-a716-446655440000')
        bulan   : Bulan 1–12
        tahun   : Tahun (contoh: 2026)

    Returns:
        dict siap dikirim ke SmartFinance API, atau None jika tidak ada data.
    """
    logger.info(f"Mengambil data user={user_id} {bulan}/{tahun} dari PostgreSQL...")

    try:
        conn = get_connection()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(QUERY_MONTHLY_SUMMARY, {
                "user_id": user_id,
                "bulan":   bulan,
                "tahun":   tahun,
            })
            row = cur.fetchone()
        conn.close()

        if not row:
            logger.warning(f"Tidak ada data transaksi untuk user={user_id} {bulan}/{tahun}")
            return None

        nama_bulan = BULAN_INDONESIA.get(bulan, "Mei")
        result = {
            "user_id":                    str(row["user_id"]),
            "month":                      nama_bulan,
            "year":                       int(row["tahun"]),
            "total_income":               float(row["total_income"]  or 0),
            "total_expense":              float(row["total_expense"] or 0),
            "expense_makanan_minuman":    float(row["expense_makanan_minuman"]    or 0),
            "expense_transportasi":       float(row["expense_transportasi"]       or 0),
            "expense_hiburan":            float(row["expense_hiburan"]            or 0),
            "expense_belanja_online":     float(row["expense_belanja_online"]     or 0),
            "expense_tagihan_utilitas":   float(row["expense_tagihan_utilitas"]   or 0),
            "expense_kesehatan":          float(row["expense_kesehatan"]          or 0),
            "expense_pendidikan":         float(row["expense_pendidikan"]         or 0),
            "expense_tabungan_investasi": float(row["expense_tabungan_investasi"] or 0),
            # Field internal — tidak dikirim ke API, dipakai untuk categories payload
            "_top_transactions": row.get("top_transactions") or "Tidak ada data",
        }

        logger.info(
            f"Data diambil: income=Rp{result['total_income']:,.0f}, "
            f"expense=Rp{result['total_expense']:,.0f}"
        )
        return result

    except psycopg2.Error as e:
        logger.error(f"PostgreSQL error: {e}")
        raise


# ── Fungsi: Build Payload Categories ──────────────────────────────────────
def build_categories_payload(data: dict) -> list[dict]:
    """
    Bangun payload categories[] dari data agregasi.
    top_transactions diisi dari field _top_transactions untuk kategori terbesar.
    """
    income  = data["total_income"] or 1
    top_tx  = data.get("_top_transactions", "")

    kategori_fields = {
        "makanan_minuman":    data["expense_makanan_minuman"],
        "transportasi":       data["expense_transportasi"],
        "hiburan":            data["expense_hiburan"],
        "belanja_online":     data["expense_belanja_online"],
        "tagihan_utilitas":   data["expense_tagihan_utilitas"],
        "kesehatan":          data["expense_kesehatan"],
        "pendidikan":         data["expense_pendidikan"],
        "tabungan_investasi": data["expense_tabungan_investasi"],
    }

    # Cari kategori dengan pengeluaran terbesar untuk menaruh top_transactions
    biggest_cat = max(kategori_fields, key=lambda k: kategori_fields[k]) if any(
        v > 0 for v in kategori_fields.values()
    ) else None

    categories = []
    for kategori, total in kategori_fields.items():
        if total > 0:
            categories.append({
                "category":            kategori,
                "total_amount":        total,
                "transaction_count":   max(1, int(total / 75_000)),
                "top_transactions":    (
                    top_tx
                    if kategori == biggest_cat and top_tx
                    else f"Pengeluaran {kategori.replace('_', ' ')} Rp {total:,.0f}"
                ),
                "percentage_of_income": round(total / income * 100, 1),
            })

    return sorted(categories, key=lambda c: c["total_amount"], reverse=True)


# ── Fungsi: Kirim ke SmartFinance API ─────────────────────────────────────
async def call_smartfinance_api(data: dict) -> dict:
    """Kirim payload ke /classify-and-recommend dan kembalikan hasilnya."""
    # Bersihkan field internal
    payload = {k: v for k, v in data.items() if not k.startswith("_")}

    # Tambahkan categories dengan top_transactions yang terisi
    payload["categories"] = build_categories_payload(data)

    logger.info(f"Mengirim ke: {CLASSIFY_API_URL}/classify-and-recommend")

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{CLASSIFY_API_URL}/classify-and-recommend",
            json=payload,
            headers=API_HEADERS,
        )
        response.raise_for_status()
        result = response.json()

    logger.info(
        f"Hasil: label={result.get('label')} confidence={result.get('confidence', 0):.2%}"
    )
    return result


# ── Fungsi: Simpan Hasil AI ke DB ─────────────────────────────────────────
def save_ai_result_to_db(user_id: str, bulan: int, tahun: int, result: dict) -> None:
    """
    Simpan hasil analisis AI ke tabel ai_analysis.
    Tabel ini harus dibuat terlebih dahulu — lihat CREATE_TABLE_SQL di bawah.
    user_id di backend adalah UUID.
    """
    upsert_sql = """
        INSERT INTO ai_analysis (
            user_id, bulan, tahun,
            label_keuangan, confidence, savings_pct,
            financial_health, summary_rekomendasi,
            category_rekomendasi, generated_at
        ) VALUES (
            %(user_id)s, %(bulan)s, %(tahun)s,
            %(label)s, %(confidence)s, %(savings_pct)s,
            %(financial_health)s, %(summary)s,
            %(category_recs)s, NOW()
        )
        ON CONFLICT (user_id, bulan, tahun)
        DO UPDATE SET
            label_keuangan       = EXCLUDED.label_keuangan,
            confidence           = EXCLUDED.confidence,
            savings_pct          = EXCLUDED.savings_pct,
            financial_health     = EXCLUDED.financial_health,
            summary_rekomendasi  = EXCLUDED.summary_rekomendasi,
            category_rekomendasi = EXCLUDED.category_rekomendasi,
            generated_at         = NOW()
    """

    try:
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute(upsert_sql, {
                "user_id":          user_id,
                "bulan":            bulan,
                "tahun":            tahun,
                "label":            result.get("label", ""),
                "confidence":       result.get("confidence", 0),
                "savings_pct":      result.get("savings_pct", 0),
                "financial_health": result.get("financial_health", ""),
                "summary":          (
                    result.get("recommendation_summary")
                    or result.get("summary_recommendation", "")
                ),
                "category_recs":    json.dumps(
                    result.get("category_recommendations") or {},
                    ensure_ascii=False,
                ),
            })
        conn.commit()
        conn.close()
        logger.info(f"Hasil AI disimpan untuk user={user_id} {bulan}/{tahun}")
    except psycopg2.Error as e:
        logger.error(f"Gagal menyimpan ke DB: {e}")
        raise


# ── Fungsi Publik ──────────────────────────────────────────────────────────
async def get_ai_analysis_for_user(
    user_id: str,
    bulan: int,
    tahun: int,
    save_to_db: bool = True,
) -> Optional[dict]:
    """
    FUNGSI UTAMA — Dipanggil dari backend Express.js via aiService.js

    Args:
        user_id   : UUID user dari tabel users
        bulan     : Bulan 1–12
        tahun     : Tahun (contoh: 2026)
        save_to_db: Simpan hasil ke tabel ai_analysis? (default True)

    Returns:
        dict hasil analisis AI, atau None jika tidak ada data transaksi.
    """
    data = fetch_user_monthly_data(user_id, bulan, tahun)
    if not data:
        return None

    if data["total_income"] <= 0:
        logger.warning(f"user={user_id}: total_income=0, skip analisis")
        return None

    result = await call_smartfinance_api(data)

    if save_to_db:
        save_ai_result_to_db(user_id, bulan, tahun, result)

    return result


# ── SQL Membuat Tabel ai_analysis ──────────────────────────────────────────
# Jalankan sekali di PostgreSQL backend sebelum integrasi.
# user_id pakai UUID karena backend Express menggunakan UUID.
CREATE_TABLE_SQL = """
-- Jalankan sekali di PostgreSQL untuk membuat tabel penyimpan hasil AI
-- Sesuai dengan skema backend Express (user_id UUID)

CREATE TABLE IF NOT EXISTS ai_analysis (
    id                   SERIAL PRIMARY KEY,
    user_id              UUID         NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    bulan                SMALLINT     NOT NULL CHECK (bulan BETWEEN 1 AND 12),
    tahun                SMALLINT     NOT NULL,
    label_keuangan       VARCHAR(10)  NOT NULL,       -- 'Boros', 'Normal', 'Hemat'
    confidence           NUMERIC(5,4) NOT NULL,       -- 0.0000 – 1.0000
    savings_pct          NUMERIC(6,2),                -- persentase tabungan
    financial_health     TEXT,                        -- deskripsi status keuangan
    summary_rekomendasi  TEXT,                        -- ringkasan rekomendasi AI
    category_rekomendasi JSONB,                       -- rekomendasi per kategori { "makanan_minuman": "..." }
    generated_at         TIMESTAMPTZ  DEFAULT NOW(),
    UNIQUE (user_id, bulan, tahun)                    -- satu analisis per user per bulan
);

CREATE INDEX IF NOT EXISTS idx_ai_analysis_user  ON ai_analysis (user_id);
CREATE INDEX IF NOT EXISTS idx_ai_analysis_period ON ai_analysis (bulan, tahun);
"""


# ── CLI: Test Bridge ───────────────────────────────────────────────────────
if __name__ == "__main__":
    import asyncio

    print("\n" + "=" * 60)
    print("  SmartFinance AI — PostgreSQL Bridge Test (v3)")
    print("=" * 60 + "\n")

    print("SQL untuk membuat tabel ai_analysis:")
    print("-" * 60)
    print(CREATE_TABLE_SQL)
    print("-" * 60)

    # Test koneksi DB
    try:
        conn = get_connection()
        conn.close()
        print("✓ Koneksi PostgreSQL berhasil")
    except Exception as e:
        print(f"✗ Koneksi PostgreSQL gagal: {e}")
        print("  → Periksa DB_HOST, DB_NAME, DB_USER, DB_PASSWORD di .env")
        exit(1)

    # Test flow lengkap
    # Ganti dengan UUID user yang ada di database kamu
    USER_ID = "00000000-0000-0000-0000-000000000001"
    BULAN   = datetime.now().month
    TAHUN   = datetime.now().year

    print(f"\nTest analisis untuk user_id={USER_ID}, {BULAN}/{TAHUN}...")
    try:
        result = asyncio.run(get_ai_analysis_for_user(USER_ID, BULAN, TAHUN, save_to_db=False))
        if result:
            print(f"  ✓ Label     : {result.get('label')}")
            print(f"  ✓ Confidence: {result.get('confidence', 0):.2%}")
            print(f"  ✓ Savings   : {result.get('savings_pct')}%")
            print(f"  ✓ Ringkasan : {str(result.get('recommendation_summary',''))[:80]}...")
        else:
            print("  ⚠ Tidak ada data transaksi untuk user/bulan ini")
    except Exception as e:
        print(f"  ✗ Error: {e}")
