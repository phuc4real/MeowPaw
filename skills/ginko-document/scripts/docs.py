#!/usr/bin/env python3
"""Facts about the Markdown documents of a repository, for the ginko-document skill.

  docs.py survey                       every document, how a reader reaches it, and what is broken
  docs.py refs PATH [PATH ...]         every line, in any file, that points at a document
  docs.py move OLD NEW [OLD NEW ...]   git mv, plus every link and written path in documents that this breaks;
                                       lists what is left in code, tests, and config (--dry-run changes nothing)

Needs Python 3.8+ and nothing else. `survey` and `refs` only read.
"""
import argparse
import html
import os
import re
import subprocess
import sys
import time
import unicodedata
from collections import Counter, defaultdict, deque
from posixpath import basename, dirname, join, normpath, relpath, splitext
from urllib.parse import quote, unquote

DOC_EXT = ('.md', '.mdx', '.markdown')
VENDORED = {'node_modules', 'vendor', 'third_party', 'managed_components', 'site-packages', '.venv'}
# Folders and names that usually hold plans and records: true on their date, not today. A first guess, shown as [dated].
DATED_DIRS = {'adr', 'adrs', 'archive', 'archived', 'decisions', 'history', 'plan', 'plans', 'postmortems', 'releases',
              'reports', 'research', 'reviews', 'rfc', 'rfcs', 'spikes', 'tasks'}
DATED_NAME = re.compile(r'(plan|changelog|release[ _-]?notes)', re.I)
NOT_CODE = ('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.ico', '.pdf', '.csv', '.txt', '.log')
# Tools and people look for these by name, so nobody has to link to them.
KNOWN_NAMES = {'readme', 'index', 'claude', 'agents', 'skill', 'changelog', 'contributing', 'license', 'security',
               'code_of_conduct', 'support', 'governance'}
# The menu of a docs site or a book is a way in, too.
MENU = re.compile(r'(?:^|/)(?:mkdocs\.ya?ml|SUMMARY\.md|_sidebar\.md|sidebars\.\w+|docusaurus\.config\.\w+|'
                  r'\.vitepress/config\.\w+|docs\.json|mint\.json)$')
MAX_BYTES = 2_000_000
MAX_COMMITS = 5000

FENCE = re.compile(r'^[\s>]*(?:(?:[-*+]|\d+[.)])\s+)?(`{3,}|~{3,})([^\n]*)$')
SPAN = re.compile(r'(?<!`)(`+)(?!`)(.*?)(?<!`)\1(?!`)')
ATX = re.compile(r'^ {0,3}(#{1,6})[ \t]+(.*?)(?:[ \t]+#+)?[ \t\r]*$', re.M)
SETEXT = re.compile(r'^ {0,3}(?![-*+>|#]|\d+[.)])(\S[^\n]*?)[ \t\r]*\n {0,3}(=+|-{2,})[ \t\r]*$', re.M)
INLINE_LINK = re.compile(r'\]\(\s*(?:<([^<>\n]*)>|((?:[^\s()<>\\]|\\.|\((?:[^\s()\\]|\\.)*\))+))')
LINK_DEFINITION = re.compile(r'^ {0,3}\[(?!\^)[^\]\n]+\]:[ \t]*(?:<([^<>\n]*)>|(\S+))', re.M)
HTML_LINK = re.compile(r'\b(?:href|src)\s*=\s*(?:"([^"\n]*)"|\'([^\'\n]*)\')', re.I)
TOKEN = re.compile(r'[\w.@%+~\\/-]+')


def blank(match):
    return re.sub(r'[^\n]', ' ', match.group(0))


