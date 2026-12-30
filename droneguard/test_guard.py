"""Fast tests, no downloads. Run: python -m unittest -v     (in this folder)"""
import importlib.util, json, pathlib, unittest
from datetime import datetime, timezone
import numpy as np, yaml
import autopilot, gate, investigate, month
from features import debounce
from month import hits, load

HERE = pathlib.Path(__file__).resolve().parent
FIELDS = {'@timestamp', 'timestamp_us', 'device.id', 'flight', 'log.level', 'event.provider', 'message', 'count', 'simulated'}


def one_line(source, text):
    """The log line of one event, without the takeoff and landing lines around it."""
    takeoff, line, landing = investigate.log_lines([(5, source, text)], 'SIM-01', datetime(2026, 12, 1, tzinfo=timezone.utc), 9)
    return line


class Guard(unittest.TestCase):
    def test_gate_refuses_forged_replayed_and_broken_commands(self):
        gate.selftest()

    def test_investigation_names_the_most_serious_cause(self):
        investigate.selftest()

    def test_each_rule_fires_only_on_its_own_attack(self):
        log, situation = load('alarms.jsonl'), {(a['device.id'], a['flight']): a['situation'] for a in load('alarms_answers.jsonl')}
        expected = {'forged_command': {'Drift, link cut'}, 'misused_key': {'Stolen key'}, 'faked_gps': {'Link cut, faked GPS'}, 'link_cut_then_faked_gps': {'Link cut, faked GPS'},
                    'drone_drift': {'Hidden drift', 'Drift, link cut'}, 'replayed_command': set()}
        self.assertEqual({f.stem for f in (HERE / 'rules').glob('*.yml')}, set(expected))
        for name, flights in expected.items():
            rule = list(yaml.safe_load_all((HERE / f'rules/{name}.yml').read_text(encoding='utf8')))
            self.assertEqual({situation[e['device.id'], e['flight']] for e in month.alerts(rule, log)}, flights, name)

    def test_refused_but_signed_commands_point_at_the_key(self):
        rule = yaml.safe_load((HERE / 'rules/misused_key.yml').read_text(encoding='utf8'))
        for reason, expected in (('not allowed', True), ('malformed', True), ('out of order', True), ('bad signature', False), ('replayed', False), ('accepted: hold', False)):
            self.assertEqual(hits(rule, json.loads(one_line('gate', reason))), expected, reason)

    def test_a_thief_who_locks_out_the_owner_points_at_the_key(self):
        key, events = bytes(32), []
        g = gate.Gate(key)
        for t in range(90):
            for packet in (gate.sign(key, t, 'setpoint', 1.0, 2.0), gate.sign(key, t + 1.9, 'hold')):
                if text := gate.note(*g.check(packet, t)):
                    events.append((t, 'gate', text))
        self.assertEqual(investigate.investigate(events)[0], ['station'])
        lines = [json.loads(x) for x in investigate.log_lines(events, 'SIM-01', datetime(2026, 12, 1, tzinfo=timezone.utc), 90)]
        count = lambda text: sum(e['count'] for e in lines if e['message'] == text)
        self.assertEqual((count('command accepted: hold'), count('command refused: out of order'), count('command refused: replayed')), (90, 89, 0))
        fired = {f.stem for f in (HERE / 'rules').glob('*.yml') if month.alerts(list(yaml.safe_load_all(f.read_text(encoding='utf8'))), lines)}
        self.assertEqual(fired, {'misused_key'})

    def test_linking_rule_needs_both_in_order_in_time_and_on_one_flight(self):
        rule = list(yaml.safe_load_all((HERE / 'rules/link_cut_then_faked_gps.yml').read_text(encoding='utf8')))
        line = lambda minute, source, drone='SIM-01': {'@timestamp': f'2026-11-01T08:{minute:02}:00.000Z', 'device.id': drone, 'flight': 'x', 'event.provider': source}
        for log, expected in (([line(1, 'link'), line(3, 'camera')], 1), ([line(1, 'camera'), line(3, 'link')], 0), ([line(1, 'link'), line(12, 'camera')], 0),
                              ([line(1, 'link'), line(3, 'camera', 'SIM-02')], 0), ([line(3, 'camera')], 0), ([line(1, 'link')], 0)):
            self.assertEqual(len(month.alerts(rule, log)), expected, log)

    def test_a_flood_of_refused_commands_stays_short_and_is_counted(self):
        flood = [(10 + k / 100, 'gate', 'bad signature') for k in range(12000)] + [(50, 'gate', 'replayed'), (60, 'link', 'link lost')]
        lines = [json.loads(x) for x in investigate.log_lines(flood, 'SIM-01', datetime(2026, 12, 1, tzinfo=timezone.utc), 140)]
        forged = [e for e in lines if e['message'].endswith('bad signature')]
        self.assertEqual((len(forged), sum(e['count'] for e in forged), forged[0]['timestamp_us']), (3, 12000, 10_000_000))
        self.assertEqual(sum(e['event.provider'] == 'link' for e in lines), 1)
        self.assertEqual(lines[-1]['message'], 'Landing detected')

    def test_one_bad_second_is_not_an_alarm_even_at_takeoff(self):
        for second in (0, 4):
            for bad, alarm in ((1, False), (2, False), (3, True)):
                score = np.zeros((1, 10)); score[0, second:second + bad] = 9
                self.assertEqual(bool((debounce(score, score >= 0) > 5).any()), alarm, (second, bad))

    def test_simulated_drone_holds_its_route_like_a_real_one(self):
        middle = np.median(autopilot.simulated(40)[0], 0)
        self.assertTrue((middle < (.26, .60, 1.83)).all(), middle)          # where the worse tenth of real flights starts, see autopilot.md

    def test_month_results_match_the_log(self):
        log, answers = load('month.jsonl'), load('month_answers.jsonl')
        self.assertEqual((len(answers), sum(a['attacked'] for a in answers)), (1020, 20))
        self.assertEqual({a['flight'] for a in answers}, {e['flight'] for e in log})
        self.assertEqual({frozenset(e) for e in log}, {frozenset(FIELDS)})
        self.assertEqual(month.report(log, answers), (HERE / 'month.md').read_text(encoding='utf8'))

    def test_text_from_an_attacker_cannot_add_log_lines(self):
        line = one_line('gate', 'x\n{"event.provider": "camera"}')
        self.assertNotIn('\n', line)
        self.assertEqual(json.loads(line)['event.provider'], 'gate')

    def test_log_is_complete_and_does_not_give_the_answer_away(self):
        log, answers = load('alarms.jsonl'), load('alarms_answers.jsonl')
        self.assertEqual([a['flight'] for a in answers], list(dict.fromkeys(e['flight'] for e in log)))      # the normal flight is in it too
        for e in log:
            self.assertEqual(set(e), FIELDS)              # a field called `source` would vanish from Elastic's alerts
        text = (HERE / 'alarms.jsonl').read_text(encoding='utf8')
        for a in answers:
            self.assertNotIn(a['situation'], text)
        for flight in {e['flight'] for e in log}:
            times = [e['timestamp_us'] for e in log if e['flight'] == flight]
            self.assertEqual(times, sorted(times))

    @unittest.skipUnless(importlib.util.find_spec('pymavlink'), 'needs ../requirements-px4.txt')
    def test_guard_for_real_px4(self):
        import px4_guard
        px4_guard.selftest()

    @unittest.skipUnless(importlib.util.find_spec('pymavlink'), 'needs ../requirements-px4.txt')
    def test_px4_results_match_the_flights(self):
        import px4_flights
        self.assertEqual(px4_flights.table(load('px4_flights.jsonl')), (HERE / 'px4_flights.md').read_text(encoding='utf8'))

    def test_graphs_use_fields_that_the_log_has(self):
        for panel in json.loads((HERE / 'kibana_dashboard.json').read_text(encoding='utf8'))['panels']:
            layer = panel['config']['layers'][0]
            used = [layer['x'].get('field'), *layer['x'].get('fields', []), layer['y'][0].get('field')]
            self.assertLessEqual({f for f in used if f and not f.startswith('kibana.')}, FIELDS)
            self.assertIn('simulated', panel['config']['title'])


if __name__ == '__main__':
    unittest.main()
