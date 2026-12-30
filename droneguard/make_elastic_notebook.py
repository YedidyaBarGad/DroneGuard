"""Builds DroneGuard_elastic_v*.ipynb for Kaggle: loads the simulated month (month.jsonl) and the rules in rules/ into a real Elastic and compares its alerts with ours.

Pass mark, written before the first run (27 Dec 2026): the rules go through the official Sigma converter without any change by hand, Kibana accepts all six,
and its alerts are exactly those of month.py: same rule, same time, same drone, same flight.

Run: pip install pysigma==2.5.0 pysigma-backend-elasticsearch==2.3.0
     python make_elastic_notebook.py     (after month.py). The notebook's code is in elastic_cells.py"""
import base64, gzip, json, pathlib, re
from sigma.backends.elasticsearch import EqlBackend, LuceneBackend
from sigma.collection import SigmaCollection
from month import alerts, load, load_rules

HERE = pathlib.Path(__file__).resolve().parent
VERSION = 4                                              # raise it for every new file, so that nobody runs an old one by mistake
# the converter's own settings: where to look, and how far back. The flights are dated November 2026, so the usual few minutes are not enough
WHERE = dict(index_names=['droneguard-alarms'], schedule_interval=1, schedule_interval_unit='h', loopback_time=365, loopback_unit='d')


def convert(text):
    """One Sigma file -> one Elastic rule. Only Elastic's EQL language can link events in order, so a file that links rules is converted to that."""
    rules = SigmaCollection.from_yaml(text); assert not rules.errors, rules.errors
    (rule,) = (EqlBackend if len(rules.rules) > 1 else LuceneBackend)(**WHERE).convert(rules, 'siem_rule_ndjson')
    return rule


def build():
    log, title = load('month.jsonl'), lambda rule: rule[-1]['title']
    expected = [[title(rule), e['@timestamp'], e['device.id'], e['flight']] for rule in load_rules() for e in alerts(rule, log)]
    converted = [convert(f.read_text(encoding='utf8')) for f in sorted((HERE / 'rules').glob('*.yml'))]
    assert {r['name'].removeprefix('SIGMA - ') for r in converted} == {title(rule) for rule in load_rules()}
    fill = {'VERSION': str(VERSION), 'LOG': base64.b64encode(gzip.compress((HERE / 'month.jsonl').read_bytes(), mtime=0)).decode(), 'RULES': '\n'.join(map(json.dumps, converted)),
            'EXPECTED': json.dumps(expected), 'GRAPHS': json.dumps(json.loads((HERE / 'kibana_dashboard.json').read_text(encoding='utf8')))}
    cells = []
    for part in re.split(r'^#%% ', (HERE / 'elastic_cells.py').read_text(encoding='utf8'), flags=re.M)[1:]:
        kind, text = part.split('\n', 1)
        if kind == 'md': text = re.sub(r'^# ?', '', text, flags=re.M)
        for name, value in fill.items():
            assert "'''" not in value, f'{name} would end the text it is put into'
            text = text.replace(f'@{name}@', value)
        cells.append(dict(cell_type='markdown', metadata={}, source=text.strip().splitlines(True)) if kind == 'md' else
                     dict(cell_type='code', metadata={}, source=text.strip().splitlines(True), execution_count=None, outputs=[]))
    out = HERE / f'DroneGuard_elastic_v{VERSION}.ipynb'
    out.write_text(json.dumps(dict(nbformat=4, nbformat_minor=0, metadata=dict(kernelspec=dict(name='python3', display_name='Python 3')), cells=cells), indent=1), encoding='utf8')
    print(out.name, out.stat().st_size // 1024, 'KB,', len(cells), 'cells,', len(log), 'log lines,', len(converted), 'rules,', len(expected), 'alerts expected')


if __name__ == '__main__': build()
