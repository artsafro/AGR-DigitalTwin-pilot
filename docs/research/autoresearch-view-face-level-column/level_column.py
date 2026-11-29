"""The frozen H186 candidate. Indices refer to the OF-retained rows."""


def additional_drops(rows, *, min_extent):
    eligible = {i for i, r in enumerate(rows) if min(r['w'], r['h']) >= min_extent}
    compact = {i for i in eligible if rows[i]['w'] <= 1500 and rows[i]['h'] <= 1000}
    drop = set()
    seen = set()
    for i in compact:
        seed = rows[i]
        group = frozenset(j for j in compact if abs(seed['x'] - rows[j]['x']) <= 50
                          and all(abs(seed[k] - rows[j][k]) <= 20 for k in ('w', 'h')))
        if group in seen or len(group) < 4:
            continue
        seen.add(group)
        ys = sorted(rows[j]['y'] for j in group)
        if ys[-1] - ys[0] < 6000 or any(b - a < 1000 for a, b in zip(ys, ys[1:])):
            continue
        xs = [rows[j]['x'] for j in group]
        other = [rows[j]['x'] for j in eligible - group]
        if len(other) >= 4 and (min(other) - max(xs) >= 250 or min(xs) - max(other) >= 250):
            drop.update(group)
    return drop if len(eligible - drop) >= 4 else set()
