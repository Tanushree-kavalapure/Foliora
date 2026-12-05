from functools import wraps
from flask import abort, flash
from flask_login import current_user, login_required
from .. import db
from ..services.library import RuleError


def roles_required(*roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def attempt(action, success):
    """Run a circulation rule and turn the outcome into a toast message."""
    try:
        action()
        flash(success, "success")
    except RuleError as error:
        db.session.rollback()
        flash(str(error), "error")


def require_own_institution(institution_id):
    """Librarians act only for their own institution."""
    if current_user.role == "librarian" and current_user.institution_id != institution_id:
        abort(403)
