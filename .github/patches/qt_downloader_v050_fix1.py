#!/usr/bin/env python3
import base64
import lzma
import subprocess
import sys
from pathlib import Path

PAYLOAD = "/Td6WFoAAATm1rRGAgAhARYAAAB0L+Wj4AaiAqZdABboBAwi8mP1tHFShgy8qTtinZH5uLq+QbtSnevDSybo/iUoaZDpzokWq03MDyXnKGjmC4y2mMbZIqX25f6cQmRGfkXVgcYPGrXjqQEDt7SkUobreFPF+AWyoGszcRnWTKgI6DoK+JwhxaBPiNrWoiCoYuygS2htnQELA6ObkwTqz/6n0+Yv8IaetZrscznhv3JTve5UBcAAfh7rl83zipzjL2loPd9A8fxNZ83MoMtRx3nqxv/ymuLlCVy+c91NGokeZwElKho1tqchAHpOwGINI+1o+Pdwcq21fnue2bmzMYuS2UKyOjAc9tmcL+H/nNtgbjStAMHA20p7qmIxltO+bWnpHmvCqfK5pZJHm3ya0PqQdpqEBwRE9o7eM5m0faVhQzxBBn6kTchh0UugdQRx64hMR8Br1/zWC12QdW59gYcOnXdjke23OAp7wMbZyfRHu/PZ9vwRnoSVAa2CFotjkJKRADUX3hHyBw7SGxj/S4Vw0BJwDy/tGXHy1s3MNOnCB2umkYB27ai/XUYXXyiLJViogt+RAC4bbGeQctN3T4ZJtlWt9//H6vRaOgHzBVsCfZF31Pa/PALzD8kRb6yh/5iiZLHhHgOrLrp24K0FxEcTWoE7FbY+NGRP6Jfg5amHKPB+kPGut3YBn1CW+WSnyZmEOeuoYX7GY3/McPY8u+Z285KbXqIkFoIcVADArZj/tEgZmoKs44d8x5I1BkrDIFjJOhN5dfZVebsID7u35hvuoXGpZGfUuNaKF8d02JxNQ9uo+MxP0EtE6RqdEIt5Jpap+Xgov9CB038f00lMXPcyZwtp1kCL51iwWdO3CoXi3bycdnLgUrSPzCJ7+1nz6NZW3858QarPkXWiYLfPKVis6eHv+urYDOnTALN7P8dJDJYuWAAAAJniEjIa5X5eAAHCBaMNAACqwZMAscRn+wIAAAAABFla"
diff = lzma.decompress(base64.b64decode(PAYLOAD))
res = subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], input=diff)
if res.returncode != 0:
    sys.exit(f"git apply failed with code {res.returncode}")
p = Path("LauncherQt/ritro_launcher/downloader.py")
compile(p.read_text(encoding="utf-8"), str(p), "exec")
print("applied fix1 to", p)
