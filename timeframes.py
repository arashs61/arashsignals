"""Canonical candle durations and explicitly supported signal timeframes."""

TIMEFRAME_SECONDS = {
    "1": 60, "5": 300, "15": 900, "30": 1800, "45": 2700, "60": 3600,
    "120": 7200, "240": 14400, "480": 28800, "960": 57600, "D": 86400,
    "2D": 172800, "3D": 259200, "4D": 345600, "8D": 691200,
    "12D": 1036800, "16D": 1382400,
}
CONFIRMATION_FRAMES = {
    "1": ("60", "240"), "5": ("60", "240"), "15": ("60", "240"),
    "30": ("120", "480"), "45": ("240", "960"), "60": ("240", "960"),
    "120": ("480", "2D"), "240": ("960", "3D"),
    "480": ("2D", "8D"), "960": ("3D", "12D"), "D": ("4D", "16D"),
}
SIGNAL_TIMEFRAMES = tuple(CONFIRMATION_FRAMES)


def normalize_timeframe(value):
    frame = str(value).strip().upper()
    if frame.endswith("M") and frame[:-1].isdigit():
        frame = frame[:-1]
    if frame == "1D":
        frame = "D"
    if frame not in TIMEFRAME_SECONDS:
        raise ValueError("unsupported_timeframe")
    return frame


def confirmation_frames(value):
    frame = normalize_timeframe(value)
    if frame not in CONFIRMATION_FRAMES:
        raise ValueError("unsupported_signal_timeframe")
    return CONFIRMATION_FRAMES[frame]


def browser_registry():
    return {"seconds": TIMEFRAME_SECONDS, "confirmations": CONFIRMATION_FRAMES,
            "signal_timeframes": SIGNAL_TIMEFRAMES}
