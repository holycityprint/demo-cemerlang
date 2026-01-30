import json
import os
from datetime import datetime
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, make_response, current_app
)
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from weasyprint import HTML

# PENTING: Import csrf and db from extensions
from holycity.extensions import db, csrf

# Import services
from services.accounting_service import (
    get_summary, get_mutations, add_transaction,
    get_receivables, create_invoice, pay_invoice
)

# Import models
from models import Transaction, Invoice

accounting_bp = Blueprint(
    "accounting",
    __name__,
    url_prefix="/accounting",
    template_folder="../templates/accounting"
)

# ============================================
# DASHBOARD
# ============================================
@accounting_bp.route("/")
@login_required
def dashboard():
    if current_user.role not in ("admin", "hrd"):
        return "Akses ditolak", 403

    summary = get_summary()
    transactions = Transaction.query.order_by(Transaction.date.desc()).limit(50).all()
    current_date = datetime.utcnow().strftime('%Y-%m-%d')

    return render_template(
        "accounting/dashboard.html",
        user=current_user,
        summary=summary,
        transactions=transactions,
        current_date=current_date
    )


# ============================================
# TAMBAH TRANSAKSI
# ============================================
@accounting_bp.route("/add", methods=["POST"])
@login_required
def add_txn():
    if current_user.role not in ("admin", "hrd"):
        return "Akses ditolak", 403

    category = request.form.get("category")
    amount = request.form.get("amount")

    if not category or not amount:
        flash("Gagal: Kategori dan Jumlah (Nominal) wajib diisi!", "warning")
        return redirect(url_for("accounting.dashboard"))

    file = request.files.get("receipt")
    filename = None

    if file and file.filename:
        try:
            filename = secure_filename(file.filename)
            timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
            unique_filename = f"{timestamp}_{filename}"
            
            upload_path = os.path.join(current_app.root_path, "static", "uploads", "accounting")
            os.makedirs(upload_path, exist_ok=True)
            
            file.save(os.path.join(upload_path, unique_filename))
            filename = unique_filename
            
        except Exception as e:
            print(f"Error Upload: {e}")
            flash(f"Gagal mengupload file bukti: {e}", "danger")
            return redirect(url_for("accounting.dashboard"))

    success = add_transaction(request.form, filename)

    if success:
        flash("Transaksi berhasil disimpan.", "success")
    else:
        flash("Terjadi kesalahan sistem saat menyimpan data ke database.", "danger")

    return redirect(url_for("accounting.dashboard"))


# ============================================
# MUTASI KEUANGAN (UPDATED: FILTER TANGGAL)
# ============================================
@accounting_bp.route("/mutasi", methods=["GET", "POST"])
@login_required
def mutasi():
    if current_user.role not in ("admin", "hrd"):
        return "Akses ditolak", 403

    # Ambil Parameter dari URL (GET Request)
    mode = request.args.get("mode", "all")
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")

    # Panggil Service dengan parameter tanggal yang baru
    mutations = get_mutations(mode, start_date, end_date)
    
    return render_template(
        "accounting/mutasi.html",
        user=current_user,
        mutations=mutations,
        selected_mode=mode,
        start_date=start_date, # Kirim balik ke HTML agar input tetap terisi
        end_date=end_date      # Kirim balik ke HTML agar input tetap terisi
    )


# ============================================
# EXPORT PDF MUTASI
# ============================================
@accounting_bp.route("/mutasi/pdf/<mode>")
@login_required
def export_mutasi_pdf(mode):
    if current_user.role not in ("admin", "hrd"):
        return "Akses ditolak", 403

    # Saat ini PDF export masih menggunakan mode saja (bisa dikembangkan nanti untuk tanggal)
    mutations = get_mutations(mode)
    today = datetime.utcnow().date()
    
    html = render_template(
        "accounting/mutasi_pdf.html",
        mutations=mutations,
        mode=mode,
        today=today,
        user=current_user
    )
    
    pdf = HTML(string=html).write_pdf()
    
    response = make_response(pdf)
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = f"inline; filename=laporan_keuangan_{mode}_{today}.pdf"
    
    return response


# ============================================
# MANAJEMEN INVOICE & PIUTANG
# ============================================

@accounting_bp.route("/invoices")
@login_required
def invoice_list():
    if current_user.role not in ("admin", "hrd"):
        return "Akses ditolak", 403

    receivables = get_receivables()
    all_invoices = Invoice.query.order_by(Invoice.date.desc()).all()
    
    today_date_obj = datetime.utcnow().date()
    today_str = today_date_obj.strftime('%Y-%m-%d')
    
    return render_template(
        "accounting/invoices.html",
        user=current_user,
        receivables=receivables,
        invoices=all_invoices,
        current_date_obj=today_date_obj, 
        current_date=today_str           
    )

