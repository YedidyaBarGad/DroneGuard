#%% md
# # DroneGuard in a real log tool (Elastic), version @VERSION@
#
# Loads a month of **simulated** drone flights and the six detection rules into Elastic, a free log tool used by security teams. Then it checks that Elastic raises exactly the alerts that the project's own rule reader found.
#
# 1. Panel on the right: **Accelerator: None**, **Internet: On**.
# 2. **Run all**.
# 3. At the end, click the link to `droneguard_elastic_v@VERSION@.zip`.
#
# If a cell stops with an error, copy its text. **Run all** starts again at any time and does not repeat finished downloads.
#
# It downloads to this Kaggle machine, not to your computer: Elasticsearch 9.5.9 (870 MB) and Kibana 9.5.9 (458 MB) from elastic.co, and for the pictures Playwright 1.66.1 (55 MB, pypi.org) and Chrome Headless Shell (138 MB, playwright.dev) with the system libraries it needs.
# Both Elastic programs answer only to this machine, the password is random, and nothing is opened to the internet.
#%% code
# 1. Is this machine suitable?
import base64, concurrent.futures, datetime, gzip, hashlib, http.client, json, os, pathlib, platform, pwd, secrets, shutil, signal, socket, ssl, subprocess, sys, time, urllib.error, urllib.request
from collections import Counter

VERSION = '9.5.9'
SOURCE = 'https://artifacts.elastic.co/downloads'
FILES = {'elasticsearch': f'{SOURCE}/elasticsearch/elasticsearch-{VERSION}-linux-x86_64.tar.gz', 'kibana': f'{SOURCE}/kibana/kibana-{VERSION}-linux-x86_64.tar.gz'}
DIR = pathlib.Path('/tmp/droneguard_elastic')          # not /kaggle/working: that folder is saved with the notebook
DIR.mkdir(exist_ok=True)

# Elastic refuses to run as root, and Kaggle notebooks are root. "nobody" is an account without any rights that every Linux has.
WHO = {}
if os.geteuid() == 0:
    nobody = pwd.getpwnam('nobody')
    WHO = dict(user=nobody.pw_uid, group=nobody.pw_gid, extra_groups=[])
    os.chown(DIR, nobody.pw_uid, nobody.pw_gid)
# a clean environment, so that Kaggle's own Java, Node and Python settings do not get in the way
ENV = dict(PATH='/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin', HOME=str(DIR), LANG='C.UTF-8', HOSTNAME=platform.node(), ES_JAVA_OPTS='-Xms2g -Xmx2g')

def memory(what):
    return int(next(l for l in open('/proc/meminfo') if l.startswith(what)).split()[1]) / 1e6

FACTS = {'notebook version': @VERSION@, 'python': platform.python_version(), 'root': os.geteuid() == 0, 'processors': os.cpu_count(), 'memory free, GB': round(memory('MemAvailable'), 1),
         'disk free, GB': round(shutil.disk_usage(DIR).free / 1e9)}
print(FACTS)
assert platform.machine() == 'x86_64', 'these files are for x86_64 only'
assert memory('MemAvailable') > 6, 'less than 6 GB of memory is free: restart the session and run only this notebook'
assert shutil.disk_usage(DIR).free > 8e9, 'less than 8 GB of disk is free in /tmp'
#%% code
# 2. Download both files and compare them with Elastic's own checksums. A broken download goes on where it stopped, a finished one is not repeated
def checksum(file):
    got = hashlib.sha512()
    with open(file, 'rb') as f:
        while piece := f.read(1 << 20): got.update(piece)
    return got.hexdigest()