def slug(heading):
    """The anchor GitHub gives a heading: lower case, no punctuation, spaces become hyphens."""
    parts = re.split(r'(`+)(.+?)\1', heading)
    text = ''
    for i, part in enumerate(parts):
        if i % 3 == 0:
            part = re.sub(r'!?\[([^\]]*)\](?:\([^)]*\)|\[[^\]]*\])', r'\1', part)
            part = html.unescape(re.sub(r'<[^>]+>', '', part)).replace('*', '')
            part = re.sub(r'(?<!\w)_+(?=\w)|(?<=\w)_+(?!\w)', '', part)
            text += part
        elif i % 3 == 2:
            text += part
    kept = (c for c in text.strip().lower()
            if c in ' -' or unicodedata.category(c)[0] in 'LM' or unicodedata.category(c) in ('Nd', 'Pc'))
    return ''.join(kept).replace(' ', '-')


class Doc:
    """The links, code spans, anchors, and title of one Markdown file. Offsets fit the original text."""

    def __init__(self, text):
        front = re.match(r'---[ \t]*\r?\n.*?\n---[ \t]*(?:\r?\n|$)', text, re.S)
        lines, fence = [], None
        start = front.end() if front else 0
        for line in re.split(r'(?<=\n)', text[start:]):
            m = FENCE.match(line.rstrip('\r\n'))
            closes = fence and m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not m.group(2).strip()
            opens = not fence and m and not (m.group(1)[0] == '`' and '`' in m.group(2))
            if fence or opens:
                lines.append(re.sub(r'[^\n]', ' ', line))
                fence = None if closes else (fence or m.group(1))
            else:
                lines.append(line)
        masked = re.sub(r'[^\n]', ' ', text[:start]) + ''.join(lines)
        masked = re.sub(r'<!--.*?-->', blank, masked, flags=re.S)
        self.spans = [(m.start(2), m.group(2)) for m in SPAN.finditer(masked)]
        masked = SPAN.sub(lambda m: m.group(1) + 'x' * len(m.group(2)) + m.group(1), masked)

        self.links = []
        for pattern in (INLINE_LINK, LINK_DEFINITION, HTML_LINK):
            for m in pattern.finditer(masked):
                group = 1 if m.group(1) is not None else 2
                self.links.append((m.start(group), m.end(group), text[m.start(group):m.end(group)]))
        self.links.sort()

        heads = [(m.start(2), len(m.group(1)), text[m.start(2):m.end(2)]) for m in ATX.finditer(masked)]
        heads += [(m.start(1), 1 if m.group(2)[0] == '=' else 2, text[m.start(1):m.end(1)]) for m in SETEXT.finditer(masked)]
        heads.sort()
        seen, self.anchors = Counter(), set()
        for _, _, head in heads:
            custom = re.search(r'\{#([\w-]+)\}\s*$', head)
            if custom:
                self.anchors.add(custom.group(1).lower())
                head = head[:custom.start()]
            s = slug(head)
            self.anchors.add(f'{s}-{seen[s]}' if seen[s] else s)
            seen[s] += 1
        self.anchors |= {m.group(1).lower() for m in re.finditer(r'\b(?:id|name)\s*=\s*["\']([^"\'\n]+)', masked)}
        title = re.search(r'^title:\s*["\']?(.+?)["\']?\s*$', front.group(0), re.M) if front else None
        self.title = next((h for _, level, h in heads if level == 1), title.group(1) if title else heads[0][2] if heads else '')


