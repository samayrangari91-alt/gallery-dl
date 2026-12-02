"""Gallery DL core logic (no GUI). Used by the Android app, testable on any computer."""
import re, json, ssl, time, random, threading
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from html.parser import HTMLParser

UA = 'GalleryDL chapter downloader (authorized use)'

def _ssl_ctx():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return None
SSL_CTX = _ssl_ctx()

def http_get(url, referer=None, limit=5_000_000, timeout=30):
    headers = {'User-Agent': UA, 'Accept': '*/*'}
    if referer: headers['Referer'] = referer
    with urlopen(Request(url, headers=headers), timeout=timeout, context=SSL_CTX) as resp:
        return resp.read(limit), resp.headers.get('Content-Type', ''), resp.headers.get_content_charset()

# ---------------------------------------------------------------- chapter list
NUM_PATTERNS = [r'chapter\s*[-:#_/]?\s*(\d+(?:[.-]\d+)?)', r'chap\s*[-:#_/]?\s*(\d+(?:[.-]\d+)?)',
                r'episode\s*[-:#_/]?\s*(\d+(?:[.-]\d+)?)', r'ch[-_](\d+(?:[.-]\d+)?)']

def parse_links_text(text):
    """Text with one chapter link per line -> (chapters[(number,url)], how_numbered, skipped_lines).
    Formats: 'https://..', '12 https://..', '12.5, https://..'. '#' lines are comments."""
    rows = []; skipped = 0; seen = set()
    for raw in text.splitlines():
        line = raw.strip().lstrip('\ufeff')
        if not line or line.startswith('#'): continue
        m = re.search(r'https?://[^\s,;"\'<>]+', line)
        if not m: skipped += 1; continue
        url = m.group(0).rstrip('.,);')
        if url in seen: continue
        seen.add(url)
        explicit = None
        pre = line[:m.start()].strip(' \t,;:-=>')
        pm = re.fullmatch(r'(?:chapter|chap|ch|episode)?\s*#?\s*(\d+(?:\.\d+)?)', pre, re.I)
        if pm: explicit = float(pm.group(1))
        from_url = None
        path = urlparse(url).path
        for pat in NUM_PATTERNS:
            mm = re.search(pat, path, re.I)
            if mm:
                try: from_url = float(mm.group(1).replace('-', '.')); break
                except ValueError: pass
        rows.append((explicit, from_url, url))
    if not rows: return [], '', skipped
    def unique(v): return None not in v and len(set(v)) == len(v)
    ex = [r[0] for r in rows]; fu = [r[1] for r in rows]
    if unique(ex): nums = ex; how = 'numbers written in the file'
    elif unique(fu): nums = fu; how = 'numbers found inside the links'
    else: nums = [float(i + 1) for i in range(len(rows))]; how = 'line order'
    return sorted(zip(nums, [r[2] for r in rows]), key=lambda c: c[0]), how, skipped

class AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.links = []; self._href = None; self._text = []
    def handle_starttag(self, tag, attrs):
        if tag.lower() == 'a': self._href = dict(attrs).get('href'); self._text = []
    def handle_data(self, data):
        if self._href is not None: self._text.append(data)
    def handle_endtag(self, tag):
        if tag.lower() == 'a' and self._href is not None:
            self.links.append((self._href, ' '.join(self._text).strip())); self._href = None; self._text = []

def scan_series(url):
    """Scan an index page. Returns (chapters, error_message, category)."""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc:
            return [], 'Enter a valid http/https page URL.', 'error'
        try:
            raw, _, cs = http_get(url, limit=3_000_000, timeout=20)
            html = raw.decode(cs or 'utf-8', 'replace')
        except HTTPError as e:
            if e.code == 403: return [], 'The source denied this scan (HTTP 403). Gallery DL will not bypass access restrictions.', 'blocked'
            if e.code in (429, 503): return [], f'The source temporarily refused requests (HTTP {e.code}). Wait and retry.', 'temporary'
            return [], f'HTTP error {e.code}: {e.reason}', 'http'
        except URLError as e:
            return [], f'Network error: {getattr(e, "reason", e)}. Check your connection.', 'network'
        p = AnchorParser(); p.feed(html); found = {}
        for href, label in p.links:
            absolute = urljoin(url, href); pu = urlparse(absolute)
            if pu.scheme not in ('http', 'https') or pu.netloc != parsed.netloc: continue
            cand = label + ' ' + pu.path; number = None
            for pat in NUM_PATTERNS:
                m = re.search(pat, cand, re.I)
                if m:
                    try: number = float(m.group(1).replace('-', '.')); break
                    except ValueError: pass
            if number is not None: found.setdefault(number, absolute)
        return sorted(found.items()), '', ''
    except Exception as e:
        return [], f'Scan failed: {e}', 'error'

