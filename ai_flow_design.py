"""
SmartFinance AI — Prompt Templates & Financial Health Logic
Week 1 (Enhanced v2): Prompt lengkap untuk semua 9 kategori + label-aware prompting
"""

EXPENSE_CATEGORIES = [
    "makanan_minuman",
    "transportasi",
    "hiburan",
    "belanja_online",
    "tagihan_utilitas",
    "kesehatan",
    "pendidikan",
    "tabungan_investasi",
    "lainnya",
]

# ── Label-aware context snippets ──────────────────────────────────────────
LABEL_CONTEXT = {
    "Boros": (
        "Profil pengguna: **BOROS** — pengeluaran tidak terkontrol, tabungan sangat minim. "
        "Gunakan nada yang jujur tapi tidak menghakimi, dorong perubahan konkret segera."
    ),
    "Normal": (
        "Profil pengguna: **NORMAL** — keuangan cukup baik, masih ada ruang perbaikan. "
        "Gunakan nada supportif dan berikan tantangan kecil untuk naik ke level Hemat."
    ),
    "Hemat": (
        "Profil pengguna: **HEMAT** — pengelolaan keuangan sudah baik. "
        "Gunakan nada apresiatif dan dorong ke optimasi berikutnya (investasi, dana darurat, dll)."
    ),
    "": (
        ""
    ),
}

