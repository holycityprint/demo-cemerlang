import os
from holycity import create_app, db
# Import Model yang dibutuhkan untuk seeding data awal
from models import User, Employee 
from werkzeug.security import generate_password_hash

app = create_app()

# ==============================================================================
# [KONFIGURASI KHUSUS DEMO RENDER]
# ==============================================================================
# 1. Kunci Keamanan untuk CSRF (Wajib ada biar form tidak Error 400)
app.config['SECRET_KEY'] = 'kunci_rahasia_demo_render_123456789'

# 2. Paksa Database pakai SQLite (Lokal file)
# Ini memastikan di Render dia tidak mencari Postgres, tapi bikin file db baru
basedir = os.path.abspath(os.path.dirname(__file__))
db_path = os.path.join(basedir, 'instance', 'holycity.db')
app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{db_path}'

# 3. Pastikan folder 'instance' ada (Render kadang tidak membuatnya otomatis)
try:
    os.makedirs(os.path.join(basedir, 'instance'))
except OSError:
    pass
# ==============================================================================


# ==============================================================================
#  AUTO-SETUP DATABASE SAAT DEPLOY
# ==============================================================================
with app.app_context():
    print(">>> [RENDER STARTUP] 🛠️  Memulai Setup Database Dummy...")
    
    try:
        # 1. Buat Semua Tabel
        db.create_all()
        print(">>> [RENDER STARTUP] ✅ Tabel Database berhasil dibuat.")

        # 2. Buat Dummy Employee (PENTING: User butuh Employee ID)
        # Cek apakah sudah ada karyawan?
        cek_karyawan = Employee.query.first()
        if not cek_karyawan:
            print(">>> [RENDER STARTUP] 👔 Membuat Dummy Employee...")
            emp_admin = Employee(
                name="Administrator",
                position="IT Support",
                department="Office",
                join_date=None
            )
            db.session.add(emp_admin)
            
            # Tambah beberapa karyawan dummy lain untuk demo
            db.session.add(Employee(name="Ujang Jahit", position="Jahit", department="Produksi"))
            db.session.add(Employee(name="Asep Sablon", position="Sablon", department="Produksi"))
            
            db.session.commit()
            print(">>> [RENDER STARTUP] ✅ Dummy Employee berhasil dibuat.")
        
        # 3. Buat Akun Admin
        existing_admin = User.query.filter_by(username='admin').first()
        if not existing_admin:
            print(">>> [RENDER STARTUP] 👤 Membuat Akun Admin...")
            
            # Ambil ID dari employee pertama yang kita buat tadi
            emp_for_admin = Employee.query.filter_by(name="Administrator").first()
            
            new_admin = User(
                username='admin',
                password=generate_password_hash('admin123'),
                role='admin',
                employee_id=emp_for_admin.id  # Link ke employee
            )
            db.session.add(new_admin)
            db.session.commit()
            print(">>> [RENDER STARTUP] 🎉 Admin Ready! (User: admin, Pass: admin123)")
        else:
            print(">>> [RENDER STARTUP] 👌 Admin sudah tersedia.")

    except Exception as e:
        print(f">>> [RENDER STARTUP] ❌ ERROR DATABASE: {e}")
# ==============================================================================


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)