def fetch(name):
    url, file, total, wrong, failed = FILES[name], DIR / f'{name}.tar.gz', None, 0, 0
    file.touch()
    while failed < 10:
        have = file.stat().st_size; begin = shown = time.time(); problem = 'the connection ended early'
        try:
            if total is None:
                want = urllib.request.urlopen(url + '.sha512', timeout=30).read().split()[0].decode()
                total = int(urllib.request.urlopen(urllib.request.Request(url, method='HEAD'), timeout=30).headers['Content-Length'])
            if have >= total:
                if have == total and checksum(file) == want: return f'{name}: {total / 1e6:.0f} MB, checksum right'
                file.write_bytes(b''); wrong += 1; print(f'{name}: the checksum is wrong, starting over')
                if wrong == 3: break
                continue
            with urllib.request.urlopen(urllib.request.Request(url, headers={'Range': f'bytes={have}-'}), timeout=30) as r, open(file, 'ab' if r.status == 206 else 'wb') as f:
                while piece := r.read(1 << 18):
                    f.write(piece)
                    if time.time() - shown > 30:
                        shown = time.time(); f.flush(); done = file.stat().st_size; speed = max(done - have, 1) / (shown - begin)
                        print(f'  {name}: {done / 1e6:.0f} of {total / 1e6:.0f} MB, {speed / 1e6:.1f} MB/s, about {(total - done) / speed / 60:.0f} minutes to go')
        except (OSError, http.client.HTTPException) as e:
            problem = e
        done = file.stat().st_size
        if done == total: continue
        failed = 0 if done - have > 1e6 else failed + 1          # only tries that bring nothing count
        print(f'  {name}: {problem} at {done / 1e6:.0f} MB, going on from there' + (f' (try {failed} of 10)' if failed else '')); time.sleep(5)
    raise RuntimeError(f'{name} could not be downloaded. Send back the lines above. Running this cell again goes on where it stopped.')

t = time.time()
with concurrent.futures.ThreadPoolExecutor(2) as ex:
    for line in ex.map(fetch, FILES): print(line)
FACTS['download, s'] = round(time.time() - t); print(FACTS['download, s'], 's')
#%% code
# 3. Start Elasticsearch, which stores and searches the log
PORTS = {'elasticsearch': (9200, 9300), 'kibana': (5601,)}
PASSWORD = secrets.token_hex(16)                  # random, for this session only, never printed
RUNNING, LAST = {}, {'problem': ''}

def clear(name):
    """Stop every copy that an earlier run left behind. Elasticsearch would otherwise start next to it on another port, and we would talk to the old one."""
    old = [int(p.name) for p in pathlib.Path('/proc').iterdir() if p.name.isdigit() and int(p.name) != os.getpid() and f'{DIR}/{name}/'.encode() in command(p)]
    for pid in old:
        try: os.kill(pid, signal.SIGKILL)
        except ProcessLookupError: pass
    RUNNING.pop(name, None)
    if old: print(f'stopped an earlier {name}'); time.sleep(3)

def command(p):
    try: return (p / 'cmdline').read_bytes()
    except OSError: return b''

def port_is_free(port):
    with socket.socket() as s: return s.connect_ex(('127.0.0.1', port)) != 0

def unpack(name):
    """A fresh folder each time, so that this cell can be run again after a problem."""
    clear(name)
    for port in PORTS[name]: assert port_is_free(port), f'port {port} is already used by another program: restart the session'
    home = DIR / name; shutil.rmtree(home, ignore_errors=True); home.mkdir()
    if WHO: os.chown(home, WHO['user'], WHO['group'])
    subprocess.run(['tar', 'xzf', DIR / f'{name}.tar.gz', '-C', home, '--strip-components=1', '--no-same-owner'], check=True, env=ENV, **WHO)
    return home

def start(name):
    log = open(DIR / f'{name}.log', 'w')
    RUNNING[name] = subprocess.Popen([DIR / name / 'bin' / name], cwd=DIR / name, env=ENV, stdout=log, stderr=subprocess.STDOUT, start_new_session=True, **WHO)

def stop(name):
    p = RUNNING.pop(name)
    try:
        os.killpg(p.pid, signal.SIGTERM); p.wait(60)
    except ProcessLookupError:
        pass
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)

def wait(name, ready, minutes, what):
    begin = shown = time.time()
    while not ready():
        now, code = time.time(), RUNNING[name].poll()
        if code is not None or now - begin > minutes * 60:
            log = (DIR / f'{name}.log').read_text(errors='replace').splitlines()
            print(f'--- last lines of the {name} log ---', *[l[:400] for l in log[-30:]], sep='\n')
            raise RuntimeError(f'{what}: ' + (f'{name} stopped by itself (code {code})' if code is not None else f'not ready after {minutes} minutes') + '. Send back the lines above.')
        if now - shown > 30:
            print(f"  still waiting, {now - begin:.0f} s; last answer: {LAST['problem']}"); shown = now
        time.sleep(2)
    return round(time.time() - begin)