# ============================================
# ADD INVOICE
# ============================================
@accounting_bp.route("/invoices/add", methods=["POST"])
@csrf.exempt 
@login_required
def add_invoice():
    if current_user.role not in ("admin", "hrd"):
        return "Akses ditolak", 403

    client = request.form.get("client_name")
    project = request.form.get("project_desc")
    tgl = request.form.get("date")
    tempo = request.form.get("due_date")

    items_name = request.form.getlist("item_name[]")
    items_qty = request.form.getlist("qty[]")
    items_price = request.form.getlist("price[]")

    items_data = []
    grand_total = 0

    for i in range(len(items_name)):
        if items_name[i].strip(): 
            try:
                qty = float(items_qty[i]) if items_qty[i] else 0
                price = float(items_price[i]) if items_price[i] else 0
            except ValueError:
                qty = 0
                price = 0
                
            total = qty * price
            grand_total += total
            items_data.append({
                "name": items_name[i],
                "qty": qty,
                "price": price,
                "total": total
            })

    items_json = json.dumps(items_data)

    try:
        new_inv = Invoice(
            invoice_no=f"INV-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
            client_name=client,
            project_desc=project,
            date=datetime.strptime(tgl, '%Y-%m-%d').date() if tgl else datetime.utcnow().date(),
            due_date=datetime.strptime(tempo, '%Y-%m-%d').date() if tempo else None,
            total_amount=grand_total,
            paid_amount=0,
            items=items_json, 
            status="Unpaid"
        )

        db.session.add(new_inv)
        db.session.commit()
        flash("Invoice berhasil dibuat.", "success")
        
    except Exception as e:
        print(f"ERROR DATABASE: {e}")
        db.session.rollback()
        flash(f"Terjadi kesalahan database: {e}", "danger")
    
    return redirect(url_for("accounting.invoice_list"))

@accounting_bp.route("/invoices/pay/<int:id>", methods=["POST"])
@login_required
def process_payment(id):
    if current_user.role not in ("admin", "hrd"):
        return "Akses ditolak", 403

    amount = request.form.get("pay_amount")
    account = request.form.get("account")
    
    success, msg = pay_invoice(id, amount, account)
    
    if success:
        flash(msg, "success")
    else:
        flash(msg, "danger")
        
    return redirect(url_for("accounting.invoice_list"))

# ============================================
# PRINT INVOICE
# ============================================
@accounting_bp.route("/invoices/print/<int:id>")
@login_required
def print_invoice(id):
    if current_user.role not in ("admin", "hrd"):
        return "Akses ditolak", 403

    invoice = Invoice.query.get_or_404(id)
    
    try:
        items_data = json.loads(invoice.items)
    except:
        items_data = invoice.items

    html = render_template("accounting/invoice_pdf.html", invoice=invoice, items_data=items_data)
    pdf = HTML(string=html).write_pdf()
    
    response = make_response(pdf)
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = f"inline; filename={invoice.invoice_no}.pdf"
    return response

# ============================================
# EDIT INVOICE (DENGAN FIX CSRF EXEMPT)
# ============================================
@accounting_bp.route('/invoices/edit/<int:invoice_id>', methods=['GET', 'POST'])
@csrf.exempt  # <--- INI KUNCI PERBAIKANNYA
@login_required
def edit_invoice(invoice_id):
    if current_user.role not in ("admin", "hrd"):
        return "Akses ditolak", 403

    invoice = Invoice.query.get_or_404(invoice_id)
    
    if request.method == 'POST':
        invoice.client_name = request.form.get('client_name')
        invoice.project_desc = request.form.get('project_desc')
        
        tgl_str = request.form.get('date')
        due_str = request.form.get('due_date')
        if tgl_str:
            invoice.date = datetime.strptime(tgl_str, '%Y-%m-%d').date()
        if due_str:
            invoice.due_date = datetime.strptime(due_str, '%Y-%m-%d').date()
            
        items_name = request.form.getlist("item_name[]")
        items_qty = request.form.getlist("qty[]")
        items_price = request.form.getlist("price[]")

        items_data = []
        grand_total = 0

        for i in range(len(items_name)):
            if items_name[i].strip():
                try:
                    qty = float(items_qty[i]) if items_qty[i] else 0
                    price = float(items_price[i]) if items_price[i] else 0
                except ValueError:
                    qty = 0
                    price = 0
                    
                total = qty * price
                grand_total += total
                items_data.append({
                    "name": items_name[i],
                    "qty": qty,
                    "price": price,
                    "total": total
                })
        
        invoice.items = json.dumps(items_data)
        invoice.total_amount = grand_total 
        
        paid_input = request.form.get('paid_amount')
        if paid_input:
             try:
                invoice.paid_amount = float(paid_input)
             except ValueError:
                pass

        if invoice.paid_amount >= invoice.total_amount:
            invoice.status = 'Paid'
        elif invoice.paid_amount > 0:
            invoice.status = 'Partial'
        else:
            invoice.status = 'Unpaid'

        db.session.commit()
        flash('Invoice berhasil diperbarui.', 'success')
        return redirect(url_for('accounting.print_invoice', id=invoice.id))
    
    try:
        items_list = json.loads(invoice.items)
    except:
        items_list = [] 

    return render_template('accounting/edit_invoice.html', invoice=invoice, items_list=items_list)