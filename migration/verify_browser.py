"""Exercise the static site in Chrome via the DevTools protocol."""

from collections import Counter
from http.server import ThreadingHTTPServer
from pathlib import Path
from subprocess import CREATE_NO_WINDOW, DEVNULL, Popen
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from urllib.parse import quote, urlsplit
import base64
import json
import sys

import requests
from websocket import create_connection

from verify_site import QuietServer
from build_site import AUDIT


CHROME = Path('C:/Program Files/Google/Chrome/Application/chrome.exe')
DEVICE_SIZES = [(1440, 950, False), (390, 844, True), (320, 780, True)]
EXAMPLES = [
    '/', '/home/who-we-are/', '/data-service/socio-economic-data/', '/notice/whats-new/', '/home/overview/',
    '/research-projects/', '/data-service/', '/data-service/socio-economic-data/un-sdgs/',
    '/research-projects/asean-korea-in-figures/', '/research-projects/factsheet/',
    '/research-projects/data-literacy/data-comparison/which-gdp-should-we-use/',
    '/research-projects/asean-wb-imf-dashboard/', '/notice/annoncement/',
]
EMBEDS = [
    ('/research-projects/asean-korea-in-figures/', 'Looker Studio'),
    ('/research-projects/factsheet/country-factsheet/', 'Google Sheets'),
    ('/research-projects/sdgs-progress-2021/sdgs_pakistan/', 'Google Sheets published chart'),
    ('/research-projects/qdeb-dashboard/', 'Looker Studio QDEB'),
    ('/research-projects/factsheet/trade/', 'Looker Studio trade'),
    ('/research-projects/israel-iran-war/', 'Cloud Run'),
    ('/research-projects/asean-wb-imf-dashboard/', 'ASEAN WB & IMF'),
    ('/research-projects/factsheet/', 'MindManager'),
    ('/notice/annoncement/', 'YouTube'),
]


class DevTools:
    def __init__(self, port):
        pages = requests.get(f'http://127.0.0.1:{port}/json/list', timeout=4).json()
        url = next(page['webSocketDebuggerUrl'] for page in pages if page['type'] == 'page')
        self.socket = create_connection(url, suppress_origin=True, timeout=12)
        self.serial = 0
        self.events = []

    def call(self, method, params=None, session=None):
        self.serial += 1
        message = {'id': self.serial, 'method': method, 'params': params or {}}
        if session:
            message['sessionId'] = session
        self.socket.send(json.dumps(message))
        while True:
            reply = json.loads(self.socket.recv())
            if reply.get('id') == self.serial:
                if 'error' in reply:
                    raise RuntimeError(f'{method}: {reply["error"]}')
                return reply.get('result', {})
            if reply.get('method'):
                self.events.append(reply)

    def set_device(self, width, height, mobile):
        self.call('Emulation.setDeviceMetricsOverride', {
            'width': width, 'height': height, 'deviceScaleFactor': 1, 'mobile': mobile,
        })
        if mobile:
            self.call('Emulation.setTouchEmulationEnabled', {'enabled': True})
        else:
            self.call('Emulation.setTouchEmulationEnabled', {'enabled': False})

    def js(self, expression, session=None):
        result = self.call('Runtime.evaluate', {'expression': expression, 'returnByValue': True,
                                                'awaitPromise': True}, session)
        if 'exceptionDetails' in result:
            raise RuntimeError(result['exceptionDetails'])
        return result.get('result', {}).get('value')

    def visit(self, url):
        self.events.clear()
        expected = urlsplit(url).path
        self.call('Page.navigate', {'url': url})
        wait_for(lambda: self.js(f'document.readyState !== "loading" && location.pathname === {json.dumps(expected)}'),
                 f'Navigation to {expected}')

    def key(self, key, windows_key_code):
        attributes = {'key': key, 'code': key, 'windowsVirtualKeyCode': windows_key_code}
        text = {'text': '\r', 'unmodifiedText': '\r'} if key == 'Enter' else {}
        self.call('Input.dispatchKeyEvent', {'type': 'keyDown', **attributes, **text})
        self.call('Input.dispatchKeyEvent', {'type': 'keyUp', **attributes})
        sleep(.06)


def wait_for(condition, description, timeout=10):
    until = monotonic() + timeout
    while monotonic() < until:
        try:
            if condition():
                return
        except RuntimeError:
            pass
        sleep(.08)
    raise RuntimeError(description)


