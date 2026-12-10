"""Appends the Constitution of the Federal Republic of Somalia (2026) to the somalia-law repository (append-only: one
new commit on top of main).

    python -X utf8 tools/constitution/append.py --repo DIR [--cache DIR] [--offline] [--dry-run]

Needs Python 3.10+ (standard library only) and pdftotext (poppler-utils) on PATH. DIR is a checkout of main from before
this commit, with constitution/ and constitution-somali/ checked out; the script refuses to run twice.

constitution-somali/ holds the Somali text of the Provisional Constitution of 1 August 2012 (Dastuurka Ku-Meel Gaarka
ah), one file per article (art-NNN.md). The Provisional Constitution was amended in two rounds:

    Sharci Lr. 24 of 31 March 2024 (Chapters 1 to 4), approved by both Houses on 30 March 2024; and
    Sharci Lr. 50 of 8 March 2026 (Articles 13(1), 16 and 28(2) of Chapter 2, Articles 49, 50 and 54 of Chapter 4,
    and Chapters 5 to 15), approved by both Houses in joint sitting on 4 March 2026.

The President then promulgated the whole text as Dastuurka Jamhuuriyadda Federaalka Soomaaliya (the Constitution of
the Federal Republic of Somalia, no longer "Ku-Meel Gaar", provisional) by Sharci Lr. 51 of 8 March 2026. It was
published in the Official Bulletin (Faafinta Rasmiga ah), year 13, no. 2, 14 March 2026, and its Article 190(1) puts
it in force 30 days after publication: 13 April 2026. This script writes that text over constitution-somali/:

1. Downloads two official PDFs into --cache (skipped with --offline) and checks their sha256:
   BULLETIN, the Official Bulletin issue as the Federal Parliament publishes it (a scan of the whole issue: Sharci
   Lr. 51, the resolution of 4 March 2026, the covering letters and the Constitution), and
   TEXT, the same Constitution as the Upper House of the Federal Parliament publishes it with a text layer
   ("Dastuurka rasmiga ah ee 2026").
2. Reads TEXT with `pdftotext -layout` (and the schedule pages also without -layout), drops running heads and page
   numbers, rejoins lines (a line ending in a hyphen or a slash runs on without a space), and splits it at the
   headings the table of contents lists: the preamble (Arar), 196 articles, the chapter and part headings, and the
   seven schedules. A paragraph starts at each numbered or lettered clause and each "-" item.
3. Applies CORRECTIONS: the five places where the TEXT edition differs from the Official Bulletin, which is kept
   (four words and one space). The whole text was checked word by word against two OCR readings of the Bulletin
   scan; these were the only differences.
4. Writes one file per provision in the folder's naming: preamble.md, art-001.md ... art-196.md (articles 144 to
   196 are new files) and schedule-1a.md ... schedule-2d.md. Each article file starts "# Article N. <heading>". In
   the Schedule Two tables, the category headings follow the Bulletin's table (SCHEDULE_GROUPS). Schedules One (A)
   and (B) are images (flag, emblem); the words of the national anthem in Schedule One (C) are not reproduced.
5. Rewrites constitution-somali/README.md and adds a note to constitution/README.md (the 2012 English text, which
   no official English text of the amendments has replaced).
6. Commits with author "Amendments to Chapters 5-15 of the Provisional Constitution (2026)
   <const-amend-2026@parliament.gov.so.invalid>", dated noon Africa/Mogadishu (UTC+3) on the in-force day, and
   committer Lexifina <somalia-law@lexifina.com> dated now (never earlier than main's head).

The version between the two rounds (Chapters 1 to 4 as amended in 2024, in force 31 March 2024) is not added: no
official copy of its text could be retrieved.
"""
import argparse
import hashlib
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BULLETIN = ('https://parliament.gov.so/wp-content/uploads/simple-file-list/Dastuuro/Dastuurka_JFS_-_2026-2.pdf',
            '4f4988d87cfcc559c7db28102f409237e63577d4d3ee0bad2dd02c86b08dcf17')
TEXT = ('https://senate.gov.so/wp-content/uploads/2026/09/DASTUURKA-RASMIGA-AH-EE-2026.pdf',
        'b5886d79d8d95b250da32867f91e9637f322a0856d86e1851e51995e25c6743a')
