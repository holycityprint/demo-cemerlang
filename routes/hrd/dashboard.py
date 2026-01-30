import os
from flask import render_template
from flask_login import login_required, current_user
from datetime import date
from holycity.extensions import db
# Import blueprint dari __init__.py di folder yang sama
from . import hrd_bp
from models import Employee, Attendance, Kasbon

@hrd_bp.route("/")
@login_required
def dashboard():
    """Halaman utama Dashboard HRD."""
    if current_user.role not in ("admin", "hrd"):
        return "Akses ditolak", 403

    today = date.today()
    total_emp = Employee.query.count()
    
    # Hitung Hadir
    hadir = (
        Attendance.query.filter(
            db.func.date(Attendance.timestamp) == today,
            Attendance.status == "Masuk",
        )
        .distinct(Attendance.username)
        .count()
    )
    
    # Hitung Izin
    izin = (
        Attendance.query.filter(
            db.func.date(Attendance.timestamp) == today,
            Attendance.status == "Izin",
        )
        .distinct(Attendance.username)
        .count()
    )

    # Info Kasbon Aktif (Fitur Baru)
    total_kasbon_aktif = Kasbon.query.filter_by(status="Belum Lunas").count()

    return render_template(
        "hrd/dashboard.html",
        user=current_user,
        total_karyawan=total_emp,
        total_hadir=hadir,
        total_izin=izin,
        total_kasbon_aktif=total_kasbon_aktif
    )