def scan_layout(cdp, origin):
    manifest = json.loads((AUDIT / 'manifest.json').read_text(encoding='utf-8'))
    paths = set(manifest['pages'].values()) | set(manifest['extra_pages'])
    routes = sorted('/' + quote(route, safe='/') for route in paths)
    cdp.call('Network.setBlockedURLs', {'urls': ['https://*', 'http://*google*', 'http://*snu*']})
    results = []
    screenshots = AUDIT / 'screenshots'
    screenshots.mkdir(exist_ok=True)
    for width, height, mobile in DEVICE_SIZES:
        cdp.set_device(width, height, mobile)
        for route in routes:
            cdp.visit(origin + route)
            wait_for(lambda: cdp.js('getComputedStyle(document.getElementById("wrapper")).display === "grid"'), 'Stylesheet loaded')
            layout = cdp.js('''(() => {
              let screen = document.documentElement.clientWidth;
              let nav = document.querySelector('.' + (screen <= 928 ? 'mobile-menu' : 'desktop-menu'));
              let h = document.querySelector('h1');
              return {
                  viewport: screen, renderedWidth: document.documentElement.scrollWidth,
                  heading: !!h && h.getBoundingClientRect().height > 0,
                  nav: !!nav && nav.getBoundingClientRect().width > 0 && nav.getBoundingClientRect().right <= screen,
                  badLoadedImages: [...document.images].filter(i => i.complete && !i.naturalWidth && i.getAttribute('loading') !== 'lazy').length
              };
            })()''')
            results.append({'path': route, 'preset': width, **layout})
            if width in (1440, 390) and route in EXAMPLES:
                key = route.rstrip('/').split('/')[-1] or 'home'
                cdp.js('''Promise.race([
                  Promise.all([
                    document.fonts.ready,
                    ...[...document.images].filter(img => img.getBoundingClientRect().top < innerHeight)
                      .map(img => { img.loading = 'eager'; return img.decode().catch(() => {}); })
                  ]),
                  new Promise(resolve => setTimeout(resolve, 600))
                ]).then(() => true)''')
                image = cdp.call('Page.captureScreenshot', {'format': 'png'})['data']
                (screenshots / f'{key}-{width}.png').write_bytes(base64.b64decode(image))
        print(f'{width}px: {len(routes)} pages rendered', flush=True)
    cdp.call('Network.setBlockedURLs', {'urls': []})
    return results


def keyboard(cdp, origin):
    checks = []
    cdp.set_device(1440, 950, False)
    cdp.visit(origin + '/')
    cdp.key('Tab', 9)
    checks.append(('Desktop first Tab reaches skip link', cdp.js('document.activeElement.classList.contains("skip-link")')))
    cdp.key('Enter', 13)
    checks.append(('Skip link moves focus to main', cdp.js('document.activeElement.id === "main"')))
    cdp.visit(origin + '/')
    labels = []
    for _ in range(9):
        cdp.key('Tab', 9)
        labels.append(cdp.js('document.activeElement.textContent.trim()'))
    checks.append(('Desktop navigation tab order', labels[2:8] == ['Home', 'About', 'Data', 'Factsheets', 'Research & Projects', 'News']))
    checks.append(('Desktop language link keyboard reachable', '한국어' in labels[8]))
    cdp.set_device(390, 844, True)
    cdp.visit(origin + '/')
    for _ in range(3):
        cdp.key('Tab', 9)
    checks.append(('Mobile menu toggle reachable by Tab', cdp.js('document.activeElement.tagName === "SUMMARY"')))
    cdp.key('Enter', 13)
    checks.append(('Enter opens mobile menu', cdp.js('document.querySelector(".mobile-menu").open')))
    cdp.key('Tab', 9)
    cdp.key('Tab', 9)
    checks.append(('Tab moves through visible mobile links', cdp.js('document.activeElement.textContent === "About"')))
    cdp.key('Enter', 13)
    wait_for(lambda: cdp.js('location.pathname === "/home/who-we-are/"'), 'Activate the About link')
    checks.append(('Enter activates mobile About link', True))
    cdp.visit(origin + '/')
    for _ in range(3):
        cdp.key('Tab', 9)
    cdp.key('Enter', 13)
    cdp.key('Enter', 13)
    checks.append(('Enter closes the mobile menu through its toggle', not cdp.js('document.querySelector(".mobile-menu").open')))
    return checks