def call(url, body=None, method=None, kind='application/json', seconds=60):
    """Answers (status, data). Status 0 = no answer, and data says why."""
    ctx = None
    if url.startswith('https'):
        ca = DIR / 'elasticsearch/config/certs/http_ca.crt'          # written by Elasticsearch at its first start
        if not ca.exists(): return 0, None
        ctx = ssl.create_default_context(cafile=ca); ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT      # Python 3.13+ is stricter than Elastic's own certificate
    head = {'Authorization': 'Basic ' + base64.b64encode(f'elastic:{PASSWORD}'.encode()).decode(), 'Content-Type': kind, 'kbn-xsrf': 'true', 'elastic-api-version': '2023-10-31'}
    request = urllib.request.Request(url, body if body is None or isinstance(body, bytes) else json.dumps(body).encode(), head, method=method or ('GET' if body is None else 'POST'))
    try:
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}), *([urllib.request.HTTPSHandler(context=ctx)] if ctx else []))
        with direct.open(request, timeout=seconds) as r: code, text = r.status, r.read()
    except urllib.error.HTTPError as e: code, text = e.code, e.read()
    except OSError as e:
        LAST['problem'] = str(e)[:200]
        if isinstance(getattr(e, 'reason', e), ssl.SSLCertVerificationError):
            print('--- the certificate, as openssl sees it ---'); print(subprocess.run(f'openssl s_client -connect localhost:9200 -CAfile {ca} < /dev/null 2>&1 | grep -v "^[A-Za-z0-9+/=]*$" | head -30', shell=True, capture_output=True, text=True).stdout)
            raise RuntimeError(f'{url} answers, but its certificate is refused: {e}. Send back everything above.')      # waiting longer cannot help
        return 0, LAST['problem']
    LAST['problem'] = f'code {code}'
    try: return code, json.loads(text)
    except ValueError: return code, text[:300].decode(errors='replace')

ES, KIBANA = 'https://localhost:9200', 'http://localhost:5601'
home = unpack('elasticsearch')
with open(home / 'config/elasticsearch.yml', 'a') as f: f.write('''
discovery.type: single-node
http.host: 127.0.0.1
http.port: 9200
transport.host: 127.0.0.1
transport.port: 9300
# not needed here, and each of these can stop the start in a rented machine
xpack.ml.enabled: false
ingest.geoip.downloader.enabled: false
node.store.allow_mmap: false
cluster.routing.allocation.disk.threshold_enabled: false
''')
tool = home / 'bin/elasticsearch-keystore'
subprocess.run([tool, 'create'], check=True, cwd=home, env=ENV, **WHO)
subprocess.run([tool, 'add', '-x', 'bootstrap.password'], input=PASSWORD.encode(), check=True, cwd=home, env=ENV, **WHO)
start('elasticsearch')
FACTS['elasticsearch start, s'] = wait('elasticsearch', lambda: call(ES)[0] == 200, 5, 'Elasticsearch')
print('Elasticsearch', call(ES)[1]['version']['number'], 'answers after', FACTS['elasticsearch start, s'], 's')
#%% code
# 4. Start Kibana, which holds the rules and the alerts
code, answer = call(f'{ES}/_security/service/elastic/kibana/credential/token/droneguard-{secrets.token_hex(4)}', method='POST')
assert code == 200, f'Elasticsearch gave no key for Kibana: {code} {answer}'
home = unpack('kibana')
settings = home / 'config/kibana.yml'
with open(settings, 'a') as f: f.write(f'''
server.host: 127.0.0.1
server.port: 5601
elasticsearch.hosts: ["{ES}"]
elasticsearch.ssl.certificateAuthorities: ["{DIR}/elasticsearch/config/certs/http_ca.crt"]
elasticsearch.serviceAccountToken: "{answer['token']['value']}"
xpack.encryptedSavedObjects.encryptionKey: "{secrets.token_hex(16)}"
xpack.security.encryptionKey: "{secrets.token_hex(16)}"
telemetry.enabled: false
''')
settings.chmod(0o600)
start('kibana')

def kibana_ready():
    code, a = call(f'{KIBANA}/api/status')
    level = a.get('status', {}).get('overall', {}).get('level') if isinstance(a, dict) else None
    if level: LAST['problem'] = f'Kibana says it is {level}'
    return code == 200 and level == 'available'