class Repo:
    def __init__(self, start='.'):
        top = self.run(start, 'rev-parse', '--show-toplevel').strip()
        self.is_git = bool(top)
        self.root = top or os.path.abspath(start).replace('\\', '/')
        if self.is_git:
            names = self.git('ls-files', '-z', '--cached', '--others', '--exclude-standard').split('\0')
        else:
            names = []
            for folder, dirs, files in os.walk(self.root):
                dirs[:] = [d for d in dirs if d not in VENDORED and not (d.startswith('.') and d not in ('.github', '.claude'))]
                names += [relpath(join(folder.replace('\\', '/'), f), self.root) for f in files]
        self.files = sorted({n for n in names if n and not VENDORED.intersection(n.split('/')[:-1])
                             and os.path.isfile(self.abs(n))})
        self.fileset = set(self.files)
        self.dirs = set()
        for f in self.files:
            d = dirname(f)
            while d and d not in self.dirs:
                self.dirs.add(d)
                d = dirname(d)
        self.docs = [f for f in self.files if f.lower().endswith(DOC_EXT)]
        self.lower = {p.lower(): p for p in [*self.dirs, *self.files]}
        self.by_name = defaultdict(list)
        for f in self.files:
            self.by_name[basename(f)].append(f)
        self._text, self._doc = {}, {}

    @staticmethod
    def run(folder, *args):
        try:
            done = subprocess.run(['git', '-C', folder, '-c', 'core.quotepath=off', *args], capture_output=True)
        except FileNotFoundError:
            return ''
        return done.stdout.decode('utf-8', 'surrogateescape')

    def git(self, *args):
        return self.run(self.root, *args)

    def abs(self, path):
        return os.path.join(self.root, path)

    def text(self, path):
        if path not in self._text:
            raw = b''
            try:
                if os.path.getsize(self.abs(path)) <= MAX_BYTES:
                    with open(self.abs(path), 'rb') as handle:
                        raw = handle.read()
            except OSError:
                pass
            self._text[path] = '' if b'\0' in raw[:8000] else raw.decode('utf-8', 'surrogateescape')
        return self._text[path]

    def doc(self, path):
        if path not in self._doc:
            self._doc[path] = Doc(self.text(path))
        return self._doc[path]

    def line(self, path, offset):
        return self.text(path).count('\n', 0, offset) + 1

    def line_text(self, path, offset):
        text = self.text(path)
        end = text.find('\n', offset)
        found = text[text.rfind('\n', 0, offset) + 1:end if end >= 0 else len(text)].strip()
        return found if len(found) <= 160 else found[:157] + '...'

    def resolve(self, source, target):
        """What a link in `source` points at: (kind, path).
        Kinds: file, dir, case, ignored, machine, broken, outside (of the repository), skip (a URL or a template)."""
        if re.match(r'file:|[A-Za-z]:[\\/]', target):
            return 'machine', target
        if not target or re.match(r'[A-Za-z][\w+.-]*:|//', target) or re.search(r'\{\{|\{%|\$\{|<%', target):
            return 'skip', None
        raw = unquote(re.split(r'[?#]', target)[0])
        raw = re.sub(r'\\([!-/:-@\[-`{-~])', r'\1', raw)
        if not raw:
            return 'file', source
        path = normpath(raw.lstrip('/') or '.') if raw.startswith('/') else normpath(join(dirname(source), raw))
        if path == '.':
            return 'dir', ''
        if path.startswith('..'):
            return 'outside', path
        if path in self.fileset:
            return 'file', path
        if path in self.dirs:
            return 'dir', path
        for guess in (path + '.md', path + '.mdx'):
            if guess in self.fileset:
                return 'file', guess
        if path.lower() in self.lower:
            return 'case', self.lower[path.lower()]
        if os.path.exists(self.abs(path)):
            return 'ignored', path
        if raw.startswith('/') and not splitext(path)[1]:
            return 'skip', None  # a route of a website, not a file
        return 'broken', path

    def match(self, source, token):
        """What a path written in `source` names: (files or folders, how). `how` is "root" for a path from the root,
        "near" for one relative to `source`, "web" for a page of this repository on GitHub or GitLab, and "tail"
        when only its last part fits."""
        token = re.sub(r'\\+', '/', unquote(token) if '%' in token else token)
        web = re.search(r'/(?:blob|tree|raw|edit)/[^/]+/(.+)$', token)
        if web and web.group(1).rstrip('/') in self.fileset | self.dirs:
            return [web.group(1).rstrip('/')], 'web'
        for how, path in (('root', normpath(token.lstrip('/') or '.')), ('near', normpath(join(dirname(source), token)))):
            if path in self.fileset or '/' in token and path in self.dirs:
                return [path], how
        tail = re.sub(r'^(?:\.{0,2}/)+', '', token)
        same_name = self.by_name.get(basename(tail), [])
        if '/' in tail:
            return [p for p in same_name if p.endswith('/' + tail)], 'tail'
        known = splitext(tail)[0].lower() in KNOWN_NAMES
        return (same_name if len(same_name) == 1 and not known else []), 'tail'

    def written_paths(self, path):
        """Every path-like word in a file: (start, end, word)."""
        for m in TOKEN.finditer(self.text(path)):
            word = m.group(0).rstrip('.')
            if word:
                yield m.start(), m.start() + len(word), word

    def mentions(self, path, wanted):
        """Where a file names one of the `wanted` files, linked or not: (start, end, wanted file)."""
        names = {basename(w) for w in wanted}
        if any(n in self.text(path) for n in names):
            for start, end, word in self.written_paths(path):
                if re.split(r'[\\/]', word)[-1] in names:
                    for hit in self.match(path, word)[0]:
                        if hit in wanted:
                            yield start, end, hit

    def naming(self, names):
        """The text files that contain one of `names`. Git searches much faster than reading every file here."""
        if self.is_git:
            patterns = [a for n in sorted(names) for a in ('-e', n)]
            found = self.git('grep', '-I', '-l', '-z', '-F', '--untracked', *patterns).split('\0')
            return [f for f in found if f in self.fileset]
        return [f for f in self.files if any(n in self.text(f) for n in names)]

    def history(self):
        """Commit times per file, newest first, and the files that once existed."""
        times, gone, when = defaultdict(list), set(), 0
        for line in self.git('log', f'-{MAX_COMMITS}', '--no-renames', '--name-status', '--format=@%ct').split('\n'):
            if line.startswith('@'):
                when = int(line[1:])
            elif '\t' in line:
                status, path = line.split('\t', 1)
                times[path].append(when)
                if status == 'D' and path not in self.fileset:
                    gone.add(path)
        for path in self.unfinished():
            times[path].insert(0, int(time.time()))
        return times, gone

    def unfinished(self):
        """The files with changes that nobody has committed yet."""
        rows = self.git('status', '--porcelain', '-z', '--no-renames', '--untracked-files=all').split('\0')
        return {row[3:] for row in rows} & self.fileset


