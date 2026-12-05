from flask import Flask, render_template
from flask_login import LoginManager, current_user
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect
from config import Config

db = SQLAlchemy()
csrf = CSRFProtect()
login_manager = LoginManager()
login_manager.login_view = "auth.login"


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config.update(overrides or {})
    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)

    from . import models, models_phase3
    from .blueprints import auth, catalogue, donations, circulation, admin, exchanges, manage, discover, passport, community
    from .services import email
    for module in (auth, catalogue, donations, circulation, admin, exchanges, manage, discover, passport, community):
        app.register_blueprint(module.bp)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(models.User, int(user_id))

    @app.context_processor
    def unread_count():
        if not current_user.is_authenticated:
            return {}
        return {"unread": models.Notification.query.filter_by(user_id=current_user.id, read=False).count()}

    for code, message in ((403, "You do not have access to this page."),
                          (404, "We couldn't find that page."),
                          (413, "The upload is too large.")):
        app.register_error_handler(
            code, lambda e, c=code, m=message: (render_template("error.html", code=c, message=m), c))

    with app.app_context():
        db.create_all()
    return app
