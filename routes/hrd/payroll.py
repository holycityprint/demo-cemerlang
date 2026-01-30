from flask import render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from datetime import datetime
from holycity.extensions import db
from . import hrd_bp
from models import (
    Employee, Kasbon, Payroll, Transaction, 
    JobRate, DailyProduction
)

# ==========================
# 1. MANAJEMEN KASBON & CETAK
# ==========================
@hrd_bp.route("/kasbon")
@login_required
def list_kasbon():
    """Menampilkan daftar kasbon aktif dan riwayat."""
    active = Kasbon.query.filter_by(status="Belum Lunas").order_by(Kasbon.tanggal.desc()).all()
    history = Kasbon.query.filter_by(status="Lunas").order_by(Kasbon.tanggal.desc()).limit(10).all()
    return render_template("hrd/list_kasbon.html", active=active, history=history)

@hrd_bp.route("/kasbon/tambah", methods=["GET", "POST"])
@login_required
def tambah_kasbon():
    """Input Kasbon Baru."""
    employees = Employee.query.all()
    if request.method == "POST":
        emp_id = request.form.get("employee_id")
        keterangan = request.form.get("keterangan")
        tanggal_str = request.form.get("tanggal")
        akun_pembayaran = request.form.get("akun_pembayaran", "Kas Tunai")
        
        try:
            jumlah = float(request.form.get("jumlah", 0))
        except ValueError:
            flash("Jumlah harus berupa angka.", "danger")
            return redirect(url_for("hrd.tambah_kasbon"))

        karyawan = Employee.query.get(emp_id)
        tanggal = datetime.strptime(tanggal_str, "%Y-%m-%d") if tanggal_str else datetime.utcnow()

        # Simpan Data Kasbon
        kasbon_baru = Kasbon(
            employee_id=emp_id, jumlah=jumlah, keterangan=keterangan,
            tanggal=tanggal, status="Belum Lunas"
        )
        db.session.add(kasbon_baru)

        # Catat Pengeluaran (Accounting - Uang Keluar)
        transaksi = Transaction(
            date=datetime.utcnow(), category="expense", amount=jumlah,
            description=f"Kasbon Karyawan: {karyawan.name}",
            source="HRD - Kasbon", account=akun_pembayaran
        )
        db.session.add(transaksi)
        
        db.session.commit()
        flash(f"Kasbon Rp {jumlah:,.0f} berhasil dicatat.", "success")
        return redirect(url_for("hrd.list_kasbon"))

    return render_template("hrd/tambah_kasbon.html", employees=employees)

@hrd_bp.route("/kasbon/cetak/<int:id>")
@login_required
def cetak_kasbon(id):
    """Mencetak Bukti Kasbon (Kuitansi)."""
    kasbon = Kasbon.query.get_or_404(id)
    return render_template("hrd/cetak_kasbon.html", kasbon=kasbon)

# --- ROUTE BARU: PELUNASAN MANUAL ---
@hrd_bp.route("/kasbon/lunasi/<int:id>")
@login_required
def lunasi_kasbon_manual(id):
    """
    Pelunasan Manual (Bayar Cash/Transfer).
    Mengubah status jadi Lunas & Mencatat Pemasukan di Keuangan.
    """
    kasbon = Kasbon.query.get_or_404(id)
    
    if kasbon.status == "Lunas":
        flash("Kasbon ini sudah lunas.", "warning")
        return redirect(url_for("hrd.list_kasbon"))

    # 1. Update Status
    kasbon.status = "Lunas"
    
    # 2. Catat Pemasukan (Accounting - Uang Masuk)
    transaksi = Transaction(
        date=datetime.utcnow(),
        category="income",  # Masuk sebagai Income karena uang kembali
        amount=kasbon.jumlah,
        description=f"Pelunasan Kasbon Manual: {kasbon.employee.name}",
        source="HRD - Pelunasan Kasbon",
        account="Kas Tunai" 
    )
    db.session.add(transaksi)
    
    db.session.commit()
    flash(f"Kasbon {kasbon.employee.name} berhasil dilunasi & tercatat di keuangan.", "success")
    return redirect(url_for("hrd.list_kasbon"))


