"""3NF audit by data: PK present, no partial dependency (non-key column fixed by a proper subset of the key), no transitive
dependency (non-key column fixed by another single non-key column), constant columns, and app_* == v_app_*."""
import itertools, sys
import duckdb

def run(path):
    c = duckdb.connect(path, read_only=True)
    base = [r[0] for r in c.execute("select table_name from information_schema.tables where table_type='BASE TABLE' order by 1").fetchall()]
    pk = {}
    for t, cols in c.execute("select table_name, constraint_column_names from duckdb_constraints() where constraint_type='PRIMARY KEY'").fetchall():
        pk[t] = list(cols)
    out = []
    for t in base:
        if t.startswith('app_'):
            v = 'v_' + t
            cols = ','.join(f'"{x[0]}"' for x in c.execute(f'describe {t}').fetchall())
            d = c.execute(f'select count(*) from ((select {cols} from {t} except all select {cols} from {v}) union all (select {cols} from {v} except all select {cols} from {t}))').fetchone()[0]
            out.append((t, 'denorm', 'OK' if d == 0 else f'{d} rows differ from {v}'))
            continue
        cols = [x[0] for x in c.execute(f'describe {t}').fetchall()]
        n = c.execute(f'select count(*) from {t}').fetchone()[0]
        key = pk.get(t)
        if not key:
            out.append((t, 'no PK', f'{n} rows'));continue
        nonkey = [x for x in cols if x not in key]
        if n < 2:
            continue
        for x in nonkey:
            if c.execute(f'select count(distinct "{x}") from {t}').fetchone()[0] <= 1 and n > 1:
                out.append((t, 'constant', x))
        for r in range(1, len(key)):
            for sub in itertools.combinations(key, r):
                g = ','.join(f'"{s}"' for s in sub)
                if c.execute(f'select count(*) from (select {g} from {t} group by {g} having count(*)>1)').fetchone()[0] == 0:
                    continue  # subset is unique on its own -> key is not minimal, reported below
                for x in nonkey:
                    if c.execute(f'select count(distinct "{x}") from {t}').fetchone()[0] <= 1:continue
                    if c.execute(f'select count(*) from (select {g} from {t} group by {g} having count(distinct "{x}")>1)').fetchone()[0] == 0:
                        out.append((t, 'partial', f'{sub} -> {x}'))
        for r in range(1, len(key)):
            for sub in itertools.combinations(key, r):
                g = ','.join(f'"{s}"' for s in sub)
                if c.execute(f'select count(*) from (select {g} from {t} group by {g} having count(*)>1)').fetchone()[0] == 0:
                    out.append((t, 'key not minimal', f'{sub} unique'))
        for a in nonkey:
            da = c.execute(f'select count(distinct "{a}") from {t}').fetchone()[0]
            if da <= 1 or da == n: continue  # unique column is a candidate key, fine
            for x in nonkey:
                if x == a or c.execute(f'select count(distinct "{x}") from {t}').fetchone()[0] <= 1: continue
                if c.execute(f'select count(*) from (select "{a}" from {t} where "{a}" is not null group by "{a}" having count(distinct "{x}")>1)').fetchone()[0] == 0:
                    out.append((t, 'transitive?', f'{a} -> {x}'))
    return out

if __name__ == '__main__':
    for p in sys.argv[1:]:
        print('==', p.split('/')[-1])
        for r in run(p):
            print('  ', *r)