RETRIEVED = '2026-12-10'
IN_FORCE = '2026-04-13'
AUTHOR = ('Amendments to Chapters 5–15 of the Provisional Constitution (2026)',
          'const-amend-2026@parliament.gov.so.invalid')
COMMITTER = ('Lexifina', 'somalia-law@lexifina.com')
FOLDER = 'constitution-somali'
MARK = 'Dastuurka Jamhuuriyadda Federaalka Soomaaliya (2026)'
HDR = 'Dastuurka Jamhuuriyadda Federaalka Soomaaliya'
N_ARTICLES = 196

# (provision, wording in TEXT, wording in the Official Bulletin)
CORRECTIONS = [
    ('preamble', 'QIRSAN kala duwanaanshaha habnololeedka', 'QIRSAN kaladuwanaanshaha habnololeedka'),
    (12, 'dammaanad-qaaddaana', 'dammaanadqaaddaana'),
    (89, 'waxaa shir-guddoominaya guddoomiye', 'waxaa shirguddoominaya guddoomiye'),
    (154, 'iyo xilkaqaadishisa xilkiisa', 'iyo xilkaqaadistiisa xilkiisa'),
    ('2c', 'dugsiyada hoose / dhexe', 'dugsiyada hoose/ dhexe'),
]

# Schedule Two: category heading -> first item, as the Bulletin's tables group them (pages 107-111 of the text).
SCHEDULE_GROUPS = {
    '2a': [(1, 'Awoodaha Guud'), (14, 'Dhaqaalaha'), (20, 'Maaliyadda'),
           (30, 'Gaadiidka, Isgaarsiinta iyo Kaabayaasha'), (34, 'Amniga iyo Caddaaladda'), (40, 'Waxbarashada')],
    '2b': [(1, 'Awoodaha Guud'), (12, 'Dhaqaalaha'), (15, 'Maaliyadda'), (21, 'Gaadiidka iyo Kaabayaasha'),
           (29, 'Amniga iyo Caddaaladda'), (31, 'Caafimaadka, Waxbrashada iyo Adeegyada Bulshada')],
    '2c': [(1, 'Awoodaha Guud'), (6, 'Maaliyadda'), (15, 'Gaadiidka iyo Kaabayaasha'), (18, 'Amniga iyo Caddaaladda'),
           (19, 'Caafimaadka iyo Adeegyada Bulshada'), (23, 'Waxbarashada')],
    '2d': [(1, 'Awoodaha Guud'), (3, 'Dhaqaalaha'), (11, 'Gaadiidka iyo Kaabayaasha'), (13, 'Amniga iyo Caddaaladda'),
           (15, 'Caafimaadka iyo Adeegyada Bulshada'), (26, 'Waxbarashada')],
}
SCHEDULE_LABELS = {g[1] for v in SCHEDULE_GROUPS.values() for g in v} | {
    'Dhaqaalaha Maaliyadda', 'Caafimaadka, Waxbrashada iyo', 'Adeegyada Bulshada'}
SCHEDULES = [  # file, heading as printed, count of items (0: no text)
    ('1a', 'JADWALKA KOOWAAD (A) CALANKA JAMHUURIYADDA FEDERAALKA SOOMAALIYA', 0),
    ('1b', 'JADWALKA KOOWAAD (B) ASTAANTA JAMHUURIYADDA FEDERAALKA SOOMAALIYA', 0),
    ('1c', 'JADWALKA KOOWAAD (C) HEESTA QARANKA SOOMAALIYA', 0),
    ('2a', 'JADWALKA LABAAD (A) AWOODAHA U GAARKA AH DAWLADDA FEDERAALKA', 40),
    ('2b', 'JADWALKA LABAAD (B) AWOODAHA WADAAGGA AH', 41),
    ('2c', 'JADWALKA LABAAD (C) AWOODAHA U GAARKA AH DAWLAD GOBOLEEDYADA', 25),
    ('2d', 'JADWALKA LABAAD (D) AWOODAHA U GAARKA AH DAWLADAHA HOOSE', 28),
]
SCHEDULE_NOTES = {
    '1a': '*The source shows the flag of the Federal Republic of Somalia here (an image).*',
    '1b': '*The source shows the emblem of the Federal Republic of Somalia here (an image).*',
    '1c': '*The source sets out the words of the national anthem here; they are not reproduced in this repository.*',
}
NEW_PARA = re.compile(r'(\((\d+|[a-z]{1,4})\))\s*(\S+)')