FACTS['kibana start, s'] = wait('kibana', kibana_ready, 10, 'Kibana')
print('Kibana is ready after', FACTS['kibana start, s'], 's')
#%% code
# 5. Load the month of SIMULATED flights and the six rules. RULES is exactly what the official Sigma converter wrote
LOG = gzip.decompress(base64.b64decode('@LOG@')).decode().splitlines()
RULES = r'''@RULES@'''
# what our own rule reader (month.py) finds in the same log: [rule, time, drone, flight]
EXPECTED = json.loads(r'''@EXPECTED@''')

INDEX, word = 'droneguard-alarms', {'type': 'keyword'}
call(f'{ES}/{INDEX}', method='DELETE')               # left from an earlier run of this cell, if any
code, a = call(f'{ES}/{INDEX}', {'mappings': {'dynamic': 'strict', 'properties': {
    '@timestamp': {'type': 'date'}, 'timestamp_us': {'type': 'long'}, 'count': {'type': 'integer'}, 'simulated': {'type': 'boolean'},
    **{name: word for name in ('device.id', 'flight', 'log.level', 'event.provider', 'message')}}}}, 'PUT')
assert code == 200, f'Elasticsearch refused the index: {code} {a}'
# the line number as id: loading the same log twice cannot double the alerts
bulk = ''.join(json.dumps({'create': {'_id': str(n)}}) + '\n' + line + '\n' for n, line in enumerate(LOG)).encode()
code, a = call(f'{ES}/{INDEX}/_bulk?refresh=true', bulk, kind='application/x-ndjson')
assert code == 200 and not a['errors'], f'Elasticsearch refused log lines: {code} {str(a)[:1500]}'
FACTS['log lines'] = call(f'{ES}/{INDEX}/_count')[1]['count']; print(FACTS['log lines'], 'log lines stored')
assert FACTS['log lines'] == len(LOG)

edge = secrets.token_hex(16)
form = f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="rules.ndjson"\r\nContent-Type: application/ndjson\r\n\r\n{RULES}\r\n--{edge}--\r\n'.encode()
# the first import after a start also installs Elastic's own rule package, which can take minutes. In a thread, so that wait() shows progress and notices if Kibana stops
LAST['problem'] = "none yet, Kibana first installs Elastic's own rule package"
job = concurrent.futures.ThreadPoolExecutor(1).submit(call, f'{KIBANA}/api/detection_engine/rules/_import?overwrite=true', form, kind=f'multipart/form-data; boundary={edge}', seconds=1000)
FACTS['loading the rules, s'] = wait('kibana', job.done, 15, 'Loading the rules'); code, a = job.result()
if not code: print('--- last lines of the kibana log ---', *[l[:400] for l in (DIR / 'kibana.log').read_text(errors='replace').splitlines()[-30:]], sep='\n')
NAMES = [json.loads(r)['name'] for r in RULES.splitlines()]
assert code == 200 and a['success'] and a['success_count'] == len(NAMES), f'Kibana did not load the rules: {code} {str(a)[:3000]}'

def rules():
    code, a = call(f'{KIBANA}/api/detection_engine/rules/_find?per_page=100')
    return a['data'] if code == 200 else []

# switched on together, Kibana would start each at a random moment within 5 minutes. Switched on one at a time, each starts at once
ids = [r['id'] for r in rules()]; assert len(ids) == len(NAMES)
for do, some in [('disable', ids)] + [('enable', [i]) for i in ids]:
    code, a = call(f'{KIBANA}/api/detection_engine/rules/_bulk_action', {'action': do, 'ids': some})
    assert code == 200, f'the rules could not be switched on: {code} {str(a)[:1500]}'
print(len(NAMES), 'rules loaded and switched on')

def all_ran():
    last = {r['name']: (r.get('execution_summary') or {}).get('last_execution') or {} for r in rules()}
    LAST['problem'] = str({n: x.get('status', 'not run yet') for n, x in last.items()})
    for n, x in last.items():
        if x.get('status') == 'failed': raise RuntimeError(f"the rule {n} failed: {x.get('message')}. Send back this line.")
    FACTS['rule messages'] = {n: x.get('message') for n, x in last.items() if x.get('status') == 'partial failure'}      # Kibana's name for a warning
    return len(last) == len(NAMES) and all(x.get('status') in ('succeeded', 'partial failure') for x in last.values())

