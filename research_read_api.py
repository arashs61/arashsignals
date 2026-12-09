"""Bounded read endpoints for the model research page."""
import sys
from urllib.parse import parse_qs

from prospective_report_page import prospective_report_page
from research_catalog import compact_research_summary


class ResearchReadApplication:
    def __init__(self, core, application):
        self.core = core
        self.application = application

    def __call__(self, environ, start_response):
        path = environ.get('PATH_INFO')
        if environ.get('REQUEST_METHOD', 'GET') != 'GET' or path not in {
            '/api/prospective-evaluation', '/api/trade-research',
        }:
            return self.application(environ, start_response)
        prospective = path == '/api/prospective-evaluation'
        query = parse_qs(environ.get('QUERY_STRING', ''), keep_blank_values=prospective)
        if not prospective and any(key in query for key in ('example_id', 'job_id', 'run_id')):
            return self.application(environ, start_response)

        respond = self.core.json_response
        try:
            if int(environ.get('CONTENT_LENGTH') or 0) > 1_000_000:
                return respond(start_response, {'error': 'request_too_large'}, 413)
            user = self.core.current_user(environ)
            if not user:
                return respond(start_response, {'error': 'unauthorized'}, 401)
            can_manage = user['role'] == 'admin'
            if prospective:
                cursors = query.get('before_id', [])
                if len(cursors) > 1:
                    return respond(start_response, {'error': 'invalid_prospective_cursor'}, 400)
                result = prospective_report_page(self.core.PROSPECTIVE, before_id=cursors[0] if cursors else None)
                result.update(can_manage=can_manage, current_contexts=[
                    self.core.current_prospective_context(*market) for market in self.core.PROSPECTIVE_MARKETS
                ])
            else:
                result = self._trade_summary(user, can_manage)
            return respond(start_response, result)
        except ValueError as exc:
            reason = 'invalid_prospective_cursor' if str(exc) == 'invalid_prospective_cursor' else 'invalid_request'
            return respond(start_response, {'error': reason}, 400)
        except Exception as exc:
            print(f"research read error: {type(exc).__name__}", file=sys.stderr)
            return respond(start_response, {'error': 'server_error'}, 500)

    def _trade_summary(self, user, can_manage):
        service = self.core.TRADE_MODELS
        result = compact_research_summary(service)
        jobs = [job for job in result['queued_jobs'] if service.get_job(user['id'], job['id'])]
        result.update(
            queued_jobs=jobs,
            active_job=next((job for job in jobs if job['status'] == 'RUNNING'), None),
            can_manage=can_manage,
            entry_authority=False,
            research_scope='price_only_technical_plans',
            site_mode='shadow',
        )
        result['examples'] = [{
            'id': identifier, 'context': report['context'],
            'created_at': report['artifact']['trained_as_of'],
            'round_trip_cost_bps': report['costs']['round_trip_cost_bps'],
            'available': report['artifact']['available'], 'approved': False,
            'reason': report['artifact']['reason'], 'example': True,
        } for identifier, report in self.core.public_research_examples().items()]
        return result
