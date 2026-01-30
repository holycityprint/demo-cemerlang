import json
from flask import Blueprint, render_template, request, make_response, redirect, url_for, flash
from flask_login import login_required
from weasyprint import HTML
from holycity.extensions import db, csrf
from models import (
    MarketingProspect, MarketingLead, MarketingProject, MarketingFollowUp, 
    Quotation
)
from datetime import datetime

# =====================================================
# === INISIALISASI BLUEPRINT MARKETING ===============
# =====================================================
marketing_bp = Blueprint(
    'marketing',
    __name__,
    template_folder='../templates',
    url_prefix='/marketing'
)

# =====================================================
# === DASHBOARD MARKETING (UPDATED) ===================
# =====================================================
@marketing_bp.route('/')
@login_required
def marketing_dashboard():
    """Dashboard utama marketing dengan statistik real-time"""
    
    # 1. Ambil Statistik Utama
    total_prospects = MarketingProspect.query.count()
    total_leads = MarketingLead.query.count()
    total_projects = MarketingProject.query.count()
    total_quotes = Quotation.query.count()

    # 2. Ambil Data Terbaru (Untuk Tabel Ringkasan)
    recent_leads = MarketingLead.query.order_by(MarketingLead.created_at.desc()).limit(5).all()
    recent_quotes = Quotation.query.order_by(Quotation.created_at.desc()).limit(5).all()

    # 3. Data untuk Chart (Lead Pipeline)
    # Menghitung jumlah lead berdasarkan tahapannya (stage)
    stages = db.session.query(
        MarketingLead.stage, 
        db.func.count(MarketingLead.stage)
    ).group_by(MarketingLead.stage).all()
    
    if stages:
        stage_labels = [s[0] for s in stages]
        stage_data = [s[1] for s in stages]
    else:
        stage_labels = ['Baru', 'Proses', 'Deal', 'Batal']
        stage_data = [0, 0, 0, 0]

    return render_template(
        'marketing/dashboard.html',
        title="Dashboard Marketing",
        
        # Stats Variables
        total_prospects=total_prospects,
        total_leads=total_leads,
        total_projects=total_projects,
        total_quotes=total_quotes,
        
        # Table Data
        recent_leads=recent_leads,
        recent_quotes=recent_quotes,
        
        # Chart Data
        stage_labels=stage_labels,
        stage_data=stage_data
    )


# =====================================================
# === DATA LEADS / PROSPEK ============================
# =====================================================
@marketing_bp.route('/leads')
@login_required
def marketing_leads():
    """Daftar prospek dan leads marketing"""
    try:
        prospects = MarketingProspect.query.order_by(MarketingProspect.created_at.desc()).all()
    except Exception:
        prospects = MarketingProspect.query.order_by(MarketingProspect.id.desc()).all()

    try:
        leads = MarketingLead.query.order_by(MarketingLead.created_at.desc()).all()
    except Exception:
        leads = MarketingLead.query.order_by(MarketingLead.id.desc()).all()

    return render_template(
        'marketing/leads.html',
        title="Data Leads",
        prospects=prospects,
        leads=leads
    )


# =====================================================
# === CAMPAIGNS =======================================
# =====================================================
@marketing_bp.route('/campaigns')
@login_required
def marketing_campaigns():
    """Halaman kampanye promosi"""
    return render_template(
        'marketing/campaigns.html',
        title="Campaign Promosi"
    )


# =====================================================
# === CLIENTS / CUSTOMER ==============================
# =====================================================
@marketing_bp.route('/clients')
@login_required
def marketing_clients():
    """Daftar pelanggan atau klien"""
    return render_template(
        'marketing/clients.html',
        title="Customer / Client List"
    )


# =====================================================
# === TARGETS & PERFORMANCE ===========================
# =====================================================
@marketing_bp.route('/targets')
@login_required
def marketing_targets():
    """Target dan performa tim marketing"""
    try:
        projects = MarketingProject.query.order_by(MarketingProject.created_at.desc()).all()
    except Exception:
        projects = MarketingProject.query.order_by(MarketingProject.id.desc()).all()

    try:
        followups = MarketingFollowUp.query.order_by(MarketingFollowUp.date.desc()).all()
    except Exception:
        followups = MarketingFollowUp.query.order_by(MarketingFollowUp.id.desc()).all()

    return render_template(
        'marketing/targets.html',
        title="Target & Kinerja Tim",
        projects=projects,
        followups=followups
    )


# =====================================================
# === SURAT PENAWARAN (QUOTATION SYSTEM) ==============
# =====================================================

# 1. LIST PENAWARAN
@marketing_bp.route("/quotations")
@login_required
def quotations():
    quotes = Quotation.query.order_by(Quotation.date.desc()).all()
    return render_template("marketing/quotations.html", quotes=quotes, title="Daftar Penawaran")

