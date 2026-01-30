import json
import re # PENTING: Untuk fitur rollback/baca log
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required
from datetime import datetime
from holycity.extensions import db, csrf
# Import required models
from models import ProductionArticle, ProductionStep, WarehouseItem, Invoice 

import os
from werkzeug.utils import secure_filename

produksi_bp = Blueprint("produksi", __name__, url_prefix="/produksi")

UPLOAD_FOLDER = os.path.join("static", "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# 1. INDEX (ARTICLE LIST)
@produksi_bp.route("/")
@login_required
def index():
    articles = ProductionArticle.query.order_by(ProductionArticle.tanggal_dibuat.desc()).all()
    return render_template("produksi/index.html", articles=articles)

# 2. ADD NEW ARTICLE
@csrf.exempt
@produksi_bp.route("/tambah_artikel", methods=["GET", "POST"])
@login_required
def tambah_artikel():
    if request.method == "POST":
        nama = request.form.get("nama_artikel", "").strip()
        ket = request.form.get("keterangan")
        file = request.files.get("gambar")

        if not nama:
            flash("Nama artikel wajib diisi.", "danger")
            return redirect(url_for("produksi.tambah_artikel"))

        filename = None
        if file and file.filename:
            filename = secure_filename(file.filename)
            file.save(os.path.join(UPLOAD_FOLDER, filename))

        artikel = ProductionArticle(nama_artikel=nama, keterangan=ket, gambar=filename)
        db.session.add(artikel)
        db.session.commit()

        # Create standard steps automatically
        default_steps = [
            "Pemakaian Bahan", "Cutting", "Sablon", "Jahit",
            "QC", "Buang Benang", "Steam", "Packing", "Kirim"
        ]
        for tahap in default_steps:
            step = ProductionStep(article_id=artikel.id, tahap=tahap, status="proses")
            db.session.add(step)
        db.session.commit()

        flash(f"Artikel '{nama}' berhasil dibuat.", "success")
        return redirect(url_for("produksi.detail_artikel", artikel_id=artikel.id))

    return render_template("produksi/tambah_artikel.html")

# ====================================================================
# 3. ARTICLE DETAIL
# ====================================================================
@produksi_bp.route("/<int:artikel_id>")
@login_required
def detail_artikel(artikel_id):
    article = ProductionArticle.query.get_or_404(artikel_id)
    
    steps_data = [
        {
            "id": s.id,
            "tahap": s.tahap,
            "status": s.status,
            "tanggal_update": s.tanggal_update.strftime("%d %b %Y"),
            "is_posted": s.is_posted,
            "keterangan": s.keterangan,
            "kategori": s.kategori,
            "ukuran": s.ukuran,
            "jenis_bahan": s.jenis_bahan,
            "metode_sablon": s.metode_sablon,
            "harga_cutting": s.harga_cutting,
            "harga_jahit": s.harga_jahit,
            "harga_total": s.harga_total
        }
        for s in article.steps
    ]

    return render_template(
        "produksi/detail_artikel.html",
        article=article,
        steps_data=steps_data,
    )

# ====================================================================
# 4. EDIT PRODUCTION STEP (ENTERPRISE LOGIC)
# ====================================================================
@csrf.exempt
@produksi_bp.route("/step/<int:step_id>/edit", methods=["GET", "POST"])
@login_required
def edit_step(step_id):
    step = ProductionStep.query.get_or_404(step_id)

    # -----------------------------------------------------------
    # SKENARIO A: KHUSUS PEMAKAIAN BAHAN (LOGIKA LOCK & DEDUCT)
    # -----------------------------------------------------------
    if step.tahap == "Pemakaian Bahan":
        # Hanya tampilkan material yang ada stoknya
        materials = WarehouseItem.query.filter(WarehouseItem.stok > 0).order_by(WarehouseItem.nama_item.asc()).all()

        if request.method == "POST":
            # Jika sudah diposting/dikunci, user hanya bisa update status & notes (Stok aman)
            if step.is_posted:
                status_kerja = request.form.get("status_pengerjaan")
                step.status = "selesai" if status_kerja == "Selesai" else "proses"
                # Update catatan tanpa menghapus log sistem
                catatan_baru = request.form.get("notes", "")
                # Pertahankan log [Ambil: ...]
                log_lama = re.search(r"\[Ambil: .+?\]", step.keterangan or "")
                if log_lama:
                    step.keterangan = f"{catatan_baru} {log_lama.group(0)}".strip()
                else:
                    step.keterangan = catatan_baru
                
                db.session.commit()
                flash("Status berhasil diperbarui.", "success")
                return redirect(url_for("produksi.detail_artikel", artikel_id=step.article_id))

            # --- PROSES PENGURANGAN STOK (Hanya jika belum posted) ---
            mat_id = request.form.get("material_id") or request.form.get("material_id_acc")
            qty_input = request.form.get("qty_ambil")
            satuan_input = request.form.get("satuan_ambil")
            detail_warna = request.form.get("keterangan") # detail warna/opsional
            catatan_user = request.form.get("notes", "")
            status_kerja = request.form.get("status_pengerjaan")

            if mat_id and qty_input:
                try:
                    qty = float(qty_input)
                    item_gudang = WarehouseItem.query.get(mat_id)

                    if item_gudang:
                        if item_gudang.stok >= qty:
                            # 1. Kurangi Stok Gudang
                            item_gudang.stok -= qty
                            item_gudang.last_updated = datetime.utcnow()

                            # 2. Update Data Produksi
                            step.jumlah = qty
                            step.satuan = satuan_input 
                            step.warna_bahan = detail_warna or item_gudang.nama_item
                            
                            # 3. Buat Log Sistem (Penting untuk Rollback)
                            info_ambil = f"[Ambil: {item_gudang.nama_item} - {qty} {satuan_input}]"
                            step.keterangan = f"{catatan_user} {info_ambil}".strip()
                            
                            # 4. Kunci Data
                            step.is_posted = True 
                            step.status = "selesai" if status_kerja == "Selesai" else "proses"
                            step.tanggal_update = datetime.utcnow()
                            
                            db.session.commit()
                            flash(f"✅ Stok '{item_gudang.nama_item}' berkurang {qty} {item_gudang.satuan}. Data terkunci.", "success")
                            return redirect(url_for("produksi.detail_artikel", artikel_id=step.article_id))
                        else:
                            flash(f"❌ Gagal! Stok gudang tidak cukup. Sisa: {item_gudang.stok}", "danger")
                    else:
                        flash("Item gudang tidak ditemukan.", "danger")
                except ValueError:
                    flash("Jumlah harus berupa angka valid.", "danger")
            else:
                # Jika user hanya simpan status tanpa pilih bahan (misal baru mulai)
                step.status = "selesai" if status_kerja == "Selesai" else "proses"
                step.keterangan = catatan_user
                db.session.commit()
                flash("Status diperbarui (Belum ada bahan diambil).", "info")
                return redirect(url_for("produksi.detail_artikel", artikel_id=step.article_id))

        # Render Template Khusus Bahan
        return render_template("produksi/update_step_bahan.html", project=step.article, materials=materials, step=step)

    # -----------------------------------------------------------
    # SKENARIO B: TAHAP LAINNYA (Logic Lama - Cutting, Jahit, dll)
    # -----------------------------------------------------------
    stok_gudang = WarehouseItem.query.order_by(WarehouseItem.nama_item.asc()).all()

    if request.method == "POST":
        step.status = request.form.get("status")
        step.keterangan = request.form.get("keterangan")
        step.tanggal_update = datetime.utcnow()

        # LOGIC: CUTTING & SEWING (UPAH)
        if step.tahap in ["Cutting", "Jahit"]:
            data_jumlah = {}
            data_harga = {}
            kategori_ukuran = {
                "regular": ["S", "M", "L", "XL"],
                "big_size": ["2XL", "3XL", "4XL", "5XL"],
                "jumbo": ["6XL", "7XL"],
                "ladies": ["S", "M", "L", "XL"],
                "ladies_oversize": ["S", "M", "L", "XL"],
                "kids_4th": ["6", "8", "10", "12"],
                "ladies_junior": ["6", "8", "10", "12", "14"],
                "oversize": ["S", "M", "L", "XL"],
                "kulot": ["S", "M", "L", "XL"],
                "celana_pendek_dewasa": ["S", "M", "L", "XL"]
            }

            total_harga = 0.0
            for kategori, daftar in kategori_ukuran.items():
                data_jumlah[kategori] = {}
                data_harga[kategori] = {}
                for u in daftar:
                    jml = request.form.get(f"{kategori}_{u}")
                    if jml:
                        try: jml = float(jml)
                        except: jml = 0
                        data_jumlah[kategori][u] = jml

                    harga_field = f"harga_cutting_{kategori}_{u}" if step.tahap == "Cutting" else f"harga_jahit_{kategori}_{u}"
                    hrg = request.form.get(harga_field)
                    if hrg:
                        try: hrg = float(hrg)
                        except: hrg = 0
                        data_harga[kategori][u] = hrg
                        total_harga += hrg
                    else:
                        data_harga[kategori][u] = 0

            step.ukuran_data = {"jumlah": data_jumlah, "harga": data_harga}
            if step.tahap == "Cutting": step.harga_cutting = total_harga
            else: step.harga_jahit = total_harga

        # LOGIC: OTHERS
        elif step.tahap == "Sablon":
            step.metode_sablon = request.form.get("metode_sablon")
        elif step.tahap == "Kirim":
            step.ekspedisi = request.form.get("ekspedisi")
            step.jumlah = request.form.get("jumlah")
        elif step.tahap == "Packing":
            step.jumlah = request.form.get("jumlah")

        # LOGIC: AUTO ADD FINISHED GOODS (PACKING COMPLETED)
        if step.tahap == "Packing" and step.status == "selesai" and not step.is_posted:
            try:
                qty_finish = float(step.jumlah or 0)
                if qty_finish > 0:
                    nama_barang_jadi = f"{step.article.nama_artikel} (Finish)"
                    stok_item = WarehouseItem.query.filter_by(nama_item=nama_barang_jadi, lokasi_gudang="Gudang Utama").first()
                    
                    if stok_item:
                        stok_item.stok += qty_finish
                        stok_item.last_updated = datetime.utcnow()
                    else:
                        new_item = WarehouseItem(
                            nama_item=nama_barang_jadi, kategori="Barang Jadi", stok=qty_finish,
                            satuan="Pcs", lokasi_gudang="Gudang Utama", lokasi_rak="Area Packing",
                            last_updated=datetime.utcnow()
                        )
                        db.session.add(new_item)
                    
                    step.is_posted = True
                    flash(f"✅ Otomatis menambah {qty_finish} Pcs '{nama_barang_jadi}' ke Gudang Utama!", "success")
            except ValueError:
                pass

        db.session.commit()
        flash(f"Tahap '{step.tahap}' berhasil diperbarui.", "success")
        return redirect(url_for("produksi.detail_artikel", artikel_id=step.article_id))

    return render_template("produksi/edit_step.html", step=step, stok_gudang=stok_gudang)

# ====================================================================
# 5. NEW ROUTE: ROLLBACK / BATAL PEMAKAIAN BAHAN (REVISI)
# ====================================================================
@produksi_bp.route("/step/<int:step_id>/rollback", methods=["POST"])
@login_required
def rollback_step_bahan(step_id):
    """
    Fitur Darurat: Mengembalikan stok ke gudang jika admin salah input.
    Membaca nama item dari log keterangan.
    """
    step = ProductionStep.query.get_or_404(step_id)

    if step.tahap != "Pemakaian Bahan" or not step.is_posted:
        flash("Tidak bisa rollback (Data belum diposting atau bukan tahap bahan).", "warning")
        return redirect(url_for('produksi.detail_artikel', artikel_id=step.article_id))

    # Ekstrak Nama Item dari string: "[Ambil: Nama Item - 10.0 Kg]"
    match = re.search(r"\[Ambil: (.+?) -", step.keterangan or "")
    
    if match:
        nama_item = match.group(1)
        qty_kembali = step.jumlah or 0
        
        # Cari Item di Gudang
        item_gudang = WarehouseItem.query.filter_by(nama_item=nama_item).first()
        
        if item_gudang:
            # KEMBALIKAN STOK
            item_gudang.stok += qty_kembali
            item_gudang.last_updated = datetime.utcnow()
            
            # RESET STEP (Buka Kunci)
            step.is_posted = False
            step.status = "proses"
            step.jumlah = 0
            # Tambahkan log rollback agar terlacak
            step.keterangan = f"{step.keterangan} | [REVISI: Stok dikembalikan +{qty_kembali}]"
            
            db.session.commit()
            flash(f"✅ REVISI BERHASIL: Stok '{nama_item}' dikembalikan (+{qty_kembali}). Silakan input ulang.", "warning")
        else:
            flash(f"Gagal: Item '{nama_item}' tidak ditemukan di database gudang. Hubungi IT.", "danger")
    else:
        # Fallback jika format teks log rusak
        step.is_posted = False
        step.keterangan += " | [Reset Status Manual - Stok Tidak Kembali Otomatis]"
        db.session.commit()
        flash("Format data tidak terbaca otomatis. Status di-reset, tapi stok HARUS dicek manual!", "warning")

    return redirect(url_for('produksi.edit_step', step_id=step.id))


# 6. DELETE ARTICLE
@csrf.exempt
@produksi_bp.route("/<int:artikel_id>/hapus", methods=["POST"])
@login_required
def hapus_artikel(artikel_id):
    article = ProductionArticle.query.get_or_404(artikel_id)
    try:
        for step in article.steps:
            step.article_id = None
        db.session.delete(article)
        db.session.commit()
        flash("Artikel berhasil dihapus.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Gagal hapus: {e}", "danger")
    return redirect(url_for("produksi.index"))

# 7. CREATE FROM INVOICE (AUTO GENERATE)
@produksi_bp.route("/create-from-invoice/<int:invoice_id>")
@login_required
def create_from_invoice(invoice_id):
    inv = Invoice.query.get_or_404(invoice_id)
    
    nama_artikel_baru = f"{inv.project_desc} (Ref: {inv.invoice_no})"
    cek_artikel = ProductionArticle.query.filter_by(nama_artikel=nama_artikel_baru).first()
    
    if cek_artikel:
        flash("Artikel produksi untuk invoice ini sudah ada.", "warning")
        return redirect(url_for('produksi.detail_artikel', artikel_id=cek_artikel.id))

    try:
        items_list = json.loads(inv.items)
        items_str = ", ".join([f"{i['name']} ({i['qty']}x)" for i in items_list])
    except:
        items_str = inv.items

    new_article = ProductionArticle(
        nama_artikel=nama_artikel_baru,
        keterangan=f"Auto-generated from Invoice #{inv.invoice_no}\nKlien: {inv.client_name}\nItem: {items_str}",
        tanggal_dibuat=datetime.utcnow()
    )
    db.session.add(new_article)
    db.session.commit()

    default_steps = [
        "Pemakaian Bahan", "Cutting", "Sablon", "Jahit",
        "QC", "Buang Benang", "Steam", "Packing", "Kirim"
    ]
    
    for tahap in default_steps:
        step = ProductionStep(article_id=new_article.id, tahap=tahap, status="proses")
        db.session.add(step)
    
    db.session.commit()
    
    flash(f"Berhasil! Pesanan '{inv.client_name}' telah masuk ke antrian produksi.", "success")
    return redirect(url_for('produksi.detail_artikel', artikel_id=new_article.id))