# ---------------------------------------------------------------- images
class ImgParser(HTMLParser):
    ATTRS = ('data-src', 'data-lazy-src', 'data-original', 'data-url', 'src')
    def __init__(self):
        super().__init__(); self.urls = []
    def handle_starttag(self, tag, attrs):
        if tag.lower() != 'img': return
        d = dict(attrs)
        for a in self.ATTRS:
            v = (d.get(a) or '').strip()
            if v and not v.startswith('data:'): self.urls.append(v); break

IMG_EXT = ('.jpg', '.jpeg', '.png', '.webp', '.gif', '.avif')
SKIP_WORDS = ('logo', 'icon', 'avatar', 'sprite', 'favicon', 'banner', 'emoji', 'loading', 'placeholder')
JS_IMG = re.compile(r'''https?:\\?/\\?/[^"'\s<>]+\.(?:jpe?g|png|webp|avif)''', re.I)

def extract_images(html, base_url):
    p = ImgParser(); p.feed(html)
    urls = [urljoin(base_url, u) for u in p.urls]
    if len(urls) < 2:   # images embedded in inline JSON/JS
        urls += [m.group(0).replace('\\/', '/') for m in JS_IMG.finditer(html)]
    out = []; seen = set()
    for u in urls:
        path = urlparse(u).path.lower()
        if not path.endswith(IMG_EXT) or any(w in path for w in SKIP_WORDS) or u in seen: continue
        seen.add(u); out.append(u)
    return out

def chapter_folder_name(number):
    whole, _, frac = ('%g' % number).partition('.')
    return 'Chapter ' + whole.zfill(4) + ('.' + frac if frac else '')

def safe_name(text, default='Series'):
    t = re.sub(r'[\\/:*?"<>|\r\n\t]+', ' ', text or '').strip(' .')
    return re.sub(r'\s+', ' ', t)[:60] or default

def guess_series_name(url_or_file):
    s = (url_or_file or '').strip()
    if not s: return ''
    if s.startswith('http'):
        parts = [p for p in urlparse(s).path.split('/') if p]
        for p in reversed(parts):
            if not re.search(r'chapter|chap|episode', p, re.I):
                return safe_name(re.sub(r'[-_]+', ' ', p).title(), '')
        return ''
    return safe_name(Path(s).stem.replace('_', ' ').replace('-', ' ').title(), '')

# ---------------------------------------------------------------- storage
class DiskStorage:
    """Saves to a normal folder (used on desktop for testing)."""
    def __init__(self, root): self.root = Path(root)
    def where(self): return str(self.root)
    def exists(self, series, chapter, name, url):
        f = self.root / series / chapter / name
        return f.exists() and f.stat().st_size > 0
    def save(self, series, chapter, name, data, url):
        d = self.root / series / chapter; d.mkdir(parents=True, exist_ok=True)
        (d / name).write_bytes(data); return True