FACTS['all rules ran, s'] = wait('kibana', all_ran, 10, 'The rules')
print('all rules ran after', FACTS['all rules ran, s'], 's', FACTS['rule messages'] or '')
#%% code
# 6. Are Elastic's alerts the same as ours: same rule, same moment, same drone, same flight?
time.sleep(5)
code, a = call(f'{KIBANA}/api/detection_engine/signals/search', {'query': {'match_all': {}}, 'size': 1000})
assert code == 200, f'{code} {str(a)[:1500]}'
ALERTS = [h['_source'] for h in a['hits']['hits']]

def field(doc, name):
    """Elastic writes a.b either as one name or as b inside a."""
    if name in doc: return doc[name]
    head, _, rest = name.partition('.')
    return field(doc[head], rest) if rest and isinstance(doc.get(head), dict) else None

moment = lambda text: datetime.datetime.fromisoformat(text.replace('Z', '+00:00')).timestamp()
rule_of = lambda a: field(a, 'kibana.alert.rule.name').removeprefix('SIGMA - ')            # the converter puts this in front of every title
key = lambda a: (rule_of(a), moment(field(a, 'kibana.alert.original_time')), field(a, 'device.id'), field(a, 'flight'))
# For a rule that links two events Elastic writes three records: the alert, dated with the moment Elastic found it, and one "building block" for each event.
# Ours is dated with the second event, so that block is compared. Only the real alerts are counted
linked = {json.loads(r)['name'].removeprefix('SIGMA - ') for r in RULES.splitlines() if json.loads(r)['type'] == 'eql'}
real = [a for a in ALERTS if not field(a, 'kibana.alert.building_block_type')]
blocks = [a for a in ALERTS if field(a, 'kibana.alert.building_block_type')]
found = Counter([key(a) for a in real if rule_of(a) not in linked] + [key(a) for a in blocks if field(a, 'kibana.alert.group.index') == 1])
ours = Counter((r, moment(t), d, f) for r, t, d, f in EXPECTED)
count = lambda names: dict(sorted(Counter(names).items()))
TABLE = {r: [n, count(map(rule_of, real)).get(r, 0)] for r, n in count(r for r, *_ in EXPECTED).items()}
print(f"{'Rule':<58}{'ours':>6}{'Elastic':>9}")
for r, (x, y) in TABLE.items(): print(f'{r:<58}{x:>6}{y:>9}')
only_ours, only_elastic = list((ours - found).elements()), list((found - ours).elements())
if only_ours or only_elastic: print('only in ours:', only_ours[:10], '\nonly in Elastic:', only_elastic[:10])
FACTS['alerts'] = len(real); FACTS['building blocks'] = len(blocks)
FACTS['same alerts'] = not only_ours and not only_elastic and all(x == y for x, y in TABLE.values()) and len(real) == len(EXPECTED)
print('SAME' if FACTS['same alerts'] else 'NOT THE SAME')
#%% code
# 7. The page with the three graphs, and pictures of it and of the list of alerts. A problem here does not touch the result above
GRAPHS = json.loads(r'''@GRAPHS@''')
# the graphs' own filter and month must leave exactly our alerts, on the right drones
month = GRAPHS['time_range']
for graph in GRAPHS['panels'][:2]:
    code, a = call(f'{KIBANA}/api/detection_engine/signals/search', {'size': 1000, 'query': {'bool': {'filter': [{'query_string': {'query': graph['config']['query']['expression']}},
        {'range': {'kibana.alert.original_time': {'gte': month['from'], 'lt': month['to']}}}]}}})
    shown = Counter((rule_of(h['_source']), field(h['_source'], 'device.id')) for h in a['hits']['hits']) if code == 200 else f'{code} {str(a)[:500]}'
    FACTS[graph['config']['title']] = 'right' if shown == Counter((r, d) for r, t, d, f in EXPECTED) else f'WRONG: {shown}'; print(graph['config']['title'], '->', FACTS[graph['config']['title']])