# ==========================
# 2. SISTEM BORONGAN (SMART INPUT)
# ==========================
@hrd_bp.route("/borongan/setting", methods=["GET", "POST"])
@login_required
def setting_borongan():
    if request.method == "POST":
        try:
            upah = float(request.form.get("upah_satuan", 0))
        except ValueError:
            return redirect(url_for("hrd.setting_borongan"))

        rate_baru = JobRate(
            nama_pekerjaan=request.form.get("nama_pekerjaan"),
            upah_satuan=upah,
            kategori=request.form.get("kategori")
        )
        db.session.add(rate_baru)
        db.session.commit()
        return redirect(url_for("hrd.setting_borongan"))
    
    rates = JobRate.query.all()
    return render_template("hrd/setting_borongan.html", rates=rates)

@hrd_bp.route("/produksi/input", methods=["GET", "POST"])
@login_required
def input_produksi():
    """Input Smart: Nama & Pekerjaan Manual (Auto Create jika belum ada)."""
    
    # Ambil data hari ini
    today = datetime.utcnow().date()
    records = DailyProduction.query.filter(
        db.func.date(DailyProduction.tanggal) == today
    ).order_by(DailyProduction.id.desc()).all()
    
    # Ambil daftar nama & pekerjaan untuk saran (Autocomplete)
    all_employees = Employee.query.with_entities(Employee.name).all()
    all_jobs = JobRate.query.with_entities(JobRate.nama_pekerjaan).all()
    
    emp_list = [e.name for e in all_employees]
    job_list = [j.nama_pekerjaan for j in all_jobs]

    if request.method == "POST":
        try:
            qty = float(request.form.get("jumlah_pcs", 0))
            price = float(request.form.get("custom_price", 0))
        except ValueError:
            flash("Jumlah dan Harga harus berupa angka.", "danger")
            return redirect(url_for("hrd.input_produksi"))

        # --- 1. PROSES NAMA KARYAWAN ---
        nama_karyawan_input = request.form.get("nama_karyawan", "").strip()
        if not nama_karyawan_input:
            flash("Nama karyawan wajib diisi.", "warning")
            return redirect(url_for("hrd.input_produksi"))

        # Cari karyawan (case insensitive)
        karyawan = Employee.query.filter(db.func.lower(Employee.name) == nama_karyawan_input.lower()).first()
        
        if not karyawan:
            # BUAT BARU OTOMATIS
            karyawan = Employee(name=nama_karyawan_input, position="Borongan", department="Produksi")
            db.session.add(karyawan)
            db.session.flush() # Agar ID langsung ada
            flash(f"Karyawan baru '{nama_karyawan_input}' otomatis didaftarkan.", "info")

        # --- 2. PROSES JENIS PEKERJAAN ---
        nama_job_input = request.form.get("nama_pekerjaan", "").strip()
        if not nama_job_input:
            flash("Jenis pekerjaan wajib diisi.", "warning")
            return redirect(url_for("hrd.input_produksi"))

        # Cari pekerjaan (case insensitive)
        pekerjaan = JobRate.query.filter(db.func.lower(JobRate.nama_pekerjaan) == nama_job_input.lower()).first()

        if not pekerjaan:
            # BUAT BARU OTOMATIS
            pekerjaan = JobRate(nama_pekerjaan=nama_job_input, upah_satuan=price, kategori="Umum")
            db.session.add(pekerjaan)
            db.session.flush()
            flash(f"Pekerjaan baru '{nama_job_input}' otomatis ditambahkan ke master.", "info")
        
        # --- 3. SIMPAN DATA PRODUKSI ---
        tgl_str = request.form.get("tanggal")
        
        produksi = DailyProduction(
            employee_id=karyawan.id,
            job_id=pekerjaan.id,
            tanggal=datetime.strptime(tgl_str, "%Y-%m-%d") if tgl_str else datetime.utcnow(),
            jumlah_pcs=qty,
            total_upah=qty * price, 
            status_bayar="Belum Dibayar",
            status_approval="Pending"
        )
        db.session.add(produksi)
        db.session.commit()
        
        flash("Data produksi berhasil disimpan.", "success")
        return redirect(url_for("hrd.input_produksi"))

    return render_template("hrd/input_produksi.html", 
                           emp_list=emp_list, 
                           job_list=job_list, 
                           records=records, 
                           today=today)

