import os
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_required, current_user
from datetime import datetime
from werkzeug.utils import secure_filename
from holycity.extensions import db, csrf
# Import model
from models import MaterialPurchase, WarehouseItem, Transaction

pembelian_bp = Blueprint("pembelian", __name__, url_prefix="/pembelian")

# Fungsi Helper untuk Upload File
def upload_file(file_obj):
    if not file_obj or not file_obj.filename:
        return None
    
    filename = secure_filename(file_obj.filename)
    # Tambahkan timestamp agar nama file unik
    unique_filename = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{filename}"
    
    # Folder simpan: static/uploads/purchasing
    upload_folder = os.path.join(current_app.root_path, 'static', 'uploads', 'purchasing')
    os.makedirs(upload_folder, exist_ok=True)
    
    try:
        file_obj.save(os.path.join(upload_folder, unique_filename))
        return unique_filename
    except Exception as e:
        print(f"Gagal upload: {e}")
        return None

@pembelian_bp.route("/")
@login_required
def index():
    purchases = MaterialPurchase.query.order_by(MaterialPurchase.tanggal_beli.desc()).all()
    return render_template("pembelian/index.html", purchases=purchases)

@csrf.exempt
@pembelian_bp.route("/tambah", methods=["GET", "POST"])
@login_required
def tambah():
    if request.method == "POST":
        # === 1. DATA FORM ===
        nama_bahan = request.form.get("nama_bahan", "").strip().title()
        nama_toko = request.form.get("nama_toko")
        keterangan = request.form.get("keterangan")
        lokasi_tujuan = request.form.get("lokasi_tujuan", "Gudang Utama")
        akun_pembayaran = request.form.get("akun_pembayaran", "Kas Tunai")
        
        try:
            jumlah = float(request.form.get("jumlah", 0))
            harga_satuan = float(request.form.get("harga_satuan", 0))
        except ValueError:
            jumlah = 0
            harga_satuan = 0
            
        satuan = request.form.get("satuan")
        total_harga = jumlah * harga_satuan

        # === 2. UPLOAD RESI ===
        file_resi = request.files.get("bukti_resi")
        nama_file_resi = upload_file(file_resi)

        # === 3. SIMPAN KE PURCHASING ===
        beli = MaterialPurchase(
            nama_bahan=nama_bahan,
            nama_toko=nama_toko,
            jumlah=jumlah,
            satuan=satuan,
            harga_satuan=harga_satuan,
            total_harga=total_harga,
            keterangan=keterangan,
            bukti_resi=nama_file_resi, # Simpan nama file
            tanggal_beli=datetime.utcnow()
        )
        db.session.add(beli)

        # === 4. UPDATE GUDANG ===
        stok_item = WarehouseItem.query.filter_by(
            nama_item=nama_bahan, lokasi_gudang=lokasi_tujuan
        ).first()
        
        if stok_item:
            stok_item.stok += jumlah
            stok_item.last_updated = datetime.utcnow()
        else:
            item_baru = WarehouseItem(
                nama_item=nama_bahan,
                kategori="Bahan Baku",
                stok=jumlah,
                satuan=satuan,
                lokasi_gudang=lokasi_tujuan,
                last_updated=datetime.utcnow()
            )
            db.session.add(item_baru)

        # === 5. INTEGRASI KE ACCOUNTING ===
        transaksi_keuangan = Transaction(
            date=datetime.utcnow(),
            category="expense",
            amount=total_harga,
            description=f"Beli Stok: {nama_bahan} ({jumlah} {satuan}) dari {nama_toko}", 
            source="Purchasing",
            account=akun_pembayaran,
            receipt=nama_file_resi # Kirim juga filenya ke Accounting
        )
        db.session.add(transaksi_keuangan)

        try:
            db.session.commit()
            flash("Pembelian berhasil disimpan!", "success")
        except Exception as e:
            db.session.rollback()
            flash(f"Error: {e}", "danger")

        return redirect(url_for("pembelian.index"))

    return render_template("pembelian/tambah.html")

@csrf.exempt
@pembelian_bp.route("/edit/<int:id>", methods=["GET", "POST"])
@login_required
def edit(id):
    purchase = MaterialPurchase.query.get_or_404(id)

    if request.method == "POST":
        old_nama_bahan = purchase.nama_bahan
        old_jumlah = purchase.jumlah
        old_total = purchase.total_harga
        # Deskripsi lama untuk mencari data transaksi
        old_desc = f"Beli Stok: {old_nama_bahan} ({old_jumlah} {purchase.satuan}) dari {purchase.nama_toko}"

        # === UPDATE DATA ===
        purchase.nama_bahan = request.form.get("nama_bahan", "").strip().title()
        purchase.nama_toko = request.form.get("nama_toko")
        purchase.jumlah = float(request.form.get("jumlah", 0))
        purchase.satuan = request.form.get("satuan")
        purchase.harga_satuan = float(request.form.get("harga_satuan", 0))
        purchase.total_harga = purchase.jumlah * purchase.harga_satuan
        purchase.keterangan = request.form.get("keterangan")
        
        lokasi_gudang = request.form.get("lokasi_tujuan", "Gudang Utama")

        # === UPDATE FILE (JIKA ADA UPLOAD BARU) ===
        file_resi_baru = request.files.get("bukti_resi")
        if file_resi_baru and file_resi_baru.filename:
            nama_file_baru = upload_file(file_resi_baru)
            purchase.bukti_resi = nama_file_baru # Ganti file lama
        
        # === KOREKSI STOK GUDANG ===
        stok_item = WarehouseItem.query.filter_by(nama_item=old_nama_bahan, lokasi_gudang=lokasi_gudang).first()
        if stok_item:
            stok_item.stok -= old_jumlah # Kembalikan stok lama
            
            # Tambah stok baru (ke item yang sama atau item baru jika nama berubah)
            if purchase.nama_bahan != old_nama_bahan:
                item_baru = WarehouseItem.query.filter_by(nama_item=purchase.nama_bahan, lokasi_gudang=lokasi_gudang).first()
                if item_baru:
                    item_baru.stok += purchase.jumlah
                else:
                    new = WarehouseItem(nama_item=purchase.nama_bahan, stok=purchase.jumlah, satuan=purchase.satuan, lokasi_gudang=lokasi_gudang)
                    db.session.add(new)
            else:
                stok_item.stok += purchase.jumlah

        # === KOREKSI KEUANGAN ===
        trx = Transaction.query.filter_by(description=old_desc, amount=old_total, category="expense").first()
        if trx:
            trx.amount = purchase.total_harga
            trx.description = f"Beli Stok: {purchase.nama_bahan} ({purchase.jumlah} {purchase.satuan}) dari {purchase.nama_toko}"
            # Jika ada file baru diupload saat edit, update juga di keuangan
            if file_resi_baru and file_resi_baru.filename:
                trx.receipt = purchase.bukti_resi

        try:
            db.session.commit()
            flash("Data berhasil diperbarui!", "success")
        except Exception as e:
            db.session.rollback()
            flash(f"Gagal update: {e}", "danger")

        return redirect(url_for("pembelian.index"))

    return render_template("pembelian/edit.html", p=purchase)