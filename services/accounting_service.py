from datetime import datetime
from sqlalchemy import func, case, extract
from holycity.extensions import db
from models import Transaction, Invoice 

# ==========================================
#  SECTION 1: DASHBOARD & TRANSAKSI
# ==========================================

def get_summary():
    """Hitung saldo, pendapatan, pengeluaran bulan berjalan."""
    now = datetime.utcnow()
    # Awal bulan ini
    month_start = datetime(now.year, now.month, 1).date()

    # Hitung Income bulan ini
    income = (db.session.query(func.sum(Transaction.amount))
              .filter(Transaction.category == "income",
                      Transaction.date >= month_start)
              .scalar() or 0.0)

    # Hitung Expense bulan ini
    expense = (db.session.query(func.sum(Transaction.amount))
               .filter(Transaction.category == "expense",
                       Transaction.date >= month_start)
               .scalar() or 0.0)

    # Hitung Saldo Total (Semua waktu, Income - Expense)
    # Menggunakan case conditional aggregation agar lebih efisien
    balance = (db.session.query(func.sum(
                    case((Transaction.category == "income", Transaction.amount),
                         else_=-Transaction.amount)))
               .scalar() or 0.0)

    return {"income": income, "expense": expense, "balance": balance}


def get_mutations(mode="all", start_date=None, end_date=None):
    """
    Ambil daftar mutasi keuangan dengan fitur Filter:
    - mode: 'all', 'income', atau 'expense'
    - start_date: Tanggal awal (opsional)
    - end_date: Tanggal akhir (opsional)
    """
    query = Transaction.query

    # 1. Filter Kategori (Pemasukan / Pengeluaran)
    if mode == "income":
        query = query.filter(Transaction.category == "income")
    elif mode == "expense":
        query = query.filter(Transaction.category == "expense")
    
    # 2. Filter Rentang Tanggal
    if start_date:
        query = query.filter(Transaction.date >= start_date)
    
    if end_date:
        query = query.filter(Transaction.date <= end_date)

    # 3. Urutkan dari yang terbaru
    return query.order_by(Transaction.date.desc()).all()


def add_transaction(data, filename=None):
    """
    Tambah transaksi baru ke database.
    Menerima:
    - data: request.form (Dictionary like object)
    - filename: string nama file (opsional)
    """
    
    # 1. PROSES TANGGAL
    date_str = data.get("date")
    if date_str:
        try:
            txn_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            txn_date = datetime.utcnow().date()
    else:
        txn_date = datetime.utcnow().date()

    # 2. PROSES AMOUNT
    try:
        raw_amount = data.get("amount", 0)
        if raw_amount == "":
            amount_val = 0.0
        else:
            amount_val = float(raw_amount)
    except ValueError:
        amount_val = 0.0

    # 3. SIMPAN KE DATABASE
    txn = Transaction(
        date=txn_date,
        category=data.get("category"),
        description=data.get("description"),
        source=data.get("source"),
        account=data.get("account"),
        amount=amount_val,
        receipt=filename,
    )
    
    try:
        db.session.add(txn)
        db.session.commit()
        return True
    except Exception as e:
        print(f"Error saving transaction: {e}")
        db.session.rollback()
        return False


# ==========================================
#  SECTION 2: INVOICE & PIUTANG (WAJIB ADA)
# ==========================================

def get_receivables():
    """Mengambil daftar invoice yang belum lunas (Piutang)"""
    invoices = Invoice.query.filter(Invoice.status != 'Paid').order_by(Invoice.due_date.asc()).all()
    
    # Hitung total sisa tagihan
    total_piutang = sum(inv.get_remaining() for inv in invoices)
    
    return {
        "list": invoices,
        "total_outstanding": total_piutang
    }


def create_invoice(data):
    """Membuat Invoice Baru"""
    # Generate No Invoice Sederhana (Contoh: INV-YYYYMMDDHHMM)
    timestamp_code = datetime.utcnow().strftime('%Y%m%d%H%M')
    inv_no = f"INV-{timestamp_code}"
    
    try:
        amount = float(data.get("total_amount", 0))
    except (ValueError, TypeError):
        amount = 0.0

    # Parsing Tanggal
    try:
        date_obj = datetime.strptime(data.get("date"), "%Y-%m-%d").date()
    except:
        date_obj = datetime.utcnow().date()

    try:
        due_date_obj = datetime.strptime(data.get("due_date"), "%Y-%m-%d").date()
    except:
        due_date_obj = datetime.utcnow().date()

    new_inv = Invoice(
        invoice_no=inv_no,
        date=date_obj,
        due_date=due_date_obj,
        client_name=data.get("client_name"),
        project_desc=data.get("project_desc"),
        total_amount=amount,
        paid_amount=0,
        status="Unpaid",
        items=data.get("items")
    )
    
    try:
        db.session.add(new_inv)
        db.session.commit()
        return new_inv
    except Exception as e:
        print(f"Error creating invoice: {e}")
        db.session.rollback()
        return None


def pay_invoice(invoice_id, payment_amount, account_type="Kas Tunai"):
    """
    Mencatat pembayaran cicilan/pelunasan invoice.
    Otomatis membuat record Transaksi Pemasukan (Income).
    """
    invoice = Invoice.query.get(invoice_id)
    if not invoice:
        return False, "Invoice tidak ditemukan"

    try:
        payment_amount = float(payment_amount)
    except ValueError:
        return False, "Nominal tidak valid"

    remaining = invoice.total_amount - invoice.paid_amount

    if payment_amount > remaining + 100: # Toleransi 100 perak
        return False, "Jumlah bayar melebihi sisa tagihan!"

    # 1. Update Invoice
    invoice.paid_amount += payment_amount
    
    if invoice.paid_amount >= invoice.total_amount:
        invoice.status = "Paid"
    else:
        invoice.status = "Partial"

    # 2. Buat Transaksi Otomatis (Masuk ke Kas)
    txn = Transaction(
        date=datetime.utcnow().date(),
        category="income",
        description=f"Pembayaran Invoice {invoice.invoice_no} ({invoice.client_name})",
        source=invoice.client_name,
        account=account_type,
        amount=payment_amount
    )

    try:
        db.session.add(txn)
        db.session.commit()
        return True, "Pembayaran berhasil dicatat"
    except Exception as e:
        db.session.rollback()
        return False, str(e)