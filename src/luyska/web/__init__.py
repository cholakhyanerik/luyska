"""Website blueprint: public pages (home, address search, city/district/street pages).

Templates and static files are shared at package level (`luyska/templates`, `luyska/static`).
"""

from flask import Blueprint

bp = Blueprint("web", __name__)