def is_dated(path):
    return bool(DATED_DIRS.intersection(p.lower() for p in path.split('/')[:-1]) or DATED_NAME.match(basename(path)))


def show(title, rows, limit):
    if rows:
        print(f'\n{title} ({len(rows)})')
        for row in rows[:limit]:
            print(f'  {row}')
        if len(rows) > limit:
            print(f'  ... {len(rows) - limit} more, --all shows them')


def survey(repo, limit):
    docs = set(repo.docs)
    times, gone = repo.history() if repo.is_git else ({}, set())
    gone_names = defaultdict(list)
    for g in gone:
        gone_names[basename(g)].append(g)
    starts = [d for d in repo.docs if d.count('/') <= 1 and (
        re.fullmatch(r'(readme|claude|agents)([._-]\w+)*\.\w+', d, re.I)
        or re.fullmatch(r'(docs?|documentation)/(readme|index)\.\w+', d, re.I))]
    menus = [f for f in repo.files if MENU.search(f)]
    starts += [m for m in menus if m not in starts]
    own_anchors = [f for f in repo.files if re.search(r'(^|/)(mkdocs\.ya?ml|hugo\.\w+|\.vitepress/config\.\w+)$', f)]

    # Who points at whom
    named_by, leads_to = defaultdict(set), defaultdict(set)
    for f in repo.naming(DOC_EXT):
        for _, _, d in repo.mentions(f, docs):
            if d != f:
                named_by[d].add(f)
                leads_to[f].add(d)
    problems, stale, drift = defaultdict(list), defaultdict(list), []
    for d in repo.docs:
        doc, code = repo.doc(d), set()
        folders = set()
        for start, _, target in doc.links:
            kind, path = repo.resolve(d, target)
            where = f'{d}:{repo.line(d, start)} -> {target}'
            if kind == 'file':
                if path in docs:
                    if path != d:
                        named_by[path].add(d)
                        leads_to[d].add(path)
                    anchor = unquote(target.partition('#')[2]).lower()
                    if anchor and not own_anchors and anchor not in repo.doc(path).anchors:
                        problems['no such heading'].append(where)
                else:
                    code.add(path)
            elif kind == 'dir':
                folders.add(path)
            elif kind == 'case':
                problems['wrong upper or lower case (works on Windows and macOS, breaks on Linux and GitHub)'].append(f'{where} (is {path})')
            elif kind == 'ignored':
                problems['not in git, so it only works on this machine'].append(where)
            elif kind == 'machine':
                problems['a path on this machine'].append(where)
            elif kind == 'broken':
                problems['broken link'].append(where)
        for start, span in doc.spans:
            span = re.sub(r'(:\d+(-\d+)?|#L?\d.*)$', '', span.strip())
            folder = re.sub(r'\*[\w.*]*$', '', span)
            if re.search(r'[\s*<>{}$|"\'()\[\]=,;!?…]|\.\.\.|://', folder) or len(folder) < 3:
                continue
            hits = [h for h in repo.match(d, span)[0] if h in repo.fileset] if folder == span else []
            code |= set(hits) - docs
            near = [p for p in (normpath(folder.lstrip('/') or '.'), normpath(join(dirname(d), folder))) if p in repo.dirs]
            if '/' in folder:
                folders |= set(near)
            if hits or near or folder != span:
                continue
            tail = re.sub(r'^(?:\.{0,2}/)+', '', span).rstrip('/')
            part_of_path = not span.startswith('/') and any(g.endswith('/' + tail) for g in gone_names.get(basename(tail), []))
            if tail in gone or part_of_path:
                if '/' in tail or tail not in repo.by_name:
                    stale[d].append(f'{repo.line(d, start)} {span}')
        for folder in folders - {'', 'doc', 'docs', 'documentation'}:
            inside = {x for x in docs if x.startswith(folder + '/')}
            leads_to[d] |= inside - {d}
        since = times[d][0] if times.get(d) else None
        code = {c for c in code if not c.lower().endswith(NOT_CODE)}
        if since and not is_dated(d):
            later = Counter({c: n for c in code for n in [sum(t > since for t in times.get(c, []))] if n})
            if later:
                top = ', '.join(f'{c} ({n})' for c, n in later.most_common(3))
                drift.append((len(later), sum(later.values()), f'{d} ({day(since)}): {len(later)} of {len(code)}, most often {top}'))

    # How many steps from a start point
    steps, queue = {s: 0 for s in starts}, deque(starts)
    while queue:
        here = queue.popleft()
        for there in leads_to[here] & docs:
            if there not in steps:
                steps[there] = steps[here] + 1
                queue.append(there)

    print(f'{len(repo.docs)} Markdown documents in {repo.root}{"" if repo.is_git else " (not a git repository, so no history)"}')
    print(f'Start points: {", ".join(starts) or "none: no README, CLAUDE.md, or docs index"}')
    print('\nDocuments: steps from a start point ("-" = no way in) | named by documents + other files | lines | last change | path | title')
    rows = repo.docs
    if len(rows) > limit * 4:
        print(f'  (the first {limit * 4} of {len(rows)}, --all shows them)')
        rows = rows[:limit * 4]
    for d in rows:
        other = sum(not f.lower().endswith(DOC_EXT) for f in named_by[d])
        when = day(times[d][0]) if times.get(d) else 'unknown'
        dated = ' [dated]' if is_dated(d) else ''
        print(f'  {steps.get(d, "-"):>2} | {len(named_by[d]) - other}+{other} | {len(repo.text(d).splitlines())} | {when} | {d}{dated} | {plain(repo.doc(d).title)}')

    for title in sorted(problems):
        show(title[0].upper() + title[1:], problems[title], limit)
    lost = [d for d in repo.docs if d not in steps and splitext(basename(d))[0].lower() not in KNOWN_NAMES
            and not d.startswith(('.github/', '.claude/'))]
    show('No way in from a start point' + (', unless the menu of the site builds its own list' if menus else ''), lost, limit)
    numbers = defaultdict(list)
    for d in repo.docs:
        m = re.match(r'(\d+)[-_.]', basename(d))
        if m:
            numbers[dirname(d), m.group(1)].append(basename(d))
    show('Same number twice', [f'{k[0]}: {", ".join(v)}' for k, v in sorted(numbers.items()) if len(v) > 1], limit)
    living = {d: s for d, s in stale.items() if not is_dated(d)}
    show('Names files that are gone (line, path)', [f'{d}: {"; ".join(s[:4])}{" ..." if len(s) > 4 else ""}' for d, s in living.items()], limit)
    if len(stale) > len(living):
        print(f'\n(Files that are gone are also named in {len(stale) - len(living)} plans and records, which is fine: they existed then)')
    show('Files named in a document that changed after it (commits since)', [r for *_, r in sorted(drift, reverse=True)], min(limit, 15))
    outside = [d for d in repo.docs if any(not f.lower().endswith(DOC_EXT) for f in named_by[d])]
    if outside:
        print(f'\nNamed by code, tests, or config: {len(outside)} of {len(repo.docs)} documents. Run `refs` on one before you move it.')


