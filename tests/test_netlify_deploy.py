"""An approved change must reach production even when its preview was the last thing Netlify built (26 Dec 2026)."""
import os, subprocess, tempfile, tomllib, unittest
from pathlib import Path

RULE = tomllib.loads((Path(__file__).resolve().parents[1] / "netlify.toml").read_text(encoding="utf-8"))["build"]["ignore"]

class NetlifyDeploy(unittest.TestCase):
    def test_code_is_built_and_data_is_not(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*a): return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=d, check=True, capture_output=True, text=True).stdout.strip()
            def commit(path, text):
                p = Path(d, path); p.parent.mkdir(exist_ok=True); p.write_text(text); git("add", "-A"); git("commit", "-qm", path); return git("rev-parse", "HEAD")
            def cancelled(cached, ref): return subprocess.run(["bash", "-c", RULE], cwd=d, env=dict(os.environ, CACHED_COMMIT_REF=cached, COMMIT_REF=ref), capture_output=True).returncode == 0
            git("init", "-qb", "main"); commit("index.html", "a"); live = commit("data/x.json", "1")
            git("checkout", "-qb", "change"); preview = commit("assets/app.mjs", "b"); git("checkout", "-q", "main")
            git("merge", "-q", "--no-ff", "-m", "merge", "change"); merged = git("rev-parse", "HEAD"); data = commit("data/x.json", "2")
            for cached in (live, preview, merged): self.assertFalse(cancelled(cached, merged), cached)
            self.assertTrue(cancelled(merged, data)); self.assertTrue(cancelled(data, data))
            self.assertFalse(cancelled(live, data))      # an older site is still brought up to date
            self.assertFalse(cancelled("0" * 40, data))  # unknown history: build rather than stay behind

if __name__ == "__main__": unittest.main()
