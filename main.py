import os, sys, math, threading
from pathlib import Path
from kivy.utils import platform
from kivy.config import Config
if platform not in ('android', 'ios'):
    Config.set('graphics', 'width', '412'); Config.set('graphics', 'height', '840')
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.graphics import Color, Rectangle
from kivy.properties import NumericProperty
from kivy.uix.widget import Widget

import core

BG = (0.043, 0.043, 0.051, 1); PANEL = (0.075, 0.075, 0.088, 1); PANEL2 = (0.10, 0.10, 0.12, 1)
ORANGE = (1, 0.416, 0, 1); TEXT = (0.95, 0.95, 0.93, 1); MUTED = (0.72, 0.72, 0.70, 1)
Window.clearcolor = BG
Window.softinput_mode = 'below_target'
HERE = Path(__file__).resolve().parent

def keep_screen_on(on):
    if platform != 'android': return
    try:
        from android.runnable import run_on_ui_thread
        from jnius import autoclass
        @run_on_ui_thread
        def _do():
            act = autoclass('org.kivy.android.PythonActivity').mActivity
            flag = autoclass('android.view.WindowManager$LayoutParams').FLAG_KEEP_SCREEN_ON
            w = act.getWindow(); (w.addFlags if on else w.clearFlags)(flag)
        _do()
    except Exception:
        pass

class OButton(Button):
    def __init__(self, primary=False, **kw):
        self.primary = primary
        kw.setdefault('size_hint_y', None); kw.setdefault('height', dp(46)); kw.setdefault('font_size', sp(14))
        super().__init__(background_normal='', background_down='', background_disabled_normal='',
                         bold=True, **kw)
        self._paint()
        self.bind(disabled=lambda *a: self._paint(), state=lambda *a: self._paint())
    def _paint(self):
        if self.disabled:
            self.background_color = (0.11, 0.09, 0.07, 1) if self.primary else (0.09, 0.09, 0.10, 1)
            self.disabled_color = (0.45, 0.40, 0.36, 1)
        elif self.primary:
            self.background_color = (0.80, 0.33, 0, 1) if self.state == 'down' else ORANGE; self.color = (0, 0, 0, 1)
        else:
            self.background_color = (0.85, 0.35, 0, 1) if self.state == 'down' else PANEL2
            self.color = (0, 0, 0, 1) if self.state == 'down' else ORANGE

class Field(TextInput):
    def __init__(self, **kw):
        kw.setdefault('multiline', False); kw.setdefault('size_hint_y', None); kw.setdefault('height', dp(44))
        super().__init__(background_normal='', background_active='', background_color=PANEL,
                         foreground_color=TEXT, hint_text_color=(0.5, 0.5, 0.5, 1), cursor_color=ORANGE,
                         selection_color=(1, 0.416, 0, 0.4), padding=(dp(10), dp(12)), write_tab=False,
                         font_size=sp(14), **kw)

def lbl(text, color=TEXT, size=13, bold=False, h=None, halign='left', **kw):
    l = Label(text=text, color=color, font_size=sp(size), bold=bold, halign=halign, valign='middle', markup=False, **kw)
    l.bind(size=lambda w, s: setattr(w, 'text_size', (s[0], s[1])))
    if h: l.size_hint_y = None; l.height = dp(h)
    return l

class Bar(BoxLayout):
    def __init__(self, **kw):
        super().__init__(size_hint_y=None, height=dp(3), **kw)
        with self.canvas:
            Color(*ORANGE); self.r = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=lambda *a: setattr(self.r, 'pos', self.pos), size=lambda *a: setattr(self.r, 'size', self.size))

class OrangeProgress(Widget):
    value = NumericProperty(0); max = NumericProperty(100)
    def __init__(self, **kw):
        super().__init__(size_hint_y=None, height=dp(10), **kw)
        self.bind(pos=self._draw, size=self._draw, value=self._draw, max=self._draw); self._draw()
    def _draw(self, *a):
        self.canvas.clear()
        with self.canvas:
            Color(0.12, 0.12, 0.14, 1); Rectangle(pos=self.pos, size=self.size)
            Color(*ORANGE); Rectangle(pos=self.pos, size=(self.width * max(0, min(self.value, self.max)) / float(self.max or 1), self.height))