# 2. BUAT PENAWARAN BARU
@csrf.exempt
@marketing_bp.route("/quotations/add", methods=["GET", "POST"])
@login_required
def add_quotation():
    if request.method == "POST":
        # Generate No Quote Otomatis
        count = Quotation.query.count() + 1
        quote_no = f"QTY-{datetime.now().strftime('%y%m')}{count:04d}" # QTY-26010001
        
        # Ambil Item
        items_name = request.form.getlist("item_name[]")
        items_qty = request.form.getlist("qty[]")
        items_price = request.form.getlist("price[]")
        
        items_data = []
        grand_total = 0
        for i in range(len(items_name)):
            if items_name[i].strip():
                try:
                    qty = float(items_qty[i] or 0)
                    price = float(items_price[i] or 0)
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

        # Parsing Dates
        date_str = request.form.get("date")
        valid_until_str = request.form.get("valid_until")
        
        date_obj = datetime.strptime(date_str, "%Y-%m-%d") if date_str else datetime.utcnow()
        valid_obj = datetime.strptime(valid_until_str, "%Y-%m-%d") if valid_until_str else datetime.utcnow()

        new_quote = Quotation(
            quote_no=quote_no,
            client_name=request.form.get("client_name"),
            client_company=request.form.get("client_company"),
            client_address=request.form.get("client_address"),
            date=date_obj,
            valid_until=valid_obj,
            subject=request.form.get("subject"),
            items=json.dumps(items_data),
            total_amount=grand_total,
            notes=request.form.get("notes"),
            status="Sent"
        )
        
        db.session.add(new_quote)
        db.session.commit()
        flash("Surat Penawaran berhasil dibuat!", "success")
        return redirect(url_for("marketing.quotations")) # Redirect ke list

    return render_template("marketing/add_quotation.html", title="Buat Penawaran Baru")

# 3. PRINT PDF PENAWARAN (Desain Modern)
@marketing_bp.route("/quotations/print/<int:id>")
@login_required
def print_quotation(id):
    quote = Quotation.query.get_or_404(id)
    try:
        items_data = json.loads(quote.items)
    except:
        items_data = []
        
    html = render_template("marketing/quotation_pdf.html", quote=quote, items_data=items_data)
    pdf = HTML(string=html).write_pdf()
    
    response = make_response(pdf)
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = f"inline; filename={quote.quote_no}.pdf"
    return response


# =====================================================
# === FUNGSI TAMBAHAN UNTUK INPUT / CRUD DATA =========
# =====================================================
@marketing_bp.route('/add_prospect', methods=['POST'])
@login_required
def add_prospect():
    """Tambah data prospek baru"""
    name = request.form.get('client_name')
    company = request.form.get('company')
    contact = request.form.get('contact')
    email = request.form.get('email')
    source = request.form.get('source')

    if not name:
        flash("Nama prospek wajib diisi!", "danger")
        return redirect(url_for('marketing.marketing_leads'))

    new_data = MarketingProspect(
        client_name=name,
        company=company,
        contact=contact,
        email=email,
        source=source
    )
    db.session.add(new_data)
    db.session.commit()
    flash("Prospek baru berhasil ditambahkan!", "success")
    return redirect(url_for('marketing.marketing_leads'))


@marketing_bp.route('/add_lead', methods=['POST'])
@login_required
def add_lead():
    """Tambah lead baru"""
    lead = MarketingLead(
        prospect_id=request.form.get('prospect_id'),
        product_interest=request.form.get('product_interest'),
        estimated_value=request.form.get('estimated_value'),
        stage=request.form.get('stage'),
        notes=request.form.get('notes')
    )
    db.session.add(lead)
    db.session.commit()
    flash("Lead baru berhasil ditambahkan!", "success")
    return redirect(url_for('marketing.marketing_leads'))


@marketing_bp.route('/add_project', methods=['POST'])
@login_required
def add_project():
    """Tambah proyek baru"""
    project = MarketingProject(
        lead_id=request.form.get('lead_id'),
        project_name=request.form.get('project_name'),
        start_date=datetime.strptime(request.form.get('start_date'), '%Y-%m-%d') if request.form.get('start_date') else None,
        end_date=datetime.strptime(request.form.get('end_date'), '%Y-%m-%d') if request.form.get('end_date') else None,
        status=request.form.get('status'),
        budget=request.form.get('budget'),
        remarks=request.form.get('remarks')
    )
    db.session.add(project)
    db.session.commit()
    flash("Project baru berhasil ditambahkan!", "success")
    return redirect(url_for('marketing.marketing_targets'))


@marketing_bp.route('/add_followup', methods=['POST'])
@login_required
def add_followup():
    """Tambah follow-up baru"""
    followup = MarketingFollowUp(
        project_id=request.form.get('project_id'),
        contact_person=request.form.get('contact_person'),
        method=request.form.get('method'),
        result=request.form.get('result')
    )
    db.session.add(followup)
    db.session.commit()
    flash("Follow-up berhasil ditambahkan!", "success")
    return redirect(url_for('marketing.marketing_targets'))