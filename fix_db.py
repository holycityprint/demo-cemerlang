import sqlite3
import os

# 1. Cari file database secara otomatis
base_dir = os.path.dirname(os.path.abspath(__file__))
db_path_instance = os.path.join(base_dir, "instance", "company.db")
db_path_root = os.path.join(base_dir, "company.db")

target_db = None

if os.path.exists(db_path_instance):
    target_db = db_path_instance
    print(f"✅ Database ditemukan di folder instance: {target_db}")
elif os.path.exists(db_path_root):
    target_db = db_path_root
    print(f"✅ Database ditemukan di root: {target_db}")
else:
    print("❌ ERROR: File 'company.db' tidak ditemukan dimanapun!")
    print("   Pastikan Anda sudah menjalankan aplikasi minimal sekali.")
    exit()

# 2. Lakukan Perbaikan
try:
    conn = sqlite3.connect(target_db)
    cursor = conn.cursor()
    
    print("\n⏳ Sedang memeriksa struktur tabel...")
    
    # Cek apakah kolom sudah ada agar tidak error double
    cursor.execute("PRAGMA table_info(production_steps)")
    columns = [info[1] for info in cursor.fetchall()]
    
    if "is_posted" in columns:
        print("ℹ️  Kolom 'is_posted' SUDAH ADA. Tidak perlu tindakan.")
    else:
        print("🛠️  Kolom 'is_posted' BELUM ADA. Menambahkan sekarang...")
        cursor.execute("ALTER TABLE production_steps ADD COLUMN is_posted BOOLEAN DEFAULT 0")
        conn.commit()
        print("✅ SUKSES! Kolom berhasil ditambahkan.")

    conn.close()
    print("\n🎉 Selesai. Silakan jalankan server Flask kembali.")

except Exception as e:
    print(f"\n❌ TERJADI ERROR: {e}")