def day(when):
    return time.strftime('%Y-%m-%d', time.localtime(when))


def plain(title):
    title = re.sub(r'!?\[([^\]]*)\]\([^)]*\)|<[^>]+>|[*`]', r'\1', title).strip()
    return title if len(title) <= 80 else title[:77] + '...'


def clean(repo, path):
    """A path from the command line, relative to the root of the repository."""
    full = os.path.abspath(path)
    if not os.path.exists(full) and os.path.exists(repo.abs(path)):
        return normpath(path.replace('\\', '/'))
    return normpath(os.path.relpath(os.path.realpath(full), os.path.realpath(repo.root)).replace('\\', '/'))


def pointers(repo, wanted):
    """(file, offset, wanted file, is it a link) for every pointer at one of the wanted files."""
    rows = set()
    for f in repo.naming({basename(w) for w in wanted}):
        spans = [(s, e) for s, e, _ in repo.doc(f).links] if f in repo.docs else []
        for start, end, hit in repo.mentions(f, wanted):
            linked = any(s <= start and end <= e for s, e in spans)
            if f != hit and not linked:
                rows.add((f, start, hit, False))
    for d in repo.docs:
        for start, _, target in repo.doc(d).links:
            kind, path = repo.resolve(d, target)
            if kind == 'file' and path in wanted and path != d:
                rows.add((d, start, path, True))
    return sorted(rows)


