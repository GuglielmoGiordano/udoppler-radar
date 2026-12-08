"""Minimal S-expression reader/writer for KiCad files (symbol libraries, boards)."""
import re

_TOK = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))')


class Q(str):
    """A quoted string atom (written back with quotes)."""


def parse(text):
    stack, cur = [], []
    pos = 0
    n = len(text)
    while pos < n:
        m = _TOK.match(text, pos)
        if not m:
            if text[pos:].strip() == '':
                break
            raise ValueError('bad token at %d: %r' % (pos, text[pos:pos + 40]))
        pos = m.end()
        if m.group(1):
            stack.append(cur)
            cur = []
        elif m.group(2):
            done = cur
            cur = stack.pop()
            cur.append(done)
        elif m.group(3) is not None:
            cur.append(Q(re.sub(r'\\(.)', lambda k: '\n' if k.group(1) == 'n' else k.group(1),
                                 m.group(3))))
        else:
            cur.append(m.group(4))
    return cur[0] if len(cur) == 1 else cur


def dump(e, ind=0):
    """Write an expression; nested lists go on their own lines."""
    if not isinstance(e, list):
        if isinstance(e, Q):
            return '"%s"' % e.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n')
        return str(e)
    if not any(isinstance(x, list) for x in e):
        return '(' + ' '.join(dump(x) for x in e) + ')'
    head = []
    rest = []
    for x in e:
        if isinstance(x, list) or rest:
            rest.append(x)
        else:
            head.append(x)
    s = '(' + ' '.join(dump(x) for x in head)
    for x in rest:
        s += '\n' + '\t' * (ind + 1) + dump(x, ind + 1)
    return s + '\n' + '\t' * ind + ')'


def find(e, key):
    """Children of e that are lists starting with key."""
    return [x for x in e if isinstance(x, list) and x and x[0] == key]


def first(e, key, default=None):
    r = find(e, key)
    return r[0] if r else default
