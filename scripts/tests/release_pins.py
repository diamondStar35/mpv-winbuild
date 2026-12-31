"""Exercise release retention without contacting GitHub or modifying real tags."""
import datetime
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
HARNESS = r'''
git() {
    if [[ "$1" == tag && "$#" == 1 ]]; then
        cat "$TEST_TAGS"
    elif [[ "$1" == tag && "$2" == -d ]]; then
        echo "$3" >> "$TEST_DELETED"
    fi
}
gh() { :; }
export -f git gh
source "$1"
'''


class ReleasePinsTests(unittest.TestCase):
    def test_old_pins_survive_and_matching_tag_prefixes_are_independent(self):
        bash = shutil.which("bash")
        if not bash:
            candidate = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git/bin/bash.exe"
            if candidate.is_file():
                bash = str(candidate)
        if not bash:
            self.skipTest("Bash is required")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            script = root / "prunetags.sh"
            script.write_text((ROOT / "prunetags.sh").read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
            start = datetime.date(2027, 3, 1)
            recent = [f"{start - datetime.timedelta(days=index)}-revision" for index in range(30)]
            pinned = "2026-01-01-abcdef"
            older = [pinned, pinned + "-another", "2026-01-02-unpinned"]
            tags = root / "tags"
            tags.write_text("\n".join([*recent, *older]) + "\n", encoding="utf-8", newline="\n")
            (root / "release-pins.txt").write_text(f"# Application pins\n\n{pinned}\n", encoding="utf-8", newline="\n")
            deleted = root / "deleted"
            env = {**os.environ, "TEST_TAGS": tags.as_posix(), "TEST_DELETED": deleted.as_posix()}
            subprocess.run([bash, "-c", HARNESS, "test", script.as_posix()],
                           env=env, capture_output=True, text=True, check=True)
            self.assertEqual(set(deleted.read_text(encoding="utf-8").splitlines()), set(older[1:]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
