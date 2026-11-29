def window(code, antenna, start, end, low, high):
    return dict(code=code, antenna=antenna, start_min=start, end_min=end, low_khz=low, high_khz=high)


SAMPLE = {
    "fixed": [window("CAL", 1, 490, 515, 1400, 1450)],
    "requests": [
        window("WEAK", 1, 511, 532, 1420, 1430) | {"priority": 40},
        window("SKY", 1, 515, 540, 1400, 1440) | {"priority": 90},
        window("SIDE", 1, 495, 520, 1450, 1490) | {"priority": 30},
        window("EAST", 2, 500, 540, 1420, 1430) | {"priority": 20},
    ],
}
