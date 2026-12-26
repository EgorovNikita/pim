"""Print one JSON record per isolated fixed-width Lean execution."""

import argparse
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import perf_counter_ns
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pim import _lean, sufficiency as suff


def windows_peak(proc, done, stats):
    # PeakWorkingSetSize is a process high-water mark, sampled while alive.
    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_uint32), ("faults", ctypes.c_uint32)] + [
            ("size" + str(i), ctypes.c_size_t) for i in range(8)
        ]

    info = Counters()
    info.cb = ctypes.sizeof(info)
    handle = ctypes.c_void_p(int(proc._handle))
    get_info = ctypes.windll.psapi.GetProcessMemoryInfo
    while not done.is_set():
        if get_info(handle, ctypes.byref(info), info.cb):
            stats["lean_peak_bytes"] = max(info.size0, stats.get("lean_peak_bytes", 0))
        done.wait(0.005)


def memory(who):
    if os.name == "nt":
        return None
    import resource
    kb = resource.getrusage(getattr(resource, "RUSAGE_" + who)).ru_maxrss
    return kb if sys.platform == "darwin" else kb * 1024


def observe(stats):
    class Measured(subprocess.Popen):
        def __init__(self, cmd, **kwargs):
            self.experiment = "--run" in cmd
            if self.experiment:
                raw = (Path(kwargs["cwd"]) / "table").read_bytes()
                stats.update(table_bytes=len(raw), table_sha256=sha256(raw).hexdigest())
            self.start = perf_counter_ns()
            super().__init__(cmd, **kwargs)

        def communicate(self, *args, **kwargs):
            if not self.experiment:
                result = super().communicate(*args, **kwargs)
                stats["version_ns"] = perf_counter_ns() - self.start
                stats["lean"] = result[0].strip()
                return result
            done = Event()
            if os.name == "nt":
                monitor = Thread(target=windows_peak, args=(self, done, stats))
                monitor.start()
            try:
                result = super().communicate(*args, **kwargs)
                stats["lean_process_ns"] = perf_counter_ns() - self.start
            finally:
                done.set()
                if os.name == "nt":
                    monitor.join()
                else:
                    stats["lean_peak_bytes"] = memory("CHILDREN")
            if self.returncode == 0:
                label, n, work, io, kernel, *_ = result[0].splitlines()[-1].split()
                if label != "table" or int(n) != stats["n"]:
                    raise ValueError("Wrong benchmark input")
                stats.update(work_pairs=int(work), lean_input_ns=int(io), kernel_ns=int(kernel))
            return result
    return Measured


def small_oracle(codes, vectors):
    codes, frozen = suff._prepare(codes, vectors)
    with TemporaryDirectory() as work:
        with (Path(work) / "table").open("xb") as table:
            for i, (c, ys) in enumerate(zip(codes, frozen, strict=True)):
                table.write(b" ".join([str(i).encode(), suff._field(c), *map(suff._field, ys)]) + b"\n")
        result, = _lean.run(work, [suff.PROOF / "Sufficiency.lean",
                                   suff.PROOF / "PairOracle.lean"], {"main"})
        label, n, size, _, _, verdict, *indices = result.split()
        if (label, int(n), int(size)) != ("table", len(codes), len(codes)**2):
            raise ValueError("Malformed oracle result")
        if (verdict, len(indices)) not in (("YES", 0), ("NO", 3)):
            raise ValueError("Malformed oracle witness")
    return suff._report(codes, frozen, list(map(int, indices)) or None)


def measure(n, late, oracle):
    codes = [b"constant-code-01"] * n
    vectors = [[True, 1, "same", "x" * 31 + ("B" if late and i == n - 1 else "A")]
               for i in range(n)]
    stats = dict(n=n, width=4, late=late, engine="pairs" if oracle else "sorted",
                 platform=platform.platform(), python=platform.python_version(),
                 memory="sampled peak working set" if os.name == "nt" else "child max RSS")
    with patch.object(subprocess, "Popen", observe(stats)):
        start = perf_counter_ns()
        report = (small_oracle if oracle else suff.check)(codes, vectors)
        stats["total_ns"] = perf_counter_ns() - start
    if not stats.get("lean_peak_bytes"):
        raise RuntimeError("Missing Lean memory measurement")
    if stats["work_pairs"] != (n*n if oracle else n-1):
        raise AssertionError("Unexpected work list")
    if [report[k] for k in ("n", "classes", "bad", "best", "sufficient")] != [
        n, 1, int(late), n-int(late), not late
    ]:
        raise AssertionError("Wrong benchmark result")
    if late and not oracle and report["witness"] != [n-2, n-1, 3]:
        raise AssertionError("Collision was not last in stable order")
    for key in ("classes", "bad", "best", "sufficient", "witness"):
        stats[key] = report[key]
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true", help="only tiny inputs")
    parser.add_argument("--case", nargs=3, type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.case:
        n, late, oracle = args.case
        if n not in (8, 320, 1280, 5120) or (oracle and n > 320):
            parser.error("Unexpected case size")
        print(json.dumps(measure(n, bool(late), bool(oracle)), sort_keys=True))
    else:
        for n in ([8] if args.smoke else [320, 1280, 5120]):
            for late in (0, 1):
                digest = None
                for oracle in ([0, 1] if n <= 320 else [0]):
                    cmd = [sys.executable, "-I", "-B", __file__, "--case", str(n),
                           str(late), str(oracle)]
                    line = subprocess.check_output(cmd, encoding="utf8").strip()
                    current = json.loads(line)["table_sha256"]
                    if digest and digest != current:
                        raise AssertionError("Baseline used a different table")
                    digest = current
                    print(line, flush=True)
