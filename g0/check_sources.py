"""Validate pilot originals against the active HOF before building a review deck."""
import json
import sys
from pathlib import Path

from check_b4 import load_archive, signature


def check(deck, results, archive):
    cards = {k[:12]: v for k, v in json.loads(Path(deck).read_bytes())['cards'].items()}
    active = load_archive(archive)
    errors = []
    for line in Path(results).read_text().splitlines():
        row = json.loads(line)
        name = row['name']
        source = cards[row['id']]
        if name not in active:
            errors.append(name + ' missing')
        elif (source['district'] != active[name]['district'] or
              signature(source) != signature(active[name])):
            errors.append(name + ' changed')
    if errors:
        raise ValueError('Check HOF sources before review: ' + ', '.join(errors))


if __name__ == '__main__':
    check(*sys.argv[1:])