def check_redesign(cdp, origin):
    cdp.set_device(390, 844, True)
    cdp.visit(origin + '/')
    typefaces = cdp.js('''Promise.all([
        document.fonts.load('700 16px Inter'), document.fonts.load('italic 500 16px Inter')
    ]).then(matches => matches.map(faces => faces.some(face => face.family === 'Inter' && face.status === 'loaded')))''')
    height = cdp.js('document.documentElement.scrollHeight')
    home_sections = cdp.js('''[...document.querySelectorAll('#main > section')].map(
        section => section.getAttribute('aria-labelledby'))''')
    checks = [
        ('Local Inter regular and italic loaded', typefaces == [True, True]),
        ('Mobile homepage introduces the center before updates and resources',
         home_sections == ['home-title', 'home-updates', 'home-resources']),
        ('Mobile homepage shows all five featured updates and the heading is visible on entry',
         cdp.js('document.querySelectorAll(".home-update").length === 5 && '
                'document.getElementById("home-updates").getBoundingClientRect().bottom < innerHeight')),
    ]
    anchor = 'h.36f3fdaa78246205_0'
    cdp.call('Page.navigate', {'url': origin + '/?check=1#' + anchor})
    wait_for(lambda: cdp.js('location.pathname === "/notice/whats-new/" && location.search === "?check=1"'), 'Archived home deep link')
    checks.append(('Archived home deep link retains query and fragment', cdp.js(f'location.hash === "#{anchor}" && !!document.getElementById("{anchor}")')))
    cdp.call('Page.navigate', {'url': origin + '/home/#h.741fe7704e04895a_3'})
    wait_for(lambda: cdp.js('location.pathname === "/home/overview/"'), 'Archived resource deep link from /home/')
    checks.append(('Legacy /home/ deep link opens the partners section', cdp.js('!!document.querySelector("[id=\'h.741fe7704e04895a_3\']")')))
    cdp.visit(origin + '/home/who-we-are/')
    portraits = cdp.js('''Promise.all([...document.querySelectorAll(".profile-card img")].map(image => {
        image.loading = 'eager';
        return image.decode().then(() => [image.alt, image.currentSrc.includes("/assets/portraits/")]);
    }))''')
    checks.append(('Three source portraits load in the correct profile cards',
                   portraits == [['Kilkon Ko', True], ['Jungwon Huh', True], ['Jungtae Park', True]]))
    return checks, height


def check_information_design(cdp, origin):
    checks = []
    for width, height, mobile in DEVICE_SIZES:
        cdp.set_device(width, height, mobile)
        for route, count in [('/research-projects/', 8), ('/data-service/socio-economic-data/', 3)]:
            cdp.visit(origin + route)
            wait_for(lambda: cdp.js('getComputedStyle(document.querySelector(".tile-media")).display === "flex"'),
                     f'Media cards rendered on {route}')
            media = cdp.js('''[...document.querySelectorAll(".media-directory")].map(group =>
                [...group.querySelectorAll(".tile-media")].map(box => {
                  const rect = box.getBoundingClientRect();
                  return [rect.width, rect.height, getComputedStyle(box.querySelector("img")).objectFit];
                }))''')
            aligned = sum(map(len, media)) == count and all(
                all(abs(w - group[0][0]) < 1.2 and abs(h - group[0][1]) < 1.2
                    and 1.60 < w / h < 1.73 and fit == 'contain' for w, h, fit in group)
                for group in media
            )
            checks.append((f'{route} media tiles align at {width}px', aligned))
        cdp.visit(origin + '/home/who-we-are/')
        alignment = cdp.js('''[...document.querySelectorAll(".profile-card")].map(card =>
          [card.querySelector(".profile-heading-block").getBoundingClientRect().left,
           card.querySelector(".profile-bio").getBoundingClientRect().left,
           card.querySelector(".profile-portrait").getBoundingClientRect().width])''')
        checks.append((f'All five profile headings, bios, and portrait spaces align at {width}px',
                       len(alignment) == 5 and all(
                           all(abs(a - b) < 1 for a, b in zip(item, alignment[0])) for item in alignment
                       )))
    cdp.set_device(1440, 950, False)
    cdp.visit(origin + '/data-service/socio-economic-data/socioeconomic-index/')
    steps = cdp.js('''[...document.querySelectorAll(".data-steps li strong")].map(label => label.textContent.trim())''')
    checks.append(('Dataset instructions expose three labeled steps', steps == ['Metadata', 'Preview', 'Download']))
    cdp.visit(origin + '/research-projects/')
    checks.append(('Factsheet thumbnail and title share one destination', cdp.js('''(() => {
      const title = [...document.querySelectorAll('.tile-title')].find(link => link.textContent.trim() === 'Factsheet');
      const card = title.closest('.media-tile');
      return card.classList.contains('tile-single-link') && card.querySelectorAll('a').length === 1 &&
        new URL(title.href).pathname === '/research-projects/factsheet/';
    })()''')))
    cdp.call('Emulation.setEmulatedMedia', {'features': [{'name': 'prefers-reduced-motion', 'value': 'no-preference'}]})
    checks.append(('Catalog entrance motion is available', cdp.js('getComputedStyle(document.querySelector(".media-tile")).animationName') == 'rise-in'))
    cdp.call('Emulation.setEmulatedMedia', {'features': [{'name': 'prefers-reduced-motion', 'value': 'reduce'}]})
    checks.append(('Reduced-motion mode disables entrance and image transitions', cdp.js('''(() => {
      const tile = document.querySelector(".media-tile");
      return getComputedStyle(tile).animationName === "none" &&
        getComputedStyle(tile.querySelector("img")).transitionDuration === "0s";
    })()''')))
    cdp.call('Emulation.setEmulatedMedia', {'features': []})
    checks.append(('Navigation omits All Pages', cdp.js('!document.querySelector("nav a[href*=sitemap]")')))
    return checks


