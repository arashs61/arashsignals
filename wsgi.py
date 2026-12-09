"""Production WSGI entry point."""

from app import app, init_db, start_signal_tracker, start_background_services, validate_public_startup
import app as app_module
from functools import partial
from model_review_api import wrap_application
from independent_review_api import wrap_independent_application
from independent_conflict import initialize, observe, enrich
from agent_application import AgentApplication
from request_diagnostics import RequestDiagnostics

init_db()
validate_public_startup()
app_module.TRADE_MODELS.market_data_config = app_module.get_market_data_config
initialize(app_module)
application = AgentApplication(app_module,wrap_independent_application(app_module,
    wrap_application(app_module),observer=partial(observe,app_module),reporter=partial(enrich,app_module)))
application.install_hooks()
if application.history is not None:
    application.history.start()
start_signal_tracker()
start_background_services()
request_diagnostics = RequestDiagnostics(application).start()
application = request_diagnostics