def norm(s: str) -> str:
    return ' '.join(s.split())


def fetch(url: str, sha: str, cache: Path, offline: bool) -> Path:
    path = cache / url.rsplit('/', 1)[1]
    if not offline:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=300) as r:
            path.write_bytes(r.read())
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    if got != sha:
        sys.exit(f'{path.name}: sha256 {got}, expected {sha}')
    return path


def pdftotext(pdf: Path, *args: str) -> list[str]:
    out = subprocess.run(['pdftotext', *args, str(pdf), '-'], capture_output=True, check=True).stdout
    return out.decode('utf-8').split('\f')


def clean(page: str) -> list[str]:
    """The page's text lines without running heads, page numbers and the overprinted head on some pages."""
    out = []
    for line in page.split('\n'):
        s = line.strip()
        if not s or not re.search(r'[A-Za-z]', s):
            continue
        if HDR in s and re.fullmatch(r'[\divxIVX ]*', s.replace(HDR, '')):
            continue
        if re.fullmatch(r'[ivxIVX ]+', s):
            continue
        if re.search(r'[a-z][A-Z]', s):  # the two running heads overprinted, letters interleaved
            s = ' '.join(t for t in s.split() if not re.search(r'[a-z][A-Z]', t))
            s = re.sub(r'^\d+\s+|\s+\d+$', '', s)
            if not re.search(r'[A-Za-z]', s):
                continue
        out.append(s)
    return out


def starts_paragraph(line: str) -> bool:
    if re.match(r'(Qodobka \d+aad:|CUTUBKA [A-Z]|Madaxa [A-Z][a-z]+:|JADWALKA |ARAR\b|ANNAGOO |SIDAAS AWGEED|'
                r'Maarso 4, 2026$|- )', line):
        return True
    m = NEW_PARA.match(line)
    if not m:
        return False
    if m.group(2).isdigit():
        return m.group(3)[0].isupper()
    return m.group(3) not in ('iyo', 'oo', 'ama', 'ee')


def paragraphs(lines: list[str]) -> list[str]:
    paras = []
    for line in lines:
        if not paras or starts_paragraph(line):
            paras.append(line)
        elif re.search(r'[A-Za-z]-$|/$', paras[-1]):
            paras[-1] += line
        else:
            paras[-1] += ' ' + line
    return [norm(p) for p in paras]


def contents(pages: list[str]) -> tuple[list[tuple[str, object]], dict[int, str]]:
    """The table of contents (pages 2-14): headings in order, and each article's heading text."""
    toc = norm(' '.join(' '.join(clean(p)) for p in pages[1:14]))
    order, titles = [], {}
    for e in re.split(r'(?=Qodobka \d+aad:|Madaxa [A-Z][a-z]+:|CUTUBKA [A-Z]|JADWALKA |ARAR)', toc):
        e = re.sub(r'\s*\.*\s*\d+(\s+[ivxIVX]+)*\s*$', '', e.strip())
        m = re.match(r'Qodobka (\d+)aad:\s*(.*)', e)
        if m:
            titles[int(m.group(1))] = m.group(2).strip()
            order.append(('art', int(m.group(1))))
        elif e.startswith(('Madaxa', 'CUTUBKA', 'JADWALKA')):
            order.append(('head', e))
    assert sorted(titles) == list(range(1, N_ARTICLES + 1)), 'table of contents'
    return order, titles


