"""One-time patch: configurable, guarded PostgreSQL URLs for API integration tests.
Run from repository root: python fix_test_db_urls.py
"""
from pathlib import Path
import re

ROOT = Path.cwd()
TEST_DIR = ROOT / 'backend' / 'tests'
if not TEST_DIR.is_dir():
    raise SystemExit('ERROR: Run this from the repository root containing backend/tests.')

original = (
    '"postgresql+psycopg://assessment:assessment"\n'
    '    "@localhost:5434/assessment_test"'
)
replacement = (
    'os.environ.get(\n'
    '        "TEST_DATABASE_URL",\n'
    '        "postgresql+psycopg://assessment:assessment@localhost:5434/assessment_test",\n'
    '    )'
)
safety = '''assert url.database == "assessment_test", "Refusing non-test database"
    assert (url.host, url.port) in {
        ("localhost", 5434),
        ("127.0.0.1", 5434),
        ("db_test", 5432),
    }, "Refusing unexpected PostgreSQL host/port"'''

changes = {}
for path in TEST_DIR.glob('test_api_*.py'):
    src = path.read_text(encoding='utf-8')
    if '@localhost:5434/assessment_test' not in src:
        continue
    out = src
    if original not in out:
        raise SystemExit(f'ABORT: Unknown database URL format in {path}; no files changed.')
    out = out.replace(original, replacement)
    if 'import os\n' not in out:
        lines = out.splitlines(keepends=True)
        # Insert after the opening import block, without disturbing possible future imports.
        insert = next((i for i, line in enumerate(lines) if line.startswith(('from ', 'import '))), None)
        if insert is None:
            raise SystemExit(f'ABORT: Cannot find imports in {path}')
        lines.insert(insert, 'import os\n')
        out = ''.join(lines)
    # For safety-assert fixtures, replace only known host/port checks.
    pair = 'assert url.host == "localhost"\n    assert url.port == 5434\n    assert url.database == "assessment_test"'
    if pair in out:
        out = out.replace(pair, safety)
    elif 'assert url.host == "localhost"' in out:
        raise SystemExit(f'ABORT: Unrecognized safety assertions in {path}; no files changed.')
    elif path.name == 'test_api_make_issue.py':
        # This older test directly creates an engine without a URL safety check.
        if 'from sqlalchemy.engine import make_url' not in out:
            out = out.replace('from sqlalchemy.orm import sessionmaker', 'from sqlalchemy.engine import make_url\nfrom sqlalchemy.orm import sessionmaker')
        needle = '    engine = create_engine(\n        DATABASE_URL,'
        if needle not in out:
            raise SystemExit(f'ABORT: Cannot locate engine creation in {path}; no files changed.')
        out = out.replace(needle, '    url = make_url(DATABASE_URL)\n    ' + safety.replace('\n    ', '\n    ') + '\n\n' + needle)
    else:
        raise SystemExit(f'ABORT: No recognizable test-database safety check in {path}; no files changed.')
    changes[path] = out

if not changes:
    raise SystemExit('No matching hardcoded API test URLs found. Perhaps already patched?')
for path, text in changes.items():
    compile(text, str(path), 'exec')
for path, text in changes.items():
    path.write_text(text, encoding='utf-8')
    print('Updated:', path.relative_to(ROOT))
print(f'Updated {len(changes)} API test files. Check git diff before committing.')
