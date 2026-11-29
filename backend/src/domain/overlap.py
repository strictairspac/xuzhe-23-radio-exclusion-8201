def spectrum_intersects(a, b):
    return a.antenna == b.antenna and a.low_khz < b.high_khz and b.low_khz < a.high_khz


def clashes(request, accepted):
    return sorted(
        row.code for row in accepted if spectrum_intersects(request, row)
        and request.start_min < row.end_min and row.start_min < request.end_min
    )