def parse(pdf: Path):
    layout = pdftotext(pdf, '-layout')
    order, titles = contents(layout)
    paras = paragraphs([l for p in layout[14:] for l in clean(p)])
    body = '\n'.join(paras)
    # cut at every heading the table of contents lists, in its order
    pos = body.index('ARAR ')
    marks = [('preamble', None, pos)]
    for kind, v in order:
        key = f'Qodobka {v}aad: ' if kind == 'art' else v
        k = body.find(key, pos)
        if k < 0:
            sys.exit(f'heading not found: {key}')
        marks.append((kind, v, k))
        pos = k + 1
    first_schedule = next(k for kind, v, k in marks if kind == 'head' and v.startswith('JADWALKA'))
    marks.append(('end', None, len(body)))
    preamble, articles, chapter, heads = None, {}, [], {}
    for (kind, v, a), (_, _, b) in zip(marks, marks[1:]):
        if a >= first_schedule:
            continue
        seg = body[a:b].strip()
        if kind == 'preamble':
            preamble = seg.split('\n')
        elif kind == 'head':
            chapter.append(seg.replace('\n', ' '))
        else:
            head = f'Qodobka {v}aad: {titles[v]}'
            assert seg.startswith(head), (v, seg[:80])
            rest = seg[len(head):].strip()
            articles[v] = (titles[v], [p for p in rest.split('\n') if p.strip()])
            heads[v], chapter = chapter, []
    # schedules: the item text from the plain (non-layout) reading, category labels dropped (they follow the table)
    plain = pdftotext(pdf)
    lines = [l for p in plain[185:] for l in clean(p) if l not in SCHEDULE_LABELS]
    stream = norm(' '.join(lines))
    schedules = {}
    for i, (key, heading, count) in enumerate(SCHEDULES):
        a = stream.index(heading)
        b = stream.index(SCHEDULES[i + 1][1]) if i + 1 < len(SCHEDULES) else len(stream)
        text = stream[a + len(heading):b].strip()
        items = []
        for n in range(1, count + 1):
            m = re.search(rf'\({n}\)\s*', text)
            nxt = re.search(rf'\({n + 1}\)\s*[A-Z]', text) if n < count else None
            assert m and (n == count or nxt), (key, n)
            items.append(text[m.end():nxt.start() if nxt else len(text)].strip())
            text = text[nxt.start():] if nxt else ''
        schedules[key] = items
    return preamble, articles, heads, schedules


def correct(preamble, articles, schedules):
    for where, old, new in CORRECTIONS:
        if where in schedules:
            hits = [i for i, p in enumerate(schedules[where]) if old in p]
            assert len(hits) == 1, where
            schedules[where][hits[0]] = schedules[where][hits[0]].replace(old, new)
        elif where == 'preamble':
            hits = [i for i, p in enumerate(preamble) if old in p]
            assert len(hits) == 1, where
            preamble[hits[0]] = preamble[hits[0]].replace(old, new)
        else:
            title, paras = articles[where]
            hits = [i for i, p in enumerate(paras) if old in p]
            assert len(hits) == 1, (where, old)
            paras[hits[0]] = paras[hits[0]].replace(old, new)


def clause(p: str) -> str:
    """'(1)Text' -> '(1) Text'; an item's "- " list on lines of its own."""
    p = re.sub(r'^(\((?:\d+|[a-z]{1,4})\))(?=\S)', r'\1 ', p)
    parts = re.split(r'\s+-\s+(?=[A-Z])', p)
    return parts[0] + ''.join(f'\n- {x}' for x in parts[1:]) if len(parts) > 1 else p


def render(preamble, articles, heads, schedules) -> dict[str, str]:
    files = {}
    files['preamble.md'] = '# ' + preamble[0].split(' ', 1)[0] + '\n\n' + '\n\n'.join(
        [preamble[0].split(' ', 1)[1]] + preamble[1:]) + '\n'
    for n, (title, paras) in articles.items():
        files[f'art-{n:03d}.md'] = f'# Article {n}. {title}\n\n' + '\n\n'.join(clause(p) for p in paras) + '\n'
    for key, heading, count in SCHEDULES:
        out = [f'# {heading}']
        if key in SCHEDULE_NOTES:
            out.append(SCHEDULE_NOTES[key])
        groups = dict(SCHEDULE_GROUPS.get(key, []))
        for n, item in enumerate(schedules[key], 1):
            if n in groups:
                out.append(f'## {groups[n]}')
            out.append(clause(f'({n}) {item}'))
        files[f'schedule-{key}.md'] = '\n\n'.join(out) + '\n'
    return files, heads


