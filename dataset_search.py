# -*- coding: utf-8 -*-
"""Windows dataset path search: Tkinter GUI + ripgrep, no pip dependencies."""
import codecs
import os
import sys
from pathlib import Path
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import webbrowser
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent
BUNDLE_DIR = Path(getattr(sys, '_MEIPASS', APP_DIR))
RG = str(BUNDLE_DIR / 'rg.exe')
SOURCE = 'find.txt'
PROJECT_URL = 'https://github.com/feeday/find-txt'
ENGINE_URL = 'https://github.com/BurntSushi/ripgrep/releases'
ENGINE_X64_URL = ENGINE_URL + '/download/16.0.0/ripgrep-16.0.0-x86_64-pc-windows-msvc.zip'


def resolve_source(value):
    path = Path(value.strip().strip('"')).expanduser()
    return str(path if path.is_absolute() else APP_DIR / path)
BLOCK = 32 * 1024 * 1024
LIMIT = 2000


def encoding_for(path, choice):
    if choice != '自动检测':
        return {'UTF-8': 'utf-8', 'GB18030': 'gb18030', 'UTF-16 LE': 'utf-16-le', 'UTF-16 BE': 'utf-16-be'}[choice]
    with open(path, 'rb') as f:
        sample = f.read(1024 * 1024)
    for bom, enc in [(codecs.BOM_UTF8, 'utf-8'), (codecs.BOM_UTF16_LE, 'utf-16-le'), (codecs.BOM_UTF16_BE, 'utf-16-be')]:
        if sample.startswith(bom):
            return enc
    try:
        codecs.getincrementaldecoder('utf-8')().decode(sample, final=False)
        return 'utf-8'
    except UnicodeDecodeError:
        return 'gb18030'


def blocks(path, enc, size=BLOCK):
    """Yield complete lines as UTF-8 bytes, and original bytes represented."""
    wide = enc.startswith('utf-16')
    sep = b'\n\x00' if enc == 'utf-16-le' else b'\x00\n' if enc == 'utf-16-be' else b'\n'
    carry = b''
    first = True
    with open(path, 'rb') as f:
        while True:
            incoming = f.read(size)
            data = carry + incoming
            if not data:
                break
            if incoming:
                pos = data.rfind(sep)
                while wide and pos >= 0 and pos % 2:
                    pos = data.rfind(sep, 0, pos)
                cut = pos + len(sep) if pos >= 0 else 0
                if not cut:
                    carry = data
                    continue
            else:
                cut = len(data)
            raw, carry = data[:cut], data[cut:]
            s = raw.decode(enc, errors='strict')
            if first:
                s = s.removeprefix('\ufeff')
                first = False
            yield s.encode('utf-8'), len(raw)
            if not incoming:
                break


def command(rg, query, mode):
    base = [rg, '--no-config', '--color', 'never', '--no-heading', '--no-filename', '--no-line-number', '--text', '--crlf', '-i']
    if mode == '正则表达式':
        return base + ['-P', '-e', query, '-'], []
    if mode == '完整短语':
        return base + ['-F', '-e', query, '-'], []
    terms = query.split()
    anchor = max(terms, key=len)
    other = terms.copy()
    other.remove(anchor)
    return base + ['-F', '-e', anchor, '-'], [s.casefold() for s in other]


def filter_output(data, other):
    if not other:
        return data
    keep = []
    for row in data.split(b'\n'):
        if row:
            folded = row.decode('utf-8').casefold()
            if all(word in folded for word in other):
                keep.append(row)
    return b'\n'.join(keep) + (b'\n' if keep else b'')


