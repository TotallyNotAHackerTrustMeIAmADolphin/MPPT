"""All tests of one folder, spread over the cores: python firmware/run_tests.py firmware/sim"""
import os
import re
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor

folder = os.path.abspath(sys.argv[1])
sys.path[:0] = [folder, os.path.join(os.path.dirname(os.path.abspath(__file__)), "sim")]


def names(suite):
    for test in suite:
        yield from names(test) if isinstance(test, unittest.TestSuite) else [test.id()]


def run(group):
    done = subprocess.run([sys.executable, "-m", "unittest", "-v", *group], cwd=folder, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    print(done.stderr, flush=True)
    ran = re.search(r"^Ran (\d+) test", done.stderr, re.MULTILINE)
    return done.returncode == 0 and ran and int(ran[1]) == len(group)


tests = list(names(unittest.defaultTestLoader.discover(folder)))
import test_firmware  # noqa: E402

test_firmware.build_control()  # once, before all processes want to
processes = os.cpu_count()
groups = [group for start in range(3 * processes) if (group := tests[start::3 * processes])]
with ThreadPoolExecutor(processes) as pool:
    good = list(pool.map(run, groups))
print(f"{len(tests)} tests, {good.count(True)} of {len(groups)} groups passed")
sys.exit(not tests or not all(good))