def readme(files: dict[str, str], heads: dict[int, list[str]]) -> str:
    rows = ['| File | Provision |', '| --- | --- |', '| [preamble.md](preamble.md) | Arar (preamble) |']
    for n in range(1, N_ARTICLES + 1):
        f = f'art-{n:03d}.md'
        title = files[f].split('\n', 1)[0][2:]
        for h in heads.get(n, []):
            rows.append(f'| | **{h}** |')
        rows.append(f'| [{f}]({f}) | {title} |')
    for key, heading, _ in SCHEDULES:
        rows.append(f'| [schedule-{key}.md](schedule-{key}.md) | {heading} |')
    name = {'preamble': 'Preamble', '2c': 'Schedule Two (C)'}
    corr = '\n'.join(f'  - {name.get(w) or f"Article {w}"}: "{o}" in the Upper House text; '
                     f'"{nw}" in the Official Bulletin, kept here.' for w, o, nw in CORRECTIONS)
    return f"""# {MARK}

The Constitution of the Federal Republic of Somalia, Somali text, as in force from {IN_FORCE}. It replaces the
Provisional Constitution of 1 August 2012 (Dastuurka Ku-Meel Gaarka ah), whose Somali text these files held before.

- Amended by Sharci Lr. 24 of 31 March 2024 (Chapters 1 to 4; approved by both Houses on 30 March 2024) and Sharci
  Lr. 50 of 8 March 2026 (Articles 13(1), 16 and 28(2) of Chapter 2, Articles 49, 50 and 54 of Chapter 4, and
  Chapters 5 to 15; approved by both Houses in joint sitting on 4 March 2026).
- Promulgated as a whole, no longer as a provisional constitution, by Sharci Lr. 51 of 8 March 2026 ("oo yeelanaya
  ku dhaqan joogto ah", with permanent effect), and published in the Official Bulletin (Faafinta Rasmiga ah), year
  13, no. 2, 14 March 2026.
- In force 30 days after that publication (Article 190(1)): {IN_FORCE}. Article 195 still provides for the final
  constitution to be approved by referendum.
- 196 articles in 15 chapters, a preamble and seven schedules: one file per provision. The chapter and part headings
  are listed below, not in the files.

The Federal Government applies this text. Puntland and some other federal member states reject the 2024 and 2026
amendments and hold that the Provisional Constitution of 2012 remains in force.

## Sources

Retrieved {RETRIEVED}. Rebuilt by `tools/constitution/append.py`.

- Official text: the Official Bulletin issue as published by the Federal Parliament,
  <{BULLETIN[0]}> (a scan; sha256 `{BULLETIN[1]}`).
- Text layer: the same Constitution as published by the Upper House of the Federal Parliament,
  <{TEXT[0]}> (sha256 `{TEXT[1]}`). The files are built from it and were checked word by word against the Bulletin.
  They differ from it in five places (four words, one space), where the Bulletin's text is kept:
{corr}

Schedule Two's category headings follow the Bulletin's tables. Schedules One (A) and (B) are images; the words of the
national anthem in Schedule One (C) are not reproduced. Not held: the version in force from 31 March 2024 to
{IN_FORCE} (Chapters 1 to 4 as amended in 2024), for want of an official copy of its text.

{chr(10).join(rows)}
"""


ENGLISH_NOTE = f"""> **Superseded.** This is the English text of the Provisional Constitution as adopted on 1 August 2012. It was
> amended in 2024 (Chapters 1 to 4, Sharci Lr. 24 of 31 March 2024) and 2026 (Chapters 5 to 15 and Articles 13(1),
> 16, 28(2), 49, 50 and 54, Sharci Lr. 50 of 8 March 2026), and promulgated as the Constitution of the Federal
> Republic of Somalia (Sharci Lr. 51 of 8 March 2026; Official Bulletin of 14 March 2026), in force from {IN_FORCE}.
> The text in force is the Somali text in [../{FOLDER}/](../{FOLDER}/README.md); no official English text of the
> amendments had been published when checked on {RETRIEVED}. The Federal Government applies the amended text;
> Puntland and some other federal member states reject the 2024 and 2026 amendments and hold that the 2012 text
> remains in force.
"""

