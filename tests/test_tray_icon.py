import subprocess
import sys

from sarah.tray import PROJECT


def test_reporting_after_sarah_has_gone_is_silent():
    code = "import sys; from sarah.tray_icon import _say; sys.stdin.read(); _say('hidden')"
    child = subprocess.Popen(
        [sys.executable, "-c", code], cwd=PROJECT,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    child.stdout.close()  # nobody is reading any more
    child.stdin.close()
    errors = child.stderr.read()
    child.stderr.close()
    assert child.wait(timeout=10) == 0
    assert errors == b""