def refs(repo, paths):
    wanted = set()
    for path in paths:
        path = clean(repo, path)
        inside = {path} if path in repo.fileset else {f for f in repo.files if f.startswith(path + '/')}
        if not inside:
            sys.exit(f'Not in this repository: {path}')
        wanted |= inside
    rows = pointers(repo, wanted)
    for path in sorted(wanted):
        mine = {(f, repo.line(f, start), linked): start for f, start, hit, linked in rows if hit == path}
        print(f'{path}: named on {len({k[:2] for k in mine})} lines')
        for title, keep in (
                ('Linked from documents', lambda f, linked: linked),
                ('Named in documents', lambda f, linked: not linked and f in repo.docs),
                ('Named in code, tests, or config', lambda f, linked: f not in repo.docs)):
            found = sorted(k for k in mine if keep(k[0], k[2]))
            if found:
                print(f'  {title}')
                for f, line, linked in found:
                    print(f'    {f}:{line}: {repo.line_text(f, mine[f, line, linked])}')


def new_target(repo, doc, target, moved, moved_dirs):
    """A link target after the move, written the way the author wrote it."""
    kind, path = repo.resolve(doc, target)
    raw = re.split(r'[?#]', target)[0]
    if kind == 'case':
        kind = 'file' if path in repo.fileset else 'dir'
    if kind not in ('file', 'dir', 'outside') or not raw:
        return target
    here, there = moved.get(doc, doc), (moved_dirs if kind == 'dir' else moved).get(path, path)
    if there == path and (raw.startswith('/') or dirname(here) == dirname(doc)):
        return target
    if raw.startswith('/'):
        new = '/' + there
    elif kind == 'outside':
        new = '../' * len(list(parents(here))) + there
    else:
        new = relpath(there or '.', dirname(here) or '.')
    if raw.startswith('./') and not new.startswith('.'):
        new = './' + new
    if kind == 'file' and splitext(path)[1].lower() in DOC_EXT and not splitext(raw)[1]:
        new = splitext(new)[0]
    if raw.endswith('/') and not new.endswith('/'):
        new += '/'
    if '%' in raw:
        new = quote(new, safe="/!$&'*+,;=:@~")
    new = new.replace(' ', '%20').replace('(', '%28').replace(')', '%29')
    return new + target[len(raw):]