MESSAGE = f"""Dastuurka Jamhuuriyadda Federaalka Soomaaliya (Constitution of the Federal Republic of Somalia, Somali text, 2026): in force {IN_FORCE}

The Constitution of the Federal Republic of Somalia replaces the Somali text of the Provisional Constitution of 2012
in {FOLDER}/. It is the Provisional Constitution as amended by Sharci Lr. 24 of 31 March 2024 (Chapters 1 to 4) and
Sharci Lr. 50 of 8 March 2026 (Articles 13(1), 16, 28(2), 49, 50 and 54, and Chapters 5 to 15), approved by both
Houses of the Federal Parliament on 4 March 2026 and promulgated as a whole, without "Ku-Meel Gaar" (provisional), by
Sharci Lr. 51 of 8 March 2026. Published in the Official Bulletin (Faafinta Rasmiga ah), year 13, no. 2, 14 March
2026; in force 30 days later under its Article 190(1).

Official text from the Official Bulletin as the Federal Parliament publishes it (a scan), with the text layer of the
Upper House edition, checked word by word against the Bulletin; the Bulletin's text is kept in the five places
where they differ (constitution-somali/README.md). 196 articles (144 to 196 new files), the preamble and seven
schedules. The 2024 version is not held: no official copy of its text could be retrieved.

The Federal Government applies this text. Puntland and some other federal member states reject the 2024 and 2026
amendments and hold that the Provisional Constitution of 2012 remains in force. constitution/ keeps the 2012 English
text, now marked as superseded.

Kind: constitution
In-force: {IN_FORCE}
In-force-basis: bulletin-date-plus-days
Act: Dastuurka Jamhuuriyadda Federaalka Soomaaliya (Constitution of the Federal Republic of Somalia, Somali text, 2026)
Provisions: {N_ARTICLES + 8}
Source: {BULLETIN[0]}
Text-source: {TEXT[0]}
"""


def git(repo: Path, *args: str, env=None) -> str:
    return subprocess.run(['git', '-c', 'core.autocrlf=false', *args], cwd=repo, capture_output=True, text=True,
                          encoding='utf-8', check=True, env=env).stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--repo', type=Path, required=True)
    ap.add_argument('--cache', type=Path, default=Path('.cache/constitution'))
    ap.add_argument('--offline', action='store_true')
    ap.add_argument('--dry-run', action='store_true', help='write the files to --cache/out only; no commit')
    a = ap.parse_args()
    repo = a.repo.resolve()
    a.cache.mkdir(parents=True, exist_ok=True)
    if MARK in git(repo, 'show', f'HEAD:{FOLDER}/README.md'):
        sys.exit('already applied')
    fetch(*BULLETIN, a.cache, a.offline)
    pdf = fetch(*TEXT, a.cache, a.offline)
    preamble, articles, heads, schedules = parse(pdf)
    assert len(articles) == N_ARTICLES
    correct(preamble, articles, schedules)
    files, heads = render(preamble, articles, heads, schedules)
    files['README.md'] = readme(files, heads)
    english = git(repo, 'show', 'HEAD:constitution/README.md')
    title, rest = english.split('\n', 1)
    english = f'{title}\n\n{ENGLISH_NOTE}{rest}'
    out = (a.cache / 'out') if a.dry_run else repo
    for name, text in files.items():
        p = out / FOLDER / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='utf-8', newline='\n')
    p = out / 'constitution' / 'README.md'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(english, encoding='utf-8', newline='\n')
    print(f'{len(files)} files written to {out}')
    if a.dry_run:
        return
    git(repo, 'add', '--', FOLDER, 'constitution/README.md')
    now = max(int(time.time()), int(git(repo, 'log', '-1', '--format=%ct', 'HEAD').strip()))
    env = dict(os.environ, GIT_AUTHOR_NAME=AUTHOR[0], GIT_AUTHOR_EMAIL=AUTHOR[1],
               GIT_AUTHOR_DATE=f'{IN_FORCE}T12:00:00+03:00', GIT_COMMITTER_NAME=COMMITTER[0],
               GIT_COMMITTER_EMAIL=COMMITTER[1], GIT_COMMITTER_DATE=f'{now} +0000')
    subprocess.run(['git', '-c', 'core.autocrlf=false', '-c', f'user.name={COMMITTER[0]}', '-c',
                    f'user.email={COMMITTER[1]}', 'commit', '-q', '-F', '-'],
                   cwd=repo, input=MESSAGE, text=True, encoding='utf-8', env=env, check=True)
    print(git(repo, 'log', '-1', '--format=%H %an <%ae> %aI | %cn <%ce> %cI'))


if __name__ == '__main__':
    main()
