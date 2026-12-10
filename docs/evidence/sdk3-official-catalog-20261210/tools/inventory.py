"""Compare the fully paginated official model inventory with the frozen baseline."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
from urllib.parse import urlparse
from urllib.request import Request, urlopen

HF = 'https://huggingface.co'
API = '/api/models/commaai/openpilot_driving_models'
BASELINE = Path('repo/docs/evidence/sdk3-research-closeout-20261208/official-catalog-coverage.json')
HERE = Path(__file__).resolve().parent


def get(url):
    with urlopen(Request(url, headers={'Cache-Control': 'no-cache'}), timeout=35) as r:
        return json.load(r), r.headers.get('Link', '')


def write(name, doc):
    with (HERE / name).open('x') as f:
        json.dump(doc, f, indent=2)
        f.write('\n')


def tree(revision):
    prefix = f'{API}/tree/{revision}'
    url = f'{HF}{prefix}?recursive=true&limit=1000'
    entries, seen = [], set()
    paths = set()
    while url:
        target = urlparse(url)
        if target.scheme != 'https' or target.netloc != 'huggingface.co' or target.path != prefix or url in seen:
            raise ValueError('Unexpected recursive tree pagination target')
        seen.add(url)
        rows, link = get(url)
        for row in rows:
            p = row['path']
            artifact = row.get('lfs', {})
            if row.get('type') != 'file' or PurePosixPath(p).name != 'big_driving_supercombo.onnx':
                continue
            if (p in paths or not re.fullmatch(r'[0-9a-f]{64}', artifact.get('oid', ''))
                    or row['size'] != artifact['size'] or row['size'] <= 0):
                raise ValueError(f'Incomplete/duplicate LFS checkpoint: {p}')
            paths.add(p)
            entries.append(dict(path=p, bytes=row['size'], sha256=artifact['oid'], revision=revision))
        pages = re.findall(r'<([^>]+)>;\s*rel="next"', link)
        if len(pages)>1:
            raise ValueError('More than one next page for official inventory')
        url = pages[0] if pages else None
    return sorted(entries, key=lambda r:r['path']),len(seen)


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--revision', default='main')
    args = parser.parse_args()
    if not re.fullmatch(r'(?:main|[0-9a-f]{40})', args.revision):
        parser.error('expected main or a 40-digit commit')
    baseline = json.loads(BASELINE.read_bytes())
    previous, pages_before = tree(baseline['revision'])
    fingerprint = lambda rows: {(r['path'],r['sha256'],r['bytes']) for r in rows}
    if fingerprint(previous) != fingerprint(baseline['models']):
        raise ValueError('Official frozen tree differs from the 13-model published inventory')
    meta, _ = get(f'{HF}{API}/revision/{args.revision}')
    revision = meta['sha']
    if meta['id'] != 'commaai/openpilot_driving_models' or not re.fullmatch(r'[0-9a-f]{40}',revision):
        raise ValueError('Latest official main metadata missing required repo and revision')
    rows, pages = tree(revision)
    known = {r['sha256'] for r in previous}
    added = [row for row in rows if row['sha256'] not in known]
    write('inventory.json',dict(repo=meta['id'],baseline_revision=baseline['revision'], baseline_count=len(previous),
                               baseline_pages=pages_before, baseline_document_sha256=sha256(BASELINE.read_bytes()).hexdigest(),
                               revision=revision, last_modified=meta['lastModified'],
                               pages=pages, count=len(rows), candidates=added, all=rows))
    print(revision,len(previous),len(rows),len(added))
    for row in added:
        print(row['path'],row['bytes'],row['sha256'])
