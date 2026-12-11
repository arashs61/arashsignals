import json
import unittest

from trade_tracker import sql_time
from tracking_recovery import (
    ENTRY_QUALITY_REVISION, UNVERIFIED_ENTRY, bind_tracking_source, evaluate_observed_tracking,
    observed_entry_window, recorded_tracking_source, tracking_source_matches,
)


class OnlineTrackingAdmissionTest(unittest.TestCase):
    start = 1800000000
    timeframe_map = {'5': 300}
    symbol = 'BINANCE:ETHUSDT'
    source_id = 'a' * 64

    def signal(self):
        source = {'symbol': self.symbol, 'timeframe': '5', 'provider': 'KUCOIN', 'source_id': self.source_id}
        plan = dict(symbol=self.symbol, source_symbol=self.symbol, timeframe='5', data_provider='KUCOIN',
                    side='LONG', entry=100, stop=95, tp1=105, tp2=110, tp3=115,
                    signal_time=self.start, tracking_expected_first_open=self.start,
                    expires_at=sql_time(self.start + 600), max_hold_bars=8, round_trip_cost_bps=0.)
        plan['source_id'] = self.source_id
        plan['ai_payload'] = json.dumps({'tracking_source': bind_tracking_source(plan, source),
                                          'tracking_entry_policy': ENTRY_QUALITY_REVISION})
        return plan

    def candle(self, opening):
        return dict(time=self.start, open=opening, high=105, low=99, close=102, volume=1)

    def test_fill_at_104_point_9_is_an_invalidated_hypothesis(self):
        plan = self.signal()
        state, events = evaluate_observed_tracking(plan, None, [self.candle(104.9)],
                                                 self.start + 300, self.timeframe_map)
        self.assertEqual(state['status'], 'INVALIDATED')
        self.assertEqual(state['close_reason'], 'net_tp1_reward_risk_below_minimum')
        self.assertEqual(state['entry_fill'], 0)
        self.assertEqual(plan['entry'], 100)
        self.assertEqual([(event['event_type'], event['price']) for event in events],
                         [('INVALIDATED', 104.9)])

    def test_costed_fill_passes_when_risk_and_retention_are_sufficient(self):
        plan = self.signal()
        plan.update(tp1=108, round_trip_cost_bps=12)
        state, events = evaluate_observed_tracking(plan, None, [self.candle(100.1)],
                                                 self.start + 300, self.timeframe_map)
        self.assertEqual(state['status'], 'OPEN')
        self.assertEqual(state['entry_fill'], 100.1)
        self.assertEqual([event['event_type'] for event in events], ['ENTRY'])

    def test_trade_at_equal_expiry_cannot_fill(self):
        plan = self.signal()
        plan['expires_at'] = sql_time(self.start)
        state, events = evaluate_observed_tracking(plan, None, [self.candle(100)],
                                                 self.start + 300, self.timeframe_map)
        self.assertEqual(state['status'], 'EXPIRED')
        self.assertEqual(state['entry_fill'], 0)
        self.assertEqual([event['event_type'] for event in events], ['EXPIRED'])

    def test_elapsed_without_data_is_not_expired_no_trade(self):
        plan = self.signal()
        planned_at = self.start + 601
        old = {'status': 'PENDING_ENTRY', 'last_error': 'tracking_source_mismatch'}
        result, events = evaluate_observed_tracking(plan, old, [],
                                                   planned_at, self.timeframe_map)
        state = observed_entry_window(plan, old, result, planned_at)
        self.assertEqual(state['status'], UNVERIFIED_ENTRY)
        self.assertEqual(state['closed_at'], '')
        self.assertEqual(state['result'], '')
        self.assertEqual(state['last_error'], 'tracking_source_mismatch')
        self.assertEqual(events, [])

    def test_match_requires_exact_market_timeframe_instrument_and_source_revision(self):
        plan = self.signal()
        source = recorded_tracking_source(plan)
        snapshot = {'symbol': self.symbol, 'timeframe': '5', 'provider_key': 'KUCOIN',
                    'history_source_id': self.source_id, 'usable_for_signal': True, 'instrument': 'ETHUSDT'}
        self.assertEqual((source['market_type'], source['contract_type']), ('spot', 'spot'))
        self.assertTrue(tracking_source_matches(source, snapshot))
        for field, value in (('history_source_id', 'b' * 64), ('provider_key', 'OKX'), ('symbol', 'BINANCE:BTCUSDT'),
                             ('timeframe', '15'), ('usable_for_signal', False), ('instrument', 'ETHUSD')):
            with self.subTest(field=field):
                self.assertFalse(tracking_source_matches(source, {**snapshot, field: value}))
        self.assertIsNone(bind_tracking_source(plan, {**source, 'market_type': 'futures'}))
        self.assertIsNone(recorded_tracking_source({**plan, 'source_id': 'b' * 64}))


if __name__ == '__main__':
    unittest.main()
