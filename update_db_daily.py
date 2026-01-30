import sqlite3
import os

# --- REVISI PATH DATABASE ---
# Kita cari file 'company.db' di folder yang sama dengan script ini
DB_PATH = "company.db"

# Cek apakah file ada
if not os.path.exists(DB_PATH):
    # Coba cek di folder instance (opsi kedua)
    DB_PATH = os.path.join("instance", "company.db")
    if not os.path.exists(DB_PATH):
        print(f"❌ ERROR: File database 'company.db' tidak ditemukan!")
        print(f"   Lokasi pencarian: {os.getcwd()}")
        exit()

print(f"✅ Database ditemukan di: {DB_PATH}")
print("   Menghubungkan...")

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# Daftar kolom baru
columns_to_add = [
    ("status_approval", "VARCHAR(20) DEFAULT 'Pending'"),
    ("approved_by", "VARCHAR(100)"),
    ("approved_at", "DATETIME")
]

print("   Mulai memperbarui tabel daily_productions...")

for col_name, col_type in columns_to_add:
    try:
        cursor.execute(f"ALTER TABLE daily_productions ADD COLUMN {col_name} {col_type}")
        print(f"   --> Berhasil menambahkan kolom: {col_name}")
    except sqlite3.OperationalError as e:
        if "duplicate column" in str(e):
            print(f"   --> Kolom '{col_name}' sudah ada (Aman).")
        else:
            print(f"   ❌ Gagal pada '{col_name}': {e}")

conn.commit()
conn.close()
print("\n🎉 Selesai! Database berhasil diperbarui.")