OUT = DIR / 'result'; shutil.rmtree(OUT, ignore_errors=True); OUT.mkdir()
code, a = call(f'{KIBANA}/api/dashboards', GRAPHS)
FACTS['graph page'] = 'accepted' if code == 201 else f'refused: {code} {str(a)[:1500]}'; print('graph page', FACTS['graph page'])
PICTURES = r'''
import base64, os, sys
from playwright.sync_api import sync_playwright
kibana, out, page_id = sys.argv[1:]
user = dict(username='elastic', password=os.environ['PASSWORD'])
internal = {'kbn-xsrf': 'true', 'x-elastic-internal-origin': 'Kibana'}
LABEL = """() => { const d = document.createElement('div'); d.textContent = 'SIMULATED drone flights'; document.body.append(d);
  d.style.cssText = 'position:fixed;bottom:8px;left:50%;transform:translateX(-50%);z-index:99999;background:#ffd54f;color:#000;padding:4px 12px;border-radius:4px;font:600 14px sans-serif' }"""
todo = [('alerts', '/app/security/alerts', 'SIGMA - ')]
if page_id: todo.insert(0, ('graphs', f"/app/dashboards#/view/{page_id}?_g=(time:(from:'2026-11-01T00:00:00.000Z',to:'2026-12-01T00:00:00.000Z'))", 'Alerts per drone'))
with sync_playwright() as p:
    context = p.chromium.launch().new_context(viewport=dict(width=1600, height=1000), locale='en-US', timezone_id='UTC', color_scheme='light')
    r = context.request.post(kibana + '/internal/security/login', headers=internal, data=dict(providerType='basic', providerName='basic', currentURL=kibana + '/', params=user))
    print('signed in:', r.status)
    if not r.ok: context.set_extra_http_headers({'Authorization': 'Basic ' + base64.b64encode(f"elastic:{user['password']}".encode()).decode()})
    print('no announcements:', context.request.post(kibana + '/internal/kibana/settings', headers=internal, data=dict(changes=dict(hideAnnouncements=True))).status)
    for name, path, text in todo:
        page = context.new_page()
        try:
            page.goto(kibana + path, wait_until='domcontentloaded', timeout=120000)
            page.get_by_text(text).first.wait_for(timeout=180000); print(name, 'is there')
            page.wait_for_load_state('networkidle', timeout=60000)
        except Exception as e:
            print(name, 'PROBLEM', str(e)[:600])
        page.wait_for_timeout(20000)                     # the graphs draw themselves after their titles
        page.evaluate(LABEL)
        page.screenshot(path=f'{out}/{name}.png')        # also after a problem: it shows what went wrong
'''
(DIR / 'pictures.py').write_text(PICTURES)
steps = [[sys.executable, '-m', 'pip', 'install', '-q', 'playwright==1.66.1'], [sys.executable, '-m', 'playwright', 'install', '--with-deps', '--only-shell', 'chromium'],
         [sys.executable, DIR / 'pictures.py', KIBANA.replace('localhost', '127.0.0.1'), OUT, a['id'] if code == 201 else '']]
t = time.time()
for step in steps:
    try: done = subprocess.run(step, capture_output=True, text=True, timeout=900, env={**os.environ, 'PASSWORD': PASSWORD}); code, text = done.returncode, done.stdout + done.stderr
    except subprocess.TimeoutExpired: code, text = 'timeout', 'stopped after 15 minutes'
    if step is steps[-1] or code: print(text[-3000:])
    if code: break
PICTURE_FILES = sorted(OUT.glob('*.png')); FACTS['pictures'] = [f.name for f in PICTURE_FILES]; FACTS['pictures, s'] = round(time.time() - t)
print(FACTS['pictures'], FACTS['pictures, s'], 's')
#%% code
# 8. Result, and stop both programs
FACTS['memory free while running, GB'] = round(memory('MemAvailable'), 1)
for name in list(RUNNING): stop(name)
(OUT / 'result.json').write_text(json.dumps({'facts': FACTS, 'rule: [ours, Elastic]': TABLE}, indent=1))
(OUT / 'rules.ndjson').write_text(RULES + '\n')
(OUT / 'alerts.jsonl').write_text(''.join(json.dumps(a) + '\n' for a in ALERTS))
SAVE = pathlib.Path('/kaggle/working'); SAVE = SAVE if SAVE.exists() else DIR
pack = shutil.make_archive(str(SAVE / 'droneguard_elastic_v@VERSION@'), 'zip', OUT)
print('PASSED: Elastic finds exactly the same alerts' if FACTS['same alerts'] else 'FAILED: the alerts are not the same')
print(json.dumps(FACTS, indent=1))
try:
    from IPython.display import FileLink, Image, display
    for f in PICTURE_FILES: display(Image(str(f), width=1000))
    os.chdir(SAVE); print('Click the link, or open Output in the panel on the right:'); display(FileLink(os.path.basename(pack)))
except ImportError: print(pack)