def embeds(cdp, origin, examples=EMBEDS):
    results = []
    cdp.set_device(1440, 950, False)
    cdp.call('Target.setAutoAttach', {'autoAttach': True, 'waitForDebuggerOnStart': False, 'flatten': True})
    for route, service in examples:
        cdp.visit(origin + route)
        frames = cdp.js('''[...document.querySelectorAll(".embed iframe")].map(f => ({
          title: f.title, src: f.src, open: f.closest("figure").querySelector("a")?.href || null
        }))''')
        if service == 'YouTube':
            selector = '.embed iframe[src*="youtube"]'
        elif service == 'Google Sheets':
            selector = '.embed iframe[src*="spreadsheets"]'
        elif service == 'Google Sheets published chart':
            selector = '.embed iframe[src*="pubchart"]'
        elif service.startswith('Looker Studio'):
            selector = '.embed iframe[src*="/embed/reporting/"]'
        else:
            selector = '.embed iframe'
        cdp.js(f'''(() => {{const frame = document.querySelector({json.dumps(selector)});
                     if (frame) {{frame.scrollIntoView(); frame.loading = 'eager';}}}})()''')
        sleep(3.3)
        cdp.call('Page.getFrameTree')
        failures = [
            event['params'].get('blockedReason') or event['params'].get('errorText')
            for event in cdp.events if event.get('method') == 'Network.loadingFailed'
        ]
        data = []
        for event in list(cdp.events):
            if event.get('method') != 'Target.attachedToTarget':
                continue
            params = event['params']
            if params['targetInfo'].get('type') != 'iframe':
                continue
            try:
                info = cdp.js('''({
                    href: location.href, title: document.title, text: document.body?.innerText?.slice(0, 250),
                    svg: document.querySelectorAll("svg,canvas").length,
                    plotly: typeof Plotly !== "undefined"
                })''', params['sessionId'])
                if info:
                    if service == 'ASEAN WB & IMF' and 'asean-wb-imf.html' in info['href']:
                        info['world_bank_indicator'] = check_world_bank(cdp, params['sessionId'])
                        if '--dashboard' in sys.argv:
                            info['imf_indicator'] = check_imf(cdp, params['sessionId'])
                    data.append(info)
            except RuntimeError:
                continue
        results.append({'service': service, 'route': route, 'frames': frames, 'network_failures': failures, 'frame_document_samples': data})
        print(f'Browser embed checked: {service}', flush=True)
    return results


