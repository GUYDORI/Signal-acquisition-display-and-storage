#!/usr/bin/env python3
"""Receive a signal from Arduino over serial, plot it live, and save to CSV."""

from __future__ import annotations

import argparse
import csv
import math
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterator

import matplotlib.pyplot as plt
import matplotlib.animation as animation
import numpy as np

try:
    import serial
except ImportError:  # pragma: no cover - handled at runtime
    serial = None  # type: ignore[assignment]


@dataclass
class Sample:
    elapsed_s: float
    value: float


class DemoSerial:
    """Synthetic signal source for testing without hardware."""

    def __init__(self, sample_rate_hz: float = 50.0) -> None:
        self.sample_rate_hz = sample_rate_hz
        self._start = time.perf_counter()
        self._index = 0

    def readline(self) -> bytes:
        time.sleep(1.0 / self.sample_rate_hz)
        t = self._index / self.sample_rate_hz
        value = 512 + 400 * math.sin(2 * math.pi * 0.5 * t) + 30 * math.sin(2 * math.pi * 3.0 * t)
        self._index += 1
        return f"{value:.2f}\n".encode("ascii")

    def close(self) -> None:
        return


def open_serial(port: str, baud: int, timeout: float):
    if serial is None:
        raise RuntimeError("pyserial is not installed. Run: pip install pyserial")
    return serial.Serial(port=port, baudrate=baud, timeout=timeout)


def parse_value(line: bytes) -> float | None:
    text = line.decode("ascii", errors="ignore").strip()
    if not text:
        return None
    try:
        return float(text.split(",")[-1])
    except ValueError:
        return None


def read_samples(
    source,
    duration_s: float | None,
    max_samples: int | None,
) -> Iterator[Sample]:
    start = time.perf_counter()
    count = 0

    while True:
        elapsed = time.perf_counter() - start
        if duration_s is not None and elapsed >= duration_s:
            break
        if max_samples is not None and count >= max_samples:
            break

        raw = source.readline()
        if not raw:
            continue

        value = parse_value(raw)
        if value is None:
            continue

        yield Sample(elapsed_s=elapsed, value=value)
        count += 1


def default_csv_path() -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return Path("data") / f"signal_{stamp}.csv"


def save_csv(path: Path, samples: list[Sample]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["time_s", "value"])
        for sample in samples:
            writer.writerow([f"{sample.elapsed_s:.6f}", f"{sample.value:.6f}"])


def run_monitor(
    source,
    csv_path: Path,
    window_s: float,
    title: str,
    duration_s: float | None,
    max_samples: int | None,
) -> None:
    samples: list[Sample] = []
    times: list[float] = []
    values: list[float] = []

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.set_title(title)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Signal")
    ax.grid(True, alpha=0.3)
    (line,) = ax.plot([], [], color="#1f77b4", linewidth=1.5)

    sample_iter = iter(read_samples(source, duration_s=duration_s, max_samples=max_samples))

    def update(_frame: int):
        try:
            for _ in range(5):
                sample = next(sample_iter)
                samples.append(sample)
                times.append(sample.elapsed_s)
                values.append(sample.value)
        except StopIteration:
            if samples:
                save_csv(csv_path, samples)
                print(f"Saved {len(samples)} samples to {csv_path}")
            plt.close(fig)
            return line,

        if times:
            xmin = max(0.0, times[-1] - window_s)
            visible = [(t, v) for t, v in zip(times, values) if t >= xmin]
            if visible:
                tx, vy = zip(*visible)
                line.set_data(tx, vy)
                ax.set_xlim(xmin, max(xmin + 0.1, times[-1]))
                ax.set_ylim(min(vy) - 10, max(vy) + 10)

        return line,

    def on_close(_event) -> None:
        if samples:
            save_csv(csv_path, samples)
            print(f"Saved {len(samples)} samples to {csv_path}")

    fig.canvas.mpl_connect("close_event", on_close)

    interval_ms = 50
    ani = animation.FuncAnimation(fig, update, interval=interval_ms, cache_frame_data=False)
    _ = ani
    plt.tight_layout()
    plt.show()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read Arduino serial signal, plot live, and save to CSV."
    )
    parser.add_argument("--port", default="/dev/ttyUSB0", help="Serial port (ignored in --demo)")
    parser.add_argument("--baud", type=int, default=115200, help="Serial baud rate")
    parser.add_argument("--demo", action="store_true", help="Use synthetic data instead of serial")
    parser.add_argument("--duration", type=float, default=None, help="Capture duration in seconds")
    parser.add_argument("--max-samples", type=int, default=None, help="Stop after N samples")
    parser.add_argument("--window", type=float, default=10.0, help="Plot window in seconds")
    parser.add_argument("--output", type=Path, default=None, help="CSV output path")
    parser.add_argument("--timeout", type=float, default=1.0, help="Serial read timeout")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    csv_path = args.output or default_csv_path()

    if args.demo:
        source = DemoSerial()
        title = "Serial Monitor (demo)"
    else:
        source = open_serial(args.port, args.baud, args.timeout)
        title = f"Serial Monitor ({args.port} @ {args.baud})"

    try:
        run_monitor(
            source=source,
            csv_path=csv_path,
            window_s=args.window,
            title=title,
            duration_s=args.duration,
            max_samples=args.max_samples,
        )
    finally:
        source.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