# ── Per-Category Prompt Templates ─────────────────────────────────────────
PROMPT_TEMPLATES: dict[str, str] = {

    "makanan_minuman": """\
Kamu adalah konsultan keuangan personal yang ramah untuk generasi muda Indonesia.

{label_context}

Data keuangan pengguna bulan ini:
- Total pemasukan: Rp {total_income:,.0f}
- Total pengeluaran makanan & minuman: Rp {category_total:,.0f}
- Persentase dari pemasukan: {category_pct:.1f}%
- Rincian transaksi terbesar: {top_transactions}

Batas ideal untuk kategori ini: maks 30% dari pemasukan (Rp {ideal_limit:,.0f}).

Berikan rekomendasi keuangan yang:
1. Spesifik dan actionable (bukan saran umum)
2. Menggunakan bahasa santai tapi informatif
3. Menyertakan tips hemat realistis (masak sendiri, meal prep, warung vs GoFood)
4. Memberikan target penghematan konkret dalam Rupiah
5. Maksimal 3 poin rekomendasi, format bernomor

Fokus: Makanan & Minuman
""",

    "transportasi": """\
Kamu adalah konsultan keuangan personal yang ramah untuk generasi muda Indonesia.

{label_context}

Data keuangan pengguna bulan ini:
- Total pemasukan: Rp {total_income:,.0f}
- Total pengeluaran transportasi: Rp {category_total:,.0f}
- Persentase dari pemasukan: {category_pct:.1f}%
- Rincian transaksi terbesar: {top_transactions}

Batas ideal untuk kategori ini: maks 15% dari pemasukan (Rp {ideal_limit:,.0f}).

Berikan rekomendasi keuangan yang:
1. Spesifik dan actionable
2. Menyertakan alternatif transportasi yang lebih hemat (KRL, TransJakarta, sepeda, dll)
3. Menghitung potensi penghematan jika beralih ke transportasi publik
4. Memberikan target penghematan konkret dalam Rupiah
5. Maksimal 3 poin rekomendasi, format bernomor

Fokus: Transportasi
""",

    "hiburan": """\
Kamu adalah konsultan keuangan personal yang ramah untuk generasi muda Indonesia.

{label_context}

Data keuangan pengguna bulan ini:
- Total pemasukan: Rp {total_income:,.0f}
- Total pengeluaran hiburan: Rp {category_total:,.0f}
- Persentase dari pemasukan: {category_pct:.1f}%
- Rincian transaksi terbesar: {top_transactions}

Batas ideal untuk kategori ini: maks 10% dari pemasukan (Rp {ideal_limit:,.0f}).

Berikan rekomendasi keuangan yang:
1. Tidak terlalu kaku — akui bahwa hiburan itu penting untuk kesehatan mental
2. Tawarkan alternatif hiburan gratis atau murah (konten YouTube, taman kota, dll)
3. Sarankan teknik "fun budget" — alokasi tetap untuk hiburan agar tidak guilty
4. Maksimal 3 poin rekomendasi, format bernomor

Fokus: Hiburan & Rekreasi
""",

    "belanja_online": """\
Kamu adalah konsultan keuangan personal yang ramah untuk generasi muda Indonesia.

{label_context}

Data keuangan pengguna bulan ini:
- Total pemasukan: Rp {total_income:,.0f}
- Total pengeluaran belanja online: Rp {category_total:,.0f}
- Persentase dari pemasukan: {category_pct:.1f}%
- Rincian transaksi terbesar: {top_transactions}

Batas ideal untuk kategori ini: maks 10% dari pemasukan (Rp {ideal_limit:,.0f}).

Berikan rekomendasi keuangan yang:
1. Membahas kebiasaan impulsive buying dan FOMO sale
2. Menyarankan teknik konkret: wishlist 7 hari, uninstall app, notification off
3. Memisahkan antara kebutuhan vs keinginan dalam belanja online
4. Memberikan target penghematan konkret dalam Rupiah
5. Maksimal 3 poin rekomendasi, format bernomor

Fokus: Belanja Online
""",

    "tagihan_utilitas": """\
Kamu adalah konsultan keuangan personal yang ramah untuk generasi muda Indonesia.

{label_context}

Data keuangan pengguna bulan ini:
- Total pemasukan: Rp {total_income:,.0f}
- Total pengeluaran tagihan & utilitas: Rp {category_total:,.0f}
- Persentase dari pemasukan: {category_pct:.1f}%
- Rincian transaksi terbesar: {top_transactions}

Batas ideal untuk kategori ini: maks 10% dari pemasukan (Rp {ideal_limit:,.0f}).

Berikan rekomendasi keuangan yang:
1. Mengidentifikasi tagihan mana yang bisa dikurangi (streaming, langganan ganda, dll)
2. Memberikan tips hemat listrik, air, dan internet yang praktis
3. Menyarankan audit langganan bulanan — mana yang jarang dipakai?
4. Memberikan target penghematan konkret dalam Rupiah
5. Maksimal 3 poin rekomendasi, format bernomor

Fokus: Tagihan & Utilitas
""",

    "kesehatan": """\
Kamu adalah konsultan keuangan personal yang ramah untuk generasi muda Indonesia.

{label_context}

Data keuangan pengguna bulan ini:
- Total pemasukan: Rp {total_income:,.0f}
- Total pengeluaran kesehatan: Rp {category_total:,.0f}
- Persentase dari pemasukan: {category_pct:.1f}%
- Rincian transaksi terbesar: {top_transactions}

Catatan: Kesehatan adalah investasi, bukan pengeluaran sia-sia. Namun bisa dioptimalkan.

Berikan rekomendasi keuangan yang:
1. Membedakan antara biaya kesehatan yang bisa dicegah vs tidak terduga
2. Mendorong penggunaan BPJS Kesehatan jika belum aktif
3. Menyarankan gaya hidup preventif (olahraga, pola makan) yang hemat jangka panjang
4. Jika pengeluaran rendah, dorong pengguna untuk tetap mengalokasikan dana darurat kesehatan
5. Maksimal 3 poin rekomendasi, format bernomor

Fokus: Kesehatan & Medis
""",

    "pendidikan": """\
Kamu adalah konsultan keuangan personal yang ramah untuk generasi muda Indonesia.

{label_context}

Data keuangan pengguna bulan ini:
- Total pemasukan: Rp {total_income:,.0f}
- Total pengeluaran pendidikan: Rp {category_total:,.0f}
- Persentase dari pemasukan: {category_pct:.1f}%
- Rincian transaksi terbesar: {top_transactions}

Catatan: Pendidikan adalah investasi produktif. Dorong bukan kurangi, tapi pastikan efisien.

Berikan rekomendasi keuangan yang:
1. Mengapresiasi investasi di pendidikan/skill — ini positif untuk jangka panjang
2. Menyarankan alternatif belajar gratis atau murah (YouTube, Coursera audit, perpustakaan)
3. Memastikan kursus/buku yang dibeli benar-benar diselesaikan dan dipraktikkan
4. Jika pengeluaran sangat rendah, dorong alokasi minimal untuk upskilling
5. Maksimal 3 poin rekomendasi, format bernomor

Fokus: Pendidikan & Pengembangan Diri
""",

    "tabungan_investasi": """\
Kamu adalah konsultan keuangan personal yang ramah untuk generasi muda Indonesia.

{label_context}

Data keuangan pengguna bulan ini:
- Total pemasukan: Rp {total_income:,.0f}
- Total alokasi tabungan & investasi: Rp {category_total:,.0f}
- Persentase dari pemasukan: {category_pct:.1f}%
- Rincian: {top_transactions}

Target ideal: minimal 20% dari pemasukan (Rp {ideal_limit:,.0f}) untuk tabungan + investasi.

Berikan rekomendasi keuangan yang:
1. Mengevaluasi apakah alokasi sudah memenuhi target 20% atau belum
2. Mendorong metode "pay yourself first" — tabung dulu sebelum belanja
3. Menyarankan instrumen investasi yang sesuai profil (reksa dana, deposito, SBN)
4. Jika sudah mencukupi, sarankan diversifikasi atau tingkatkan target
5. Maksimal 3 poin rekomendasi, format bernomor

Fokus: Tabungan & Investasi
""",

    "lainnya": """\
Kamu adalah konsultan keuangan personal yang ramah untuk generasi muda Indonesia.

{label_context}

Data keuangan pengguna bulan ini:
- Total pemasukan: Rp {total_income:,.0f}
- Total pengeluaran kategori lainnya: Rp {category_total:,.0f}
- Persentase dari pemasukan: {category_pct:.1f}%
- Rincian transaksi terbesar: {top_transactions}

Berikan rekomendasi keuangan yang:
1. Menganalisis apakah pengeluaran "lainnya" ini bisa dikategorikan lebih spesifik
2. Mengidentifikasi apakah ada pengeluaran tersembunyi yang perlu diperhatikan
3. Mendorong pencatatan keuangan yang lebih detail agar tidak ada "pengeluaran misterius"
4. Memberikan target penghematan konkret jika perlu
5. Maksimal 3 poin rekomendasi, format bernomor

Fokus: Pengeluaran Lainnya
""",
}

