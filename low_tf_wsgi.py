"""Run the Forward collectors alongside the existing WSGI application."""
import os

import app as core
from low_tf_runtime import LowTimeframeRuntime
from single_target_runtime import SingleTargetRuntime
from research_read_api import ResearchReadApplication
from chart_plan_feed import ChartPlanFeedApplication
from opportunity_conditions import OpportunityConditionsApplication
from intraday_reversal import ReversalWatchApplication

core.APP_BUILD = 'v12-ready103-intraday-reversal'
from wsgi import application as application
application.application = ResearchReadApplication(core, application.application)
application.application = ChartPlanFeedApplication(application.application, core)
application.application = OpportunityConditionsApplication(application.application, core)
application.application = ReversalWatchApplication(application.application, core)

core.LOW_TF_RUNTIME = LowTimeframeRuntime(core, enabled=os.getenv('ARASH_LOW_TF_FORWARD', '0') == '1')
core.LOW_TF_RUNTIME.start()

single_target_enabled = os.getenv('ARASH_SINGLE_TARGET_FORWARD', os.getenv('ARASH_LOW_TF_FORWARD', '0')) == '1'
core.SINGLE_TARGET_RUNTIME = SingleTargetRuntime(core, enabled=single_target_enabled)
core.SINGLE_TARGET_RUNTIME.start()