@hrd_bp.route("/produksi/approve/<int:id>")
@login_required
def approve_produksi(id):
    if current_user.role not in ['admin', 'kepala_produksi', 'hrd']:
        flash("Akses ditolak.", "danger")
        return redirect(url_for("hrd.input_produksi"))

    produksi = DailyProduction.query.get_or_404(id)
    produksi.status_approval = "Approved"
    produksi.approved_by = current_user.username
    produksi.approved_at = datetime.utcnow()
    db.session.commit()
    flash("Data disetujui.", "success")
    return redirect(url_for("hrd.input_produksi"))

@hrd_bp.route("/produksi/reject/<int:id>")
@login_required
def reject_produksi(id):
    if current_user.role not in ['admin', 'kepala_produksi', 'hrd']:
        flash("Akses ditolak.", "danger")
        return redirect(url_for("hrd.input_produksi"))

    produksi = DailyProduction.query.get_or_404(id)
    produksi.status_approval = "Rejected"
    db.session.commit()
    flash("Data ditolak.", "warning")
    return redirect(url_for("hrd.input_produksi"))


# ==========================
# 3. PAYROLL
# ==========================
@hrd_bp.route("/payroll/borongan/<int:emp_id>", methods=["GET", "POST"])
@login_required
def hitung_gaji_borongan(emp_id):
    karyawan = Employee.query.get_or_404(emp_id)
    
    # Hanya hitung yang sudah di-APPROVED
    pekerjaan_list = DailyProduction.query.filter_by(
        employee_id=emp_id, status_bayar="Belum Dibayar", status_approval="Approved"
    ).all()
    
    total_gaji_borongan = sum(p.total_upah for p in pekerjaan_list)
    kasbons = Kasbon.query.filter_by(employee_id=emp_id, status="Belum Lunas").all()
    total_potongan_kasbon = sum(k.jumlah for k in kasbons)

    if request.method == "POST":
        try:
            bonus = float(request.form.get("bonus", 0))
        except ValueError:
            bonus = 0
            
        gaji_final = (total_gaji_borongan + bonus) - total_potongan_kasbon
        
        slip = Payroll(
            employee_id=emp_id, bulan_periode=request.form.get("periode"),
            gaji_pokok=total_gaji_borongan, total_kasbon=total_potongan_kasbon,
            bonus=bonus, gaji_bersih=gaji_final, tanggal_gaji=datetime.utcnow()
        )
        db.session.add(slip)
        
        for p in pekerjaan_list: p.status_bayar = "Sudah Dibayar"
        for k in kasbons: k.status = "Lunas"

        # Catat Pengeluaran Gaji
        transaksi = Transaction(
            date=datetime.utcnow(), category="expense", amount=gaji_final,
            description=f"Gaji {karyawan.name} (Potong Kasbon {total_potongan_kasbon:,.0f})", 
            source="HRD - Payroll", account=request.form.get("akun_pembayaran", "Kas Tunai")
        )
        db.session.add(transaksi)
        db.session.commit()
        flash(f"Gaji {karyawan.name} berhasil dibayarkan!", "success")
        return redirect(url_for("hrd.dashboard"))

    return render_template("hrd/proses_gaji_borongan.html", 
                           karyawan=karyawan, pekerjaan=pekerjaan_list, 
                           total_gaji=total_gaji_borongan, total_kasbon=total_potongan_kasbon)