class SearchApp:
    def __init__(self, root):
        self.root = root
        root.title('FindTXT | 大文本快速查询')
        root.geometry('1120x730')
        root.minsize(770, 490)
        self.events = queue.Queue()
        self.cancel = threading.Event()
        self.lock = threading.Lock()
        self.proc = None
        self.running = False
        self.closing = False
        self.result_path = None
        self.searched_source = None
        self.started = 0
        self.shown = 0
        self.processed = self.total = self.matches = 0
        self.src = tk.StringVar(value=SOURCE)
        self.rg = tk.StringVar(value=RG)
        self.engine_label = tk.StringVar(value='内置 ripgrep' if getattr(sys, 'frozen', False) and os.path.isfile(RG) else 'rg.exe（同目录）')
        if not os.path.isfile(RG):
            self.engine_label.set('未找到 rg.exe')
        self.query = tk.StringVar()
        self.mode = tk.StringVar(value='全部关键词')
        self.enc = tk.StringVar(value='自动检测')
        self.status = tk.StringVar(value='就绪 · 输入关键词，按 Enter 搜索')
        self.pct = tk.StringVar(value='0.0%')
        self.metrics = [tk.StringVar(value='—') for _ in range(5)]
        self.build()
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(80, self.poll)

    def build(self):
        style = ttk.Style()
        if 'clam' in style.theme_names():
            style.theme_use('clam')
        style.configure('Title.TLabel', font=('Microsoft YaHei UI', 19, 'bold'))
        style.configure('Value.TLabel', font=('Microsoft YaHei UI', 17, 'bold'), foreground='#175ba8')
        style.configure('TButton', padding=7)
        style.configure('Horizontal.TProgressbar', thickness=14)
        main = ttk.Frame(self.root, padding=18)
        main.pack(fill='both', expand=True)
        header = ttk.Frame(main)
        header.pack(fill='x')
        ttk.Label(header, text='FindTXT', style='Title.TLabel').pack(side='left')
        self.link(header, PROJECT_URL, PROJECT_URL).pack(side='right')
        ttk.Label(main, text='大文本快速搜索 · 离线运行 · 原文件只读').pack(anchor='w', pady=(3, 10))
        settings = ttk.Frame(main)
        settings.pack(fill='x')
        ttk.Label(settings, text='数据清单').grid(row=0, column=0, sticky='w', padx=(0, 8), pady=3)
        ttk.Entry(settings, textvariable=self.src).grid(row=0, column=1, sticky='ew', pady=3)
        ttk.Button(settings, text='选择 TXT', command=lambda: self.browse(self.src, [('TXT', '*.txt'), ('所有文件', '*.*')])).grid(row=0, column=2, padx=(8, 0))
        ttk.Label(settings, text='搜索引擎').grid(row=1, column=0, sticky='w', padx=(0, 8), pady=3)
        engine = ttk.Frame(settings)
        engine.grid(row=1, column=1, sticky='ew')
        ttk.Label(engine, textvariable=self.engine_label).pack(side='left')
        self.link(engine, ENGINE_URL, ENGINE_URL).pack(side='left', padx=(12, 0))
        buttons = ttk.Frame(settings)
        buttons.grid(row=1, column=2, padx=(8, 0), sticky='e')
        ttk.Button(buttons, text='下载 x64', command=lambda: self.open_url(ENGINE_X64_URL)).pack(side='left', padx=(0, 4))
        ttk.Button(buttons, text='更换', command=self.choose_engine).pack(side='left')
        settings.columnconfigure(1, weight=1)
        ttk.Label(main, text='默认读取程序同目录的 find.txt，也可选择任意 TXT。').pack(anchor='w', pady=(3, 0))
        search = ttk.Frame(main)
        search.pack(fill='x', pady=(14, 4))
        self.entry = ttk.Entry(search, textvariable=self.query, font=('Microsoft YaHei UI', 15))
        self.entry.pack(side='left', fill='x', expand=True, ipady=6)
        self.entry.bind('<Return>', lambda e: self.start())
        self.entry.focus_set()
        self.go = ttk.Button(search, text='开始搜索', command=self.start)
        self.go.pack(side='left', padx=(8, 4))
        self.stop = ttk.Button(search, text='停止', command=self.stop_search, state='disabled')
        self.stop.pack(side='left')
        opts = ttk.Frame(main)
        opts.pack(fill='x', pady=(2, 12))
        ttk.Label(opts, text='模式').pack(side='left')
        ttk.Combobox(opts, textvariable=self.mode, values=['全部关键词', '完整短语', '正则表达式'], width=13, state='readonly').pack(side='left', padx=(5, 16))
        ttk.Label(opts, text='编码').pack(side='left')
        ttk.Combobox(opts, textvariable=self.enc, values=['自动检测', 'UTF-8', 'GB18030', 'UTF-16 LE', 'UTF-16 BE'], width=12, state='readonly').pack(side='left', padx=5)
        ttk.Label(opts, text='忽略大小写 · 多关键词不限顺序').pack(side='right')
        ttk.Label(main, text='示例：report    report 2025    r:report.*2025').pack(anchor='w', pady=(0, 8))
        stats = ttk.Frame(main)
        stats.pack(fill='x', pady=(0, 8))
        for i, name in enumerate(['已扫描 / 总量', '匹配行数', '扫描速度', '已耗时', '预计剩余']):
            panel = ttk.LabelFrame(stats, text=name, padding=(9, 7))
            panel.grid(row=0, column=i, sticky='nsew', padx=(0, 5) if i < 4 else 0)
            ttk.Label(panel, textvariable=self.metrics[i], style='Value.TLabel').pack(anchor='w')
            stats.columnconfigure(i, weight=1)
        prog = ttk.Frame(main)
        prog.pack(fill='x', pady=(0, 4))
        self.bar = ttk.Progressbar(prog, maximum=100, mode='determinate')
        self.bar.pack(side='left', fill='x', expand=True)
        ttk.Label(prog, textvariable=self.pct, width=8, anchor='e').pack(side='right')
        ttk.Label(main, textvariable=self.status).pack(anchor='w', pady=(0, 8))
        result = ttk.LabelFrame(main, text=f'匹配路径（预览前 {LIMIT:,} 条，可导出全部）', padding=5)
        result.pack(fill='both', expand=True)
        self.view = tk.Text(result, wrap='none', font=('Consolas', 10), undo=False, background='#ffffff', foreground='#172536', selectbackground='#bdd8f8', state='disabled')
        y = ttk.Scrollbar(result, orient='vertical', command=self.view.yview)
        x = ttk.Scrollbar(result, orient='horizontal', command=self.view.xview)
        self.view.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        self.view.grid(row=0, column=0, sticky='nsew')
        y.grid(row=0, column=1, sticky='ns')
        x.grid(row=1, column=0, sticky='ew')
        result.rowconfigure(0, weight=1)
        result.columnconfigure(0, weight=1)
        foot = ttk.Frame(main)
        foot.pack(fill='x', pady=(9, 0))
        ttk.Button(foot, text='复制选中', command=self.copy).pack(side='left')
        ttk.Button(foot, text='复制预览', command=lambda: self.copy(True)).pack(side='left', padx=5)
        self.export = ttk.Button(foot, text='导出全部结果 TXT', command=self.save, state='disabled')
        self.export.pack(side='right')

    def open_url(self, url):
        try:
            if not webbrowser.open(url):
                messagebox.showinfo('链接', url)
        except Exception:
            messagebox.showinfo('链接', url)

    def link(self, parent, label, url):
        widget = ttk.Label(parent, text=label, foreground='#175ba8', cursor='hand2', font=('Microsoft YaHei UI', 9, 'underline'), takefocus=True)
        widget.bind('<Button-1>', lambda e: self.open_url(url))
        widget.bind('<Return>', lambda e: self.open_url(url))
        return widget

    def browse(self, var, types):
        p = filedialog.askopenfilename(initialdir=str(APP_DIR), filetypes=types)
        if p:
            selected = Path(p)
            var.set(selected.name if selected.parent == APP_DIR else str(selected))

    def choose_engine(self):
        p = filedialog.askopenfilename(initialdir=str(APP_DIR), title='选择 ripgrep (rg.exe)', filetypes=[('程序', '*.exe')])
        if p:
            self.rg.set(p)
            self.engine_label.set(Path(p).name + '（自选）')

    def clear_result(self):
        if self.result_path:
            try:
                os.unlink(self.result_path)
            except OSError:
                pass
            self.result_path = None

    def start(self):
        if self.running:
            return
        query = self.query.get().strip()
        source = self.src.get().strip().strip('"')
        path = resolve_source(source) if source else ''
        rg = self.rg.get().strip().strip('"')
        mode = self.mode.get()
        if query.lower().startswith('r:'):
            mode, query = '正则表达式', query[2:].strip()
        if not query:
            return
        if not os.path.isfile(path):
            messagebox.showerror('数据清单不存在', '请将 find.txt 放到程序同目录，或点击“选择 TXT”。')
            return
        if not os.path.isfile(rg):
            messagebox.showerror('搜索引擎不存在', '请点击“下载 x64”下载 ripgrep，解压后通过“更换”选择 rg.exe。')
            return
        self.clear_result()
        self.cancel.clear()
        self.running = True
        self.started = time.monotonic()
        self.processed = self.matches = self.shown = 0
        self.total = os.path.getsize(path)
        self.searched_source = path
        self.view.configure(state='normal')
        self.view.delete('1.0', 'end')
        self.view.configure(state='disabled')
        self.go.configure(state='disabled')
        self.stop.configure(state='normal')
        self.export.configure(state='disabled')
        self.status.set('正在检测编码并启动搜索…')
        self.update_stats()
        threading.Thread(target=self.worker, args=(path, rg, query, mode, self.enc.get()), daemon=True).start()

    def worker(self, path, rg, query, mode, choice):
        outpath = None
        done = hits = previewed = 0
        error = None
        stopped = False
        try:
            enc = encoding_for(path, choice)
            self.events.put(('status', f'扫描中 · {enc.upper()} · {mode} · 32 MiB 分块'))
            cmd, other = command(rg, query, mode)
            fd, outpath = tempfile.mkstemp(prefix='dataset_search_', suffix='.txt')
            with os.fdopen(fd, 'wb') as out:
                for data, rawsize in blocks(path, enc):
                    if self.cancel.is_set():
                        break
                    with self.lock:
                        if self.cancel.is_set():
                            break
                        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                        proc = self.proc
                    try:
                        found, err = proc.communicate(data)
                    finally:
                        with self.lock:
                            self.proc = None
                    if self.cancel.is_set():
                        break
                    if proc.returncode not in (0, 1):
                        raise RuntimeError(err.decode('utf-8', 'replace').strip() or f'rg 返回 {proc.returncode}')
                    found = filter_output(found, other)
                    if found and not found.endswith(b'\n'):
                        found += b'\n'
                    out.write(found)
                    hits += found.count(b'\n')
                    done += rawsize
                    preview = ''
                    if found and previewed < LIMIT:
                        rows = found.split(b'\n', LIMIT - previewed)[:LIMIT - previewed]
                        if rows and rows[-1] == b'':
                            rows.pop()
                        previewed += len(rows)
                        preview = b'\n'.join(rows).decode('utf-8', 'replace') + '\n' if rows else ''
                    self.events.put(('progress', done, hits, preview))
            stopped = self.cancel.is_set()
        except UnicodeDecodeError:
            error = '文本编码与所选编码不符，请切换 UTF-8、GB18030 或 UTF-16 后重试。'
        except Exception as e:
            error = str(e)
        finally:
            self.events.put(('done', outpath, done, hits, stopped, error))

    def update_stats(self):
        elapsed = max(time.monotonic() - self.started, 0.001)
        rate = self.processed / elapsed
        remain = max(self.total - self.processed, 0) / rate if rate else None
        self.metrics[0].set(f'{self.processed/2**30:.2f} / {self.total/2**30:.2f} GiB')
        self.metrics[1].set(f'{self.matches:,}')
        self.metrics[2].set(f'{rate/2**20:.1f} MiB/s')
        self.metrics[3].set(f'{elapsed:.1f} s')
        self.metrics[4].set(f'{remain:.1f} s' if remain is not None else '计算中')
        percent = min(100, self.processed / self.total * 100) if self.total else 0
        self.bar['value'] = percent
        self.pct.set(f'{percent:.1f}%')

    def poll(self):
        try:
            for _ in range(100):
                ev = self.events.get_nowait()
                if ev[0] == 'status':
                    self.status.set(ev[1])
                elif ev[0] == 'progress':
                    _, self.processed, self.matches, preview = ev
                    if preview:
                        self.view.configure(state='normal')
                        self.view.insert('end', preview)
                        self.view.configure(state='disabled')
                elif ev[0] == 'done':
                    _, self.result_path, self.processed, self.matches, stopped, error = ev
                    self.update_stats()
                    self.running = False
                    self.go.configure(state='normal')
                    self.stop.configure(state='disabled')
                    self.export.configure(state='normal' if self.result_path else 'disabled')
                    if error:
                        self.status.set('搜索中断 · 已完成部分可导出')
                        if not self.closing:
                            messagebox.showerror('搜索错误', error)
                    elif stopped:
                        self.status.set(f'已停止 · 部分结果 {self.matches:,} 条')
                    else:
                        self.bar['value'] = 100
                        self.pct.set('100.0%')
                        self.metrics[4].set('0.0 s')
                        self.status.set(f'搜索完成 · {self.matches:,} 条匹配 · 预览 {min(self.matches, LIMIT):,} 条')
                    if self.closing:
                        self.clear_result()
                        self.root.destroy()
                        return
        except queue.Empty:
            pass
        if self.running:
            self.update_stats()
        self.root.after(80, self.poll)

    def stop_search(self):
        self.cancel.set()
        self.status.set('正在停止当前搜索…')
        with self.lock:
            if self.proc and self.proc.poll() is None:
                try:
                    self.proc.terminate()
                except OSError:
                    pass

    def copy(self, all_preview=False):
        try:
            data = self.view.get('1.0', 'end-1c') if all_preview else self.view.get('sel.first', 'sel.last')
        except tk.TclError:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(data)

    def save(self):
        if not self.result_path or self.running:
            return
        path = filedialog.asksaveasfilename(defaultextension='.txt', initialfile='搜索结果.txt', filetypes=[('TXT', '*.txt')])
        if not path:
            return
        current_source = self.src.get().strip().strip('"')
        for source in (self.searched_source, resolve_source(current_source) if current_source else None):
            if not source:
                continue
            same = os.path.normcase(os.path.realpath(path)) == os.path.normcase(os.path.realpath(source))
            try:
                same = same or os.path.samefile(path, source)
            except OSError:
                pass
            if same:
                messagebox.showerror('禁止覆盖', '不能覆盖原始数据清单。')
                return
        try:
            shutil.copyfile(self.result_path, path)
            self.status.set(f'已导出 {self.matches:,} 条：{path}')
        except OSError as e:
            messagebox.showerror('导出失败', str(e))

    def close(self):
        if self.running:
            self.closing = True
            self.stop_search()
        else:
            self.clear_result()
            self.root.destroy()


def self_test():
    assert Path(resolve_source('find.txt')) == APP_DIR / 'find.txt'
    if not os.path.isfile(RG):
        raise RuntimeError('Bundled rg.exe not found')
    with tempfile.TemporaryDirectory() as directory:
        sample = Path(directory) / 'sample.txt'
        sample.write_bytes('report/2025/summary.txt\nreport/2024/summary.txt\nnotes/2025/info.txt\n'.encode('utf-8'))
        cmd, other = command(RG, 'report 2025', '全部关键词')
        result = b''
        for data, _ in blocks(sample, 'utf-8', size=16):
            proc = subprocess.run(cmd, input=data, capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            if proc.returncode not in (0, 1):
                raise RuntimeError(proc.stderr.decode('utf-8', 'replace'))
            result += filter_output(proc.stdout, other)
        if result.decode('utf-8').splitlines() != ['report/2025/summary.txt']:
            raise RuntimeError('Search self-test failed')


if __name__ == '__main__':
    if '--self-test' in sys.argv:
        try:
            self_test()
        except Exception:
            sys.exit(1)
        sys.exit(0)
    app = tk.Tk()
    SearchApp(app)
    app.mainloop()