class UICallbacks:
    """Downloader runs in a thread; hop to the UI thread for every update."""
    def __init__(self, app): self.app = app
    def progress(self, v): Clock.schedule_once(lambda dt: setattr(self.app.progress, 'value', v))
    def status(self, t): Clock.schedule_once(lambda dt: setattr(self.app.status, 'text', t))
    def log(self, t): Clock.schedule_once(lambda dt: self.app.add_log(t))
    def finished(self, t): Clock.schedule_once(lambda dt: self.app.download_finished(t))

class GalleryDLApp(App):
    title = 'Gallery DL'
    def build(self):
        self.icon = str(HERE / 'assets' / 'icon.png')
        self.chapters = []; self.worker = None; self.log_lines = []; self.storage = None
        root = BoxLayout(orientation='vertical', padding=(dp(12), dp(10), dp(12), dp(10)), spacing=dp(8))
        with root.canvas.before:
            Color(*BG); self._bg = Rectangle(pos=root.pos, size=root.size)
        root.bind(pos=lambda w, v: setattr(self._bg, 'pos', v), size=lambda w, v: setattr(self._bg, 'size', v))
        # header
        head = BoxLayout(size_hint_y=None, height=dp(62), spacing=dp(10))
        head.add_widget(Image(source=self.icon, size_hint_x=None, width=dp(58), fit_mode='contain'))
        col = BoxLayout(orientation='vertical')
        col.add_widget(lbl('GALLERY DL', ORANGE, 26, True))
        col.add_widget(lbl('SOUL REAPER EDITION', MUTED, 11, True, h=16))
        head.add_widget(col); root.add_widget(head); root.add_widget(Bar())
        # source
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        self.url = Field(hint_text='Series page URL (optional)'); row.add_widget(self.url)
        self.scan_btn = OButton(text='SCAN', size_hint_x=None, width=dp(84), height=dp(44)); self.scan_btn.bind(on_release=self.do_scan)
        row.add_widget(self.scan_btn); root.add_widget(row)
        row2 = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        b1 = OButton(text='LOAD .TXT', height=dp(44)); b1.bind(on_release=self.pick_txt)
        b2 = OButton(text='PASTE LINKS', height=dp(44)); b2.bind(on_release=self.paste_links)
        row2.add_widget(b1); row2.add_widget(b2); root.add_widget(row2)
        self.series = Field(hint_text='Series name (folder in your gallery)'); root.add_widget(self.series)
        self.summary = lbl('No chapters yet. Scan a page, load a .txt or paste links.', (1, 0.60, 0.30, 1), 12, True, h=34)
        root.add_widget(self.summary)
        # range + pacing
        r = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        r.add_widget(lbl('From', MUTED, 12, True, size_hint_x=None, width=dp(36)))
        self.start = Field(text='1', input_filter='float'); r.add_widget(self.start)
        r.add_widget(lbl('To', MUTED, 12, True, size_hint_x=None, width=dp(22)))
        self.end = Field(text='20', input_filter='float'); r.add_widget(self.end); root.add_widget(r)
        r2 = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        r2.add_widget(lbl('Delay s', MUTED, 12, True, size_hint_x=None, width=dp(54)))
        self.dmin = Field(text='2', input_filter='float'); r2.add_widget(self.dmin)
        r2.add_widget(lbl('to', MUTED, 12, True, size_hint_x=None, width=dp(20)))
        self.dmax = Field(text='5', input_filter='float'); r2.add_widget(self.dmax); root.add_widget(r2)
        # actions
        a = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(6))
        self.go = OButton(text='RELEASE  //  DOWNLOAD', primary=True, height=dp(52), font_size=sp(15)); self.go.disabled = True
        self.go.bind(on_release=self.start_download)
        self.stop_btn = OButton(text='SEAL', size_hint_x=None, width=dp(84), height=dp(52)); self.stop_btn.disabled = True
        self.stop_btn.bind(on_release=self.cancel_download)
        a.add_widget(self.go); a.add_widget(self.stop_btn); root.add_widget(a)
        self.progress = OrangeProgress(); root.add_widget(self.progress)
        self.status = lbl('Ready', ORANGE, 12, True, h=36); root.add_widget(self.status)
        root.add_widget(lbl('SPIRIT LOG', (1, 0.60, 0.30, 1), 11, True, h=16))
        sv = ScrollView(do_scroll_x=False, bar_color=ORANGE, bar_width=dp(3))
        self.logl = Label(text='', color=MUTED, font_size=sp(11), halign='left', valign='top', size_hint_y=None)
        self.logl.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)), texture_size=lambda w, s: setattr(w, 'height', max(s[1], dp(40))))
        sv.add_widget(self.logl); self.sv = sv; root.add_widget(sv)
        return root

    def on_start(self):
        try:
            if platform == 'android':
                self.storage = core.AndroidStorage(self.user_data_dir)
            else:
                self.storage = core.DiskStorage(Path.home() / 'Pictures' / 'Gallery DL')
        except Exception as e:
            self.add_log(f'Storage setup failed: {e}')

    def on_pause(self): return True
    def on_resume(self): pass

    # ------------------------------------------------------------- helpers
    def add_log(self, msg):
        import time
        self.log_lines.append(f'[{time.strftime("%H:%M:%S")}] {msg}'); self.log_lines = self.log_lines[-200:]
        self.logl.text = '\n'.join(self.log_lines); self.sv.scroll_y = 0
    def popup(self, title, text):
        box = BoxLayout(orientation='vertical', padding=dp(12), spacing=dp(10))
        box.add_widget(lbl(text, TEXT, 13)); b = OButton(text='OK'); box.add_widget(b)
        p = Popup(title=title, content=box, size_hint=(.9, .4), background='', background_color=PANEL, separator_color=ORANGE, title_color=ORANGE)
        b.bind(on_release=p.dismiss); p.open()
    def set_chapters(self, chapters, note):
        self.chapters = chapters
        if not chapters:
            self.summary.text = 'No chapter links found.'; self.go.disabled = True; return
        lo, hi = chapters[0][0], chapters[-1][0]
        self.start.text = str(int(lo)); self.end.text = str(int(math.ceil(hi)))
        self.summary.text = f'{len(chapters)} chapters ({lo:g} to {hi:g}). {note}'
        self.go.disabled = False; self.status.text = 'Chapters ready'; self.add_log(f'{len(chapters)} chapters ready. {note}')

    # ------------------------------------------------------------- source: scan
    def do_scan(self, *a):
        url = self.url.text.strip()
        if not url: self.popup('Series URL', 'Paste the series page URL first, or use LOAD .TXT / PASTE LINKS.'); return
        self.scan_btn.disabled = True; self.scan_btn.text = '...'; self.status.text = 'Scanning page...'; self.add_log('Scanning series page...')
        if not self.series.text.strip(): self.series.text = core.guess_series_name(url)
        def work():
            res = core.scan_series(url)
            Clock.schedule_once(lambda dt: self.scan_done(*res))
        threading.Thread(target=work, daemon=True).start()
    def scan_done(self, chapters, error, category):
        self.scan_btn.disabled = False; self.scan_btn.text = 'SCAN'
        if error:
            self.status.text = 'Scan failed'; self.add_log(error); self.popup('Scan failed', error + '\n\nTip: use LOAD .TXT or PASTE LINKS with your own list.'); return
        if not chapters:
            self.add_log('No chapter links recognised on this page.')
            self.popup('Nothing found', 'No chapter links were found in that page.\nUse LOAD .TXT or PASTE LINKS with your own list.')
        self.set_chapters(chapters, 'Found by scanning.')

    # ------------------------------------------------------------- source: txt / paste
    def use_text(self, text, source_name=''):
        chapters, how, skipped = core.parse_links_text(text)
        if not chapters: self.popup('No links', 'No http/https links found.\nPut one chapter link per line.'); return
        if not self.series.text.strip() and source_name: self.series.text = core.guess_series_name(source_name)
        self.set_chapters(chapters, f'Numbered by {how}.')
        if skipped: self.add_log(f'{skipped} line(s) without a link were skipped.')
    def paste_links(self, *a):
        box = BoxLayout(orientation='vertical', padding=dp(10), spacing=dp(8))
        ti = Field(hint_text='Long-press here and paste your links (one per line)', multiline=True, size_hint_y=1)
        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        ok = OButton(text='USE LINKS', primary=True); cancel = OButton(text='CLOSE'); row.add_widget(ok); row.add_widget(cancel)
        box.add_widget(ti); box.add_widget(row)
        p = Popup(title='Paste chapter links', content=box, size_hint=(.96, .8), background='', background_color=PANEL, separator_color=ORANGE, title_color=ORANGE)
        ok.bind(on_release=lambda *x: (p.dismiss(), self.use_text(ti.text))); cancel.bind(on_release=p.dismiss); p.open()
    def pick_txt(self, *a):
        if platform == 'android':
            try:
                from androidstorage4kivy import Chooser
                self._chooser = Chooser(lambda uris: Clock.schedule_once(lambda dt: self.txt_chosen(uris)))
                self._chooser.choose_content('*/*')
            except Exception as e:
                self.popup('File picker', f'Could not open the file picker: {e}\nUse PASTE LINKS instead.')
        else:   # desktop testing helper
            fc = FileChooserListView(path=str(Path.home()), filters=['*.txt'])
            box = BoxLayout(orientation='vertical'); box.add_widget(fc); b = OButton(text='OPEN', primary=True); box.add_widget(b)
            p = Popup(title='Choose .txt', content=box, size_hint=(.95, .9)); p.open()
            b.bind(on_release=lambda *x: (p.dismiss(), self.read_txt_path(fc.selection[0]) if fc.selection else None))
    def txt_chosen(self, uris):
        try:
            from androidstorage4kivy import SharedStorage
            if not uris: return
            path = SharedStorage().copy_from_shared(uris[0])
            if not path: raise RuntimeError('could not open the chosen file')
            self.read_txt_path(path)
        except Exception as e:
            self.popup('Load .txt', f'Could not read that file: {e}\nUse PASTE LINKS instead.')
    def read_txt_path(self, path):
        raw = Path(path).read_bytes()
        try: text = raw.decode('utf-8-sig')
        except UnicodeDecodeError: text = raw.decode('latin-1')
        self.use_text(text, Path(path).name if not Path(path).name.startswith(('tmp', 'cache')) else '')

    # ------------------------------------------------------------- download
    def start_download(self, *a):
        def num(t, d):
            try: return float(t)
            except ValueError: return d
        lo, hi = num(self.start.text, 0), num(self.end.text, 10 ** 9)
        sel = [(n, l) for n, l in self.chapters if lo <= n <= hi]
        if not sel: self.popup('Download', 'No chapters fall inside the selected range.'); return
        if self.storage is None: self.popup('Storage', 'Storage is not ready on this device.'); return
        series = self.series.text.strip() or 'Gallery DL'
        dmin = max(1.0, num(self.dmin.text, 2)); dmax = max(dmin, num(self.dmax.text, 5))
        self.go.disabled = True; self.scan_btn.disabled = True; self.stop_btn.disabled = False; self.progress.value = 0
        keep_screen_on(True)
        self.add_log(f'Starting: {len(sel)} chapters -> {self.storage.where()}/{core.safe_name(series)}')
        self.worker = core.Downloader(sel, series, self.storage, UICallbacks(self), dmin, dmax); self.worker.start()
    def cancel_download(self, *a):
        if self.worker: self.worker.cancel.set(); self.status.text = 'Sealing...'
    def download_finished(self, msg):
        self.status.text = msg; self.add_log(msg)
        if msg.startswith('Done'): self.progress.value = 100
        self.go.disabled = False; self.scan_btn.disabled = False; self.stop_btn.disabled = True; keep_screen_on(False)

if __name__ == '__main__':
    GalleryDLApp().run()
