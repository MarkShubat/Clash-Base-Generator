"""Regression checks against a private initial R27.6 snapshot."""
import sys
from audit27 import report
from state27 import read

a = read(sys.argv[1])
b = read(sys.argv[1])
result = report(a,b)
assert result['groups']['internet']['n'] == 32
assert result['groups']['tournament']['n'] == 64
assert all(not row['l2'] for row in result['changes'].values())
assert result['changes']['support']['relative'] is None
row = next(iter(b['districts'].values()))['panel'][0]
row['results']['open']['waveSeeds'][0][0] += 1
try:
    report(a,b)
except ValueError as e:
    assert 'seeds' in str(e)
else:
    raise AssertionError('Seed mismatch went undetected')
