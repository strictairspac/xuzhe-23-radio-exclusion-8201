from .overlap import spectrum_intersects


def next_start(row, accepted):
    start = row.start_min
    duration = row.end_min - row.start_min
    blockers = sorted(
        (item.start_min, item.end_min) for item in accepted if spectrum_intersects(row, item)
    )
    for left, right in blockers:
        if start + duration <= left:
            break
        if start < right:
            start = right
    return start if start + duration <= 1440 else None