class AndroidStorage:
    """Saves into the phone's gallery: Pictures/<App name>/<Series>/<Chapter>/NNN.jpg"""
    def __init__(self, private_dir):
        from androidstorage4kivy import SharedStorage
        from jnius import autoclass
        self.ss = SharedStorage()
        self.collection = autoclass('android.os.Environment').DIRECTORY_PICTURES
        self.tmp = Path(private_dir) / 'tmp'; self.tmp.mkdir(parents=True, exist_ok=True)
        self.done_file = Path(private_dir) / 'done.json'
        try: self.done = set(json.loads(self.done_file.read_text()))
        except Exception: self.done = set()
        try: self.app_title = self.ss.get_app_title()
        except Exception: self.app_title = 'Gallery DL'
    def where(self): return f'Pictures/{self.app_title}'
    def exists(self, series, chapter, name, url): return url in self.done
    def save(self, series, chapter, name, data, url):
        tmp = self.tmp / ('tmp_' + name); tmp.write_bytes(data)
        try:
            uri = self.ss.copy_to_shared(str(tmp), collection=self.collection, filepath=f'{series}/{chapter}/{name}')
        finally:
            try: tmp.unlink()
            except Exception: pass
        if uri is None: return False
        self.done.add(url)
        if len(self.done) % 10 == 0: self.flush()
        return True
    def flush(self):
        try: self.done_file.write_text(json.dumps(sorted(self.done)))
        except Exception: pass

# ---------------------------------------------------------------- downloader
class Downloader(threading.Thread):
    """cb must provide: progress(int 0-100), status(str), log(str), finished(str)."""
    def __init__(self, chapters, series, storage, cb, dmin=2.0, dmax=5.0, batch=20, pause=20):
        super().__init__(daemon=True)
        self.chapters = chapters; self.series = safe_name(series); self.storage = storage; self.cb = cb
        self.dmin = dmin; self.dmax = max(dmin, dmax); self.batch = max(1, batch); self.pause = pause
        self.cancel = threading.Event()
    def _sleep(self, sec):
        end = time.time() + sec
        while time.time() < end and not self.cancel.is_set(): time.sleep(0.2)
    def run(self):
        cb = self.cb; total = len(self.chapters); saved = 0; failed = 0
        try:
            for ci, (number, link) in enumerate(self.chapters):
                if self.cancel.is_set(): break
                if ci > 0:
                    if ci % self.batch == 0: cb.log(f'Batch pause {self.pause}s...'); self._sleep(self.pause)
                    else: self._sleep(random.uniform(self.dmin, self.dmax))
                    if self.cancel.is_set(): break
                name = chapter_folder_name(number)
                cb.status(f'{name}: reading page ({ci + 1}/{total})')
                try:
                    raw, _, cs = http_get(link, referer=link)
                    html = raw.decode(cs or 'utf-8', 'replace')
                except HTTPError as e:
                    cb.log(f'{name}: page failed (HTTP {e.code}) - skipped.'); failed += 1; continue
                except Exception as e:
                    cb.log(f'{name}: page failed ({e}) - skipped.'); failed += 1; continue
                images = extract_images(html, link)
                if not images:
                    cb.log(f'{name}: no images found in page HTML (site may load them with JavaScript).'); failed += 1; continue
                cb.log(f'{name}: {len(images)} images found.')
                for ii, img in enumerate(images):
                    if self.cancel.is_set(): break
                    ext = Path(urlparse(img).path).suffix.lower() or '.jpg'
                    fname = f'{ii + 1:03d}{ext}'
                    cb.progress(int((ci + ii / len(images)) / total * 100))
                    cb.status(f'{name}: image {ii + 1}/{len(images)}')
                    try:
                        if self.storage.exists(self.series, name, fname, img): saved += 1; continue
                        data, ctype, _ = http_get(img, referer=link, limit=50_000_000)
                        if ctype and not ctype.lower().startswith(('image/', 'application/octet-stream', 'binary/')):
                            cb.log(f'{name}: image {ii + 1} skipped (type {ctype}).'); failed += 1; continue
                        if len(data) < 500: cb.log(f'{name}: image {ii + 1} skipped (too small).'); failed += 1; continue
                        if self.storage.save(self.series, name, fname, data, img): saved += 1
                        else: cb.log(f'{name}: image {ii + 1} could not be saved.'); failed += 1
                    except Exception as e:
                        cb.log(f'{name}: image {ii + 1} failed ({e}).'); failed += 1
                    self._sleep(0.3)
                cb.progress(int((ci + 1) / total * 100))
            if hasattr(self.storage, 'flush'): self.storage.flush()
            cb.finished(('Cancelled. ' if self.cancel.is_set() else 'Done. ') + f'{saved} images saved, {failed} problems. Saved in {self.storage.where()}/{self.series}')
        except Exception as e:
            cb.finished(f'Download failed: {e}')
