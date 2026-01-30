import os
from flask import Blueprint

# --- PERBAIKAN PATH ---
# Kita arahkan ke folder 'templates' utama, bukan 'templates/hrd'
# Agar saat render_template("hrd/list_kasbon.html") jalurnya pas.
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
TEMPLATE_DIR = os.path.join(BASE_DIR, "templates") 

print(f"=== HRD Blueprint Template Folder: {TEMPLATE_DIR} ===")

# Blueprint utama HRD
hrd_bp = Blueprint(
    "hrd",
    __name__,
    url_prefix="/hrd",
    template_folder=TEMPLATE_DIR
)

# Impor semua modul HRD (dashboard, employee, performance, payroll)
from . import dashboard, employee, performance, payroll

__all__ = ["hrd_bp"]