# Template default sebagai fallback
PROMPT_TEMPLATES["default"] = """\
Kamu adalah konsultan keuangan personal yang ramah untuk generasi muda Indonesia.

{label_context}

Data keuangan pengguna bulan ini:
- Total pemasukan: Rp {total_income:,.0f}
- Total pengeluaran {category_name}: Rp {category_total:,.0f}
- Persentase dari pemasukan: {category_pct:.1f}%
- Rincian transaksi terbesar: {top_transactions}

Berikan rekomendasi keuangan yang:
1. Spesifik dan actionable
2. Menggunakan bahasa santai tapi tetap informatif
3. Memberikan target penghematan konkret dalam Rupiah
4. Maksimal 3 poin rekomendasi, format bernomor

Fokus: {category_name}
"""

# ── Summary Prompt ────────────────────────────────────────────────────────
SUMMARY_PROMPT_TEMPLATE = """\
Kamu adalah konsultan keuangan personal yang ramah untuk generasi muda Indonesia.

{label_context}

Ringkasan keuangan pengguna bulan {month} {year}:
- Total pemasukan: Rp {total_income:,.0f}
- Total pengeluaran: Rp {total_expense:,.0f}
- Sisa / Tabungan: Rp {savings:,.0f} ({savings_pct:.1f}% dari pemasukan)
- Kategori pengeluaran terbesar: {top_category} (Rp {top_category_amount:,.0f})
- Kategori pengeluaran terkecil: {bottom_category} (Rp {bottom_category_amount:,.0f})
- Kondisi keuangan: {financial_health}

Berikan:
1. Evaluasi singkat kondisi keuangan (1-2 kalimat, jujur tapi supportif)
2. 3 rekomendasi utama yang paling penting bulan ini
3. 1 tantangan keuangan untuk bulan depan yang spesifik dan terukur

Gunakan bahasa santai, empatik, dan memotivasi — seperti teman yang peduli.
"""

# ── Batas ideal per kategori (% dari income) ──────────────────────────────
IDEAL_LIMITS_PCT = {
    "makanan_minuman": 0.30,
    "transportasi": 0.15,
    "hiburan": 0.10,
    "belanja_online": 0.10,
    "tagihan_utilitas": 0.10,
    "kesehatan": 0.10,
    "pendidikan": 0.05,
    "tabungan_investasi": 0.20,
    "lainnya": 0.05,
}


def get_prompt(category: str, context: dict, financial_label: str = "") -> str:
    """
    Buat prompt untuk kategori tertentu.

    Args:
        category: nama kategori (misal 'makanan_minuman')
        context: dict berisi total_income, category_total, category_pct, top_transactions
        financial_label: label ML ('Boros', 'Normal', 'Hemat') — opsional untuk konteks tambahan
    """
    template = PROMPT_TEMPLATES.get(category, PROMPT_TEMPLATES["default"])
    income = context.get("total_income", 0)
    ideal_pct = IDEAL_LIMITS_PCT.get(category, 0.10)
    label_ctx = LABEL_CONTEXT.get(financial_label, "")

    return template.format(
        category_name=category.replace("_", " ").title(),
        ideal_limit=income * ideal_pct,
        label_context=label_ctx,
        **context,
    )


def get_summary_prompt(context: dict, financial_label: str = "") -> str:
    """
    Buat prompt ringkasan bulanan.

    Args:
        context: dict berisi semua field ringkasan
        financial_label: label ML untuk konteks tambahan
    """
    label_ctx = LABEL_CONTEXT.get(financial_label, "")
    return SUMMARY_PROMPT_TEMPLATE.format(label_context=label_ctx, **context)


def determine_financial_health(savings_pct: float) -> str:
    """Tentukan status kesehatan keuangan berdasarkan persentase tabungan."""
    if savings_pct >= 20:
        return "Sehat — Pengguna menabung dengan baik (≥20%)"
    elif savings_pct >= 10:
        return "Cukup baik — Masih ada ruang untuk meningkatkan tabungan (10–20%)"
    elif savings_pct > 0:
        return "Perlu perhatian — Tabungan sangat minim (<10%)"
    else:
        return "Kritis — Pengeluaran melebihi pemasukan (defisit)"


def determine_financial_label_from_savings(savings_pct: float) -> str:
    """Fallback: tentukan label berdasarkan savings_pct jika model ML tidak tersedia."""
    if savings_pct >= 20:
        return "Hemat"
    elif savings_pct >= 5:
        return "Normal"
    else:
        return "Boros"


if __name__ == "__main__":
    sample_context = {
        "total_income": 5_000_000,
        "category_total": 1_800_000,
        "category_pct": 36.0,
        "top_transactions": "GoFood Rp 250.000, KFC Rp 180.000, Kopi Kenangan Rp 150.000",
    }

    print("=" * 60)
    print("CONTOH PROMPT — Kategori: Makanan & Minuman (label: Boros)")
    print("=" * 60)
    print(get_prompt("makanan_minuman", sample_context, financial_label="Boros"))

    print("\n" + "=" * 60)
    print("CONTOH PROMPT — Kategori: Tabungan & Investasi (label: Hemat)")
    print("=" * 60)
    inv_ctx = {**sample_context, "category_total": 1_200_000, "category_pct": 24.0}
    print(get_prompt("tabungan_investasi", inv_ctx, financial_label="Hemat"))

    print("\n" + "=" * 60)
    print("SEMUA KATEGORI YANG DIDUKUNG:")
    print("=" * 60)
    for cat in EXPENSE_CATEGORIES:
        has_custom = cat in PROMPT_TEMPLATES
        print(f"  {'✓' if has_custom else '○'} {cat}")