def new_word(repo, source, word, moved, moved_dirs, emptied):
    """What a path written outside a link becomes: the new text, None if a person has to decide, or `word` if it is still right."""
    paths, how = repo.match(source, word)
    here = moved.get(source, source)
    if len(paths) != 1:
        return None if any(p in moved for p in paths) else word
    path = paths[0]
    if path in repo.dirs:
        if path not in emptied and not (how == 'near' and dirname(here) != dirname(source)):
            return word
        there = moved_dirs.get(path, None if path in emptied else path)
    else:
        there = moved.get(path, path)
        if '/' not in re.sub(r'\\+', '/', word):  # a bare file name stays right until the name changes
            return word if basename(there) == basename(path) else None
        if there == path and not (how == 'near' and dirname(here) != dirname(source)):
            return word
    if there is None or how in ('tail', 'web') or '\\' in word:
        return None
    if how == 'root':
        new = ('/' if word.startswith('/') else './' if word.startswith('./') else '') + there
    else:
        new = relpath(there or '.', dirname(here) or '.')
        new = './' + new if word.startswith('./') and not new.startswith('.') else new
    return new + '/' if word.endswith('/') and not new.endswith('/') else new


def move(repo, pairs, dry):
    moved = {}
    for old, new in pairs:
        into = new.endswith(('/', '\\')) or os.path.isdir(repo.abs(new)) and not old.lower() == new.lower()
        source, goal = clean(repo, old), normpath(new.replace('\\', '/'))
        if os.path.isabs(new) or goal.startswith('..'):
            sys.exit(f'Write the new path from the root of the repository: {new}')
        if source in repo.fileset:
            moved[source] = join(goal, basename(source)) if into else goal
        elif source in repo.dirs:
            goal = join(goal, basename(source)) if into and os.path.isdir(repo.abs(new)) else goal
            moved.update({f: goal + f[len(source):] for f in repo.files if f.startswith(source + '/')})
        else:
            sys.exit(f'Not in this repository: {old}')
    goals = Counter(g.lower() for g in moved.values())
    taken = {f.lower() for f in repo.files if f not in moved}
    clash = [f'{o} -> {g}' for o, g in moved.items() if goals[g.lower()] > 1 or g.lower() in taken]
    if clash:
        sys.exit('Nothing moved. These targets are already taken:\n  ' + '\n  '.join(clash))

    # A folder counts as moved when everything in it went to the same new folder.
    moved_dirs = {}
    for folder in {d for f in moved for d in parents(f)}:
        inside = [f for f in repo.files if f.startswith(folder + '/')]
        goals = {moved[f][:-len(f[len(folder):])] if f in moved and moved[f].endswith(f[len(folder):]) else None for f in inside}
        if len(goals) == 1 and None not in goals:
            moved_dirs[folder] = goals.pop()

    emptied = {d for f in moved for d in parents(f) if not any(x not in moved for x in repo.files if x.startswith(d + '/'))}
    edits, by_hand, links, words = defaultdict(list), [], 0, 0
    docs = set(repo.docs)
    for d in repo.docs:
        for start, end, target in repo.doc(d).links:
            new = new_target(repo, d, target, moved, moved_dirs)
            if new != target:
                edits[d].append((start, end, new))
                links += 1
    names = {basename(f) for f in moved} | {basename(d) + '/' for d in emptied} | {d for d in emptied if '/' in d}
    for f in sorted({*repo.naming(names), *(docs & set(moved))}):
        spans = [(s, e) for s, e, t in repo.doc(f).links if repo.resolve(f, t)[0] != 'skip'] if f in docs else []
        for start, end, word in repo.written_paths(f):
            if any(s < end and start < e for s, e in spans):
                continue
            new = new_word(repo, f, word, moved, moved_dirs, emptied)
            if new == word:
                continue
            if new and f in docs:
                edits[f].append((start, end, new))
                words += 1
            else:
                by_hand.append((moved.get(f, f), repo.line(f, start), repo.line_text(f, start)))
    rewritten = {}
    for d, changes in edits.items():
        text, out, position = repo.text(d), [], 0
        for start, end, new in sorted(changes):
            if start >= position:
                out += [text[position:start], new]
                position = end
        rewritten[d] = ''.join(out) + text[position:]
    unfinished = sorted(repo.unfinished() & {*moved, *rewritten}) if repo.is_git else []

    if not dry:
        tracked = set(repo.git('ls-files', '-z').split('\0')) if repo.is_git else set()
        for old, new in moved.items():
            os.makedirs(os.path.dirname(repo.abs(new)) or '.', exist_ok=True)
            if old in tracked:
                done = subprocess.run(['git', '-C', repo.root, 'mv', old, new], capture_output=True, text=True)
                if done.returncode:
                    sys.exit(f'git mv {old} {new} failed, and the moves before it are done: {done.stderr.strip()}')
            else:
                os.replace(repo.abs(old), repo.abs(new))
        for d, text in rewritten.items():
            with open(repo.abs(moved.get(d, d)), 'wb') as handle:
                handle.write(text.encode('utf-8', 'surrogateescape'))
    print(f'{"Would move" if dry else "Moved"} {len(moved)} files and {"rewrite" if dry else "rewrote"} '
          f'{links} links and {words} written paths in {len(rewritten)} documents')
    for old, new in moved.items():
        print(f'  {old} -> {new}')
    if by_hand:
        rows = sorted(set(by_hand))
        print(f'\nStill naming an old path, look at each and change it by hand ({len(rows)} lines)')
        for f, line, text in rows[:80]:
            print(f'  {f}:{line}: {text}')
        rest = defaultdict(list)
        for f, line, _ in rows[80:]:
            rest[f].append(str(line))
        for f, lines in rest.items():
            print(f'  {f}: lines {", ".join(lines)}')
    if unfinished:
        print('\nHad uncommitted changes before this move. Keep those out of the commit:')
        for f in unfinished:
            print(f'  {moved.get(f, f)}')


def parents(path):
    path = dirname(path)
    while path:
        yield path
        path = dirname(path)


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--root', default='.', help='any folder in the repository (default: the current one)')
    commands = parser.add_subparsers(dest='command', required=True)
    s = commands.add_parser('survey')
    s.add_argument('--all', action='store_true', help='do not shorten long lists')
    commands.add_parser('refs').add_argument('paths', nargs='+')
    m = commands.add_parser('move')
    m.add_argument('paths', nargs='+', metavar='OLD NEW')
    m.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    repo = Repo(args.root)
    if args.command == 'survey':
        survey(repo, 10 ** 9 if args.all else 40)
    elif args.command == 'refs':
        refs(repo, args.paths)
    elif len(args.paths) % 2:
        parser.error('move needs pairs: OLD NEW [OLD NEW ...]')
    else:
        move(repo, list(zip(args.paths[::2], args.paths[1::2])), args.dry_run)


if __name__ == '__main__':
    main()