def check_world_bank(cdp, session):
    def evaluate(expression):
        return cdp.js(expression, session)

    try:
        cdp.call('Runtime.enable', session=session)
        cdp.call('Network.enable', session=session)
        wait_for(lambda: evaluate('typeof addIndicator === "function" && typeof Plotly !== "undefined"'),
                 'World Bank dashboard scripts', timeout=10)
        evaluate('void addIndicator("SP.POP.TOTL", "Population, total")')
        wait_for(lambda: evaluate('document.querySelectorAll(".js-plotly-plot").length > 0'),
                 'A World Bank chart with a selected indicator', timeout=16)
        return {'plotly_charts': evaluate('document.querySelectorAll(".js-plotly-plot").length'),
                'data_points': evaluate('document.getElementById("statDataPoints").textContent.trim()')}
    except RuntimeError as error:
        status = evaluate('''({
            points: document.getElementById("statDataPoints").textContent.trim(),
            indicatorCount: document.getElementById("statIndicatorCount").textContent.trim(),
            loading: document.getElementById("loadingText").textContent.trim()
        })''')
        messages = []
        for event in list(cdp.events):
            if event.get('sessionId') != session:
                continue
            params = event.get('params', {})
            if event.get('method') == 'Runtime.consoleAPICalled':
                args = [str(item.get('value', item.get('description', ''))) for item in params.get('args', [])]
                messages.append(' '.join(args)[:300])
            if event.get('method') == 'Network.loadingFailed':
                messages.append(str(params.get('errorText')) + ' ' + str(params.get('corsErrorStatus', '')))
        return {'incomplete': str(error), 'dashboard_status': status, 'messages': messages[-20:]}


def check_imf(cdp, session):
    def evaluate(expression):
        return cdp.js(expression, session)

    try:
        evaluate('''window.aricImfProbe = null;
                    void fetchIMFIndicatorData('NGDP_RPCH')
                      .then(data => window.aricImfProbe = {
                          countries: Object.values(data).filter(country => country.years.length).length,
                          data_points: Object.values(data).reduce((total, country) => total + country.years.length, 0)
                      })
                      .catch(error => window.aricImfProbe = {incomplete: error.message});''')
        wait_for(lambda: evaluate('window.aricImfProbe !== null'), 'IMF DataMapper indicator response', timeout=18)
        return evaluate('window.aricImfProbe')
    except RuntimeError as error:
        return {'incomplete': str(error)}


def main():
    with TemporaryDirectory(prefix='aric-chrome-', ignore_cleanup_errors=True) as profile:
        chrome = Popen([str(CHROME), '--headless=new', '--disable-gpu', '--remote-debugging-port=0',
                        f'--user-data-dir={profile}', '--no-first-run', '--no-default-browser-check', 'about:blank'],
                       stdout=DEVNULL, stderr=DEVNULL, creationflags=CREATE_NO_WINDOW)
        try:
            endpoint = Path(profile) / 'DevToolsActivePort'
            wait_for(endpoint.exists, 'Chrome DevTools port')
            port = int(endpoint.read_text().splitlines()[0])
            client = DevTools(port)
            client.call('Page.enable')
            client.call('Network.enable')
            with ThreadingHTTPServer(('127.0.0.1', 0), QuietServer) as server:
                Thread(target=server.serve_forever, daemon=True).start()
                origin = f'http://127.0.0.1:{server.server_port}'
                if '--dashboard' in sys.argv:
                    report = embeds(client, origin, [item for item in EMBEDS if item[1] == 'ASEAN WB & IMF'])
                    (AUDIT / 'browser-dashboard.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                    server.shutdown()
                    return 0
                if '--embeds' in sys.argv:
                    report = embeds(client, origin)
                    (AUDIT / 'browser-embeds.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                    server.shutdown()
                    return 0
                layouts = scan_layout(client, origin)
                keys = keyboard(client, origin)
                redesign, home_height = check_redesign(client, origin)
                information = check_information_design(client, origin)
                problems = [row for row in layouts if row['renderedWidth'] > row['viewport']
                            or not row['heading'] or not row['nav'] or row['badLoadedImages']]
                report = {'measurements': len(layouts), 'widths': dict(Counter(row['preset'] for row in layouts)),
                          'keyboard': keys, 'redesign': redesign, 'mobile_home_height': home_height,
                          'information_design': information,
                          'layout_problems': problems}
                (AUDIT / 'browser-results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                print(json.dumps(report, ensure_ascii=False, indent=2))
                server.shutdown()
                return 1 if problems or not all(ok for _, ok in keys + redesign + information) else 0
        finally:
            chrome.terminate()
            chrome.wait(timeout=10)


if __name__ == '__main__':
    raise SystemExit(main())

