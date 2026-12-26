"""Tests for the workspace tools. They use temporary repositories only: no network, no real config."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import guard  # noqa: E402
import lint  # noqa: E402

FAKE_GH = """#!/bin/sh
echo "$*" >> "$GH_LOG"
case "$*" in
  "pr list"*headRefOid*) cat "$GH_MERGED" 2>/dev/null ;;
  "pr list"*) ;;
  "pr view"*statusCheckRollup*SUCCESS*) echo "${GH_SUCCEEDED-1}" ;;
  "pr view"*statusCheckRollup*) echo "${GH_CHECK_COUNT-1}" ;;
  "pr view"*headRefOid*) git ls-remote origin refs/pull/7/head | cut -f1 ;;
  "pr view"*baseRefName*) echo "${GH_PR_STATE:-OPEN main}" ;;
  "pr view"*state*) echo MERGED ;;
  "pr view"*) echo 7 ;;
  "pr create"*) git push -q origin HEAD:refs/pull/7/head ;;
  "api user"*) echo me ;;
  "pr checks"*--json*) printf '%b\\n' "${GH_JOBS-pass SUCCESS check}"; exit "${GH_JOBS_EXIT:-0}" ;;
  "pr checks"*) exit "${GH_CHECKS:-0}" ;;
  "repo view"*) [ -d "$GH_HOST/$3.git" ] ;;
  "repo create"*)  # repo create <slug> --private --source <dir> --remote origin --push
    [ -z "${GH_CREATE_FAILS:-}" ] || exit 1
    git init -q --bare -b main "$GH_HOST/$3.git" && git -C "$6" remote add origin "$GH_HOST/$3.git" &&
      git -C "$6" push -q -u origin main ;;
esac
"""


class GitError(Exception):
    pass


class Guard(unittest.TestCase):
    def test_blocks(self):
        for c in ["git stash", "git -C repo stash pop", "cd a && git stash -u", "git push --force", "git push -f origin x",
                  "git push origin x --force-with-lease", "git push origin +main", "git reset --hard", "git reset HEAD~1 --hard",
                  "git commit --no-verify -m x", "ci/check.sh | tail -5", "./ws check 2>&1 | tee out", "./ws ship t b | cat"]:
            self.assertIsNotNone(guard.blocked(c), c)

    def test_allows(self):
        for c in ["git stash list", "git status", "git push -u origin feat/f", "git push origin my-fix", "git reset HEAD a",
                  "git commit -m 'ban git stash and --no-verify'", "ci/check.sh || echo failed", "ci/check.sh > out 2>&1",
                  "ci/check.sh; ls | head", "cat > f <<'EOF'\ngit reset --hard\nEOF\nls"]:
            self.assertIsNone(guard.blocked(c), c)

    def test_hook_protocol(self):
        def run(data):
            return subprocess.run([sys.executable, str(HERE / "guard.py")], input=data, text=True, capture_output=True).returncode
        self.assertEqual(run(json.dumps({"tool_input": {"command": "git stash"}})), 2)
        self.assertEqual(run(json.dumps({"tool_input": {"command": "ls"}})), 0)
        self.assertEqual(run("not json"), 0)


class Workspace(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.ws, self.origin = self.tmp / "ws", self.tmp / "origin.git"
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        (bin_dir / "gh").write_text(FAKE_GH)
        (bin_dir / "gh").chmod(0o755)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(HOME=str(self.tmp), PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}", GH_LOG=str(self.tmp / "gh.log"), GH_HOST=str(self.tmp / "github"),
                        GH_MERGED=str(self.tmp / "merged"), GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
        self.ws.mkdir()
        for rel in lint.tracked(ROOT) + ["CLAUDE.md", ".claude/skills"]:
            if rel.startswith("projects/") and rel != "projects/README.md":
                continue
            (self.ws / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, self.ws / rel, follow_symlinks=False)
        # Start from template state even when these tests run inside an initialised project.
        agents = self.ws / "AGENTS.md"
        agents.write_text("# {{PROJECT}}\n\n" + agents.read_text(encoding="utf-8").split("\n", 1)[1], encoding="utf-8")
        for d in ("plans", ".agent/handoff", ".agent/archive"):
            for f in (self.ws / d).glob("*.md"):
                if f.name != "README.md":
                    f.unlink()
        for f in ("DECISIONS.md", "HANDOFF.md"):
            (self.ws / ".agent" / f).write_text("# x\n", encoding="utf-8")
        (self.ws / ".agent/banned-literals.txt").write_text("", encoding="utf-8")
        (self.ws / "repos.list").write_text("", encoding="utf-8")
        # The real gate runs these tests; a stub keeps `ship` from recursing.
        (self.ws / "ci/check.sh").write_text("#!/bin/sh\nexit 0\n")
        self.git("init", "-q", "-b", "main")
        self.git("init", "-q", "--bare", "-b", "main", str(self.origin))
        self.git("remote", "add", "origin", str(self.origin))
        self.run_ws("init", "demo", "me")
        self.commit("init")
        self.git("push", "-q", "-u", "origin", "main")

    def git(self, *args, cwd=None):
        r = subprocess.run(["git", *args], cwd=cwd or self.ws, env=self.env, capture_output=True, text=True)
        if r.returncode:
            raise GitError(f"git {args}\n{r.stdout}\n{r.stderr}")
        return r.stdout.strip()

    def commit(self, msg, cwd=None):
        self.git("add", "-A", cwd=cwd)
        self.git("commit", "-q", "-m", msg, cwd=cwd)

    def run_ws(self, *args, code=0, cwd=None, **env):
        r = subprocess.run([shutil.which("bash"), str((cwd or self.ws) / "ws"), *args], cwd=cwd or self.ws, env={**self.env, **env},
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, code, f"ws {args}\n{r.stdout}\n{r.stderr}")
        return r.stdout + r.stderr

    def errors(self):
        return "\n".join(lint.run(self.ws)[0])

    def write(self, rel, text, base=None):
        f = (base or self.ws) / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")

    def test_init_and_sync(self):
        self.assertEqual(self.errors(), "")
        self.assertNotIn("{{", (self.ws / "README.md").read_text(encoding="utf-8"))
        self.assertIn("already initialised", self.run_ws("init", "again", code=1))
        self.assertIn("[me] (this session)", self.run_ws("sync"))
        self.git("remote", "set-url", "origin", str(self.tmp / "gone"))
        self.assertIn("fetch failed", self.run_ws("sync", code=1))

    def test_help_lists_every_command(self):
        text = self.run_ws("help")
        for c in "init new add sync brief status task check ship merge plan adr handoff upgrade".split():
            self.assertRegex(text, rf"\./ws {c}\b")
        self.assertNotIn("set -", text)

    def new_project(self, name="app"):
        self.run_ws("new", name, f"owner/{name}")
        project = self.ws / "projects" / name
        self.write("ci/check.sh", "#!/bin/sh\nexit 0\n", project)
        self.commit("configure", project)
        self.git("push", "-q", cwd=project)
        return project

    def test_new_creates_a_separate_repository(self):
        self.run_ws("new", "app", "owner/app")
        project = self.ws / "projects/app"
        remote = self.tmp / "github/owner/app.git"
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=project), self.git("rev-parse", "main", cwd=remote))
        self.assertIn(f"app {remote}", (self.ws / "repos.list").read_text(encoding="utf-8"))
        self.assertIn("--private", (self.tmp / "gh.log").read_text())
        files = self.git("ls-files", cwd=project).splitlines()
        for f in (".gitignore", ".github/workflows/check.yml", "AGENTS.md", "CLAUDE.md", "ci/check.sh"):
            self.assertIn(f, files)
        self.assertNotIn("{{", self.git("grep", "-h", "", cwd=project).replace("${{", ""))
        self.assertEqual(self.git("status", "--porcelain"), "M repos.list")  # the workspace never sees project files
        self.run_ws("check", "app", code=1)  # fails until configured
        self.assertIn("already in repos.list", self.run_ws("new", "app", code=1))

    def test_new_refuses_existing_github_repository(self):
        self.git("init", "-q", "--bare", str(self.tmp / "github/owner/app.git"))
        self.assertIn("owner/app already exists", self.run_ws("new", "app", "owner/app", code=1))
        self.assertFalse((self.ws / "projects/app").exists())

    def test_new_can_resume_after_github_failure(self):
        self.run_ws("new", "app", "owner/app", code=1, GH_CREATE_FAILS="1")
        self.assertNotIn("app ", (self.ws / "repos.list").read_text(encoding="utf-8"))
        self.assertIn("is not registered", self.run_ws("sync", code=1))
        self.run_ws("new", "app", "owner/app")
        self.assertIn("app ", (self.ws / "repos.list").read_text(encoding="utf-8"))

    def test_other_machine_gets_every_project(self):
        self.new_project()
        self.run_ws("handoff")
        other = self.tmp / "other"
        self.git("clone", "-q", str(self.origin), str(other))
        self.assertIn("app: cloned", self.run_ws("sync", cwd=other))
        self.assertTrue((other / "projects/app/ci/check.sh").exists())
        self.assertIn("app: main", self.run_ws("sync", cwd=other))

    def test_sync_reports_unpushed_project_commits(self):
        project = self.new_project()
        self.run_ws("handoff")
        self.write("x", "x\n", project)
        self.commit("local only", project)
        self.assertIn("app: main has unpushed commits", self.run_ws("sync", code=1))

    def test_add_existing_repository_with_master_trunk(self):
        old = self.tmp / "old"
        old.mkdir()
        self.git("init", "-q", "-b", "master", cwd=old)
        self.write("a", "a\n", old)
        self.commit("a", old)
        self.git("clone", "-q", "--bare", str(old), str(self.tmp / "old.git"))
        self.run_ws("add", str(self.tmp / "old.git"))
        self.run_ws("handoff")
        self.assertIn("old: master", self.run_ws("sync"))
        self.run_ws("task", "new", "old", "x")
        self.assertTrue((self.ws / ".worktrees/old/x/a").exists())

    def test_project_code_cannot_enter_the_workspace(self):
        self.write("projects/app/main.py", "x\n")
        self.git("add", "-A")
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")
        self.git("add", "-f", "projects/app/main.py")
        self.assertIn("is committed to the workspace", self.errors())

    def test_project_commits_use_workspace_hooks(self):
        project = self.new_project()
        self.write(".agent/banned-literals.txt", "old.example.com => moved to a new domain\n")
        self.write("a.txt", "https://old.example.com\n", project)
        self.git("add", "-A", cwd=project)
        with self.assertRaises(GitError) as e:
            self.git("commit", "-m", "x", cwd=project)
        self.assertIn("moved to a new domain", str(e.exception))
        self.write("a.txt", "ok\n", project)
        self.git("add", "-A", cwd=project)
        with self.assertRaises(GitError):
            self.git("commit", "-m", "x\n\nCo-Authored-By: Claude <a@example.com>", cwd=project)
        self.git("commit", "-m", "x", cwd=project)

    def test_task_done_never_loses_work(self):
        self.new_project()
        self.run_ws("handoff")
        self.run_ws("task", "new", "app", "a")
        wt = self.ws / ".worktrees/app/a"
        self.assertIn("is not merged", self.run_ws("task", "done", "app", "a", code=1))  # brand new, nothing merged
        self.write("docs/a.md", "a\n", wt)
        self.assertIn("uncommitted", self.run_ws("task", "done", "app", "a", code=1))
        self.commit("a", wt)
        self.assertIn("is not merged", self.run_ws("task", "done", "app", "a", code=1))
        self.assertTrue(wt.exists())
        (self.tmp / "merged").write_text(self.git("rev-parse", "HEAD", cwd=wt) + "\n")  # squash-merged PR
        self.assertIn("can be cleaned up: ./ws task done app a", self.run_ws("sync"))
        self.run_ws("task", "done", "app", "a")
        self.assertFalse(wt.exists())
        self.run_ws("task", "new", "workspace", "b")
        self.run_ws("task", "done", "workspace", "b", "--keep-branch")
        self.assertIn("task/b", self.git("branch"))

    def ship(self, rel, code, check="exit 0", merge=True, **env):
        project = self.new_project()
        self.write("ci/check.sh", f"#!/bin/sh\n{check}\n", project)
        if self.git("status", "--porcelain", cwd=project):
            self.commit("check", project)
            self.git("push", "-q", cwd=project)
        (self.tmp / "gh.log").write_text("")
        self.run_ws("task", "new", "app", "s")
        wt = self.ws / ".worktrees/app/s"
        self.write(rel, "x\n", wt)
        self.commit("change", wt)
        self.write("body.md", "body\n", self.tmp)
        out = self.run_ws("ship", "app", "s", "Title", str(self.tmp / "body.md"), *([] if merge else ["--no-merge"]), code=code, **env)
        return out, (self.tmp / "gh.log").read_text(), self.git("rev-parse", "HEAD", cwd=wt)

    def test_ship_merges_the_checked_commit(self):
        _, log, head = self.ship("src/x.txt", 0)
        self.assertIn(f"pr merge 7 --squash --match-head-commit {head}", log)

    def test_ship_can_leave_the_pr_open(self):
        out, log, head = self.ship("src/x.txt", 0, merge=False)
        self.assertIn("./ws merge app 7", out)
        self.assertNotIn("pr merge", log)
        self.run_ws("merge", "app", "7")
        self.assertIn(f"--match-head-commit {head}", (self.tmp / "gh.log").read_text())

    def merge_refused(self, reason, **env):
        (self.tmp / "gh.log").write_text("")
        self.assertIn(reason, self.run_ws("merge", "app", "7", code=1, **env))
        self.assertNotIn("pr merge", (self.tmp / "gh.log").read_text())

    def test_merge_refuses_what_ci_did_not_prove(self):
        self.ship("src/x.txt", 0, merge=False)
        self.merge_refused("CI did not pass", GH_CHECKS="1")
        self.merge_refused("no CI checks appeared", GH_CHECK_COUNT="0", WS_POLL_SECONDS="0")
        self.merge_refused("no CI check succeeded", GH_SUCCEEDED="0")
        # gh pr checks exits 0 for a cancelled job, which is also what a job that ran out of time becomes.
        self.merge_refused("CANCELLED slow job", GH_JOBS="pass SUCCESS check\\ncancel CANCELLED slow job")
        self.merge_refused("QUEUED late job", GH_JOBS="pass SUCCESS check\\npending QUEUED late job")
        self.merge_refused("could not read", GH_JOBS_EXIT="1")
        # An empty answer is what a failed gh leaves behind.
        self.merge_refused("no CI checks appeared", GH_CHECK_COUNT="", WS_POLL_SECONDS="0")
        self.merge_refused("no CI check succeeded", GH_JOBS="", GH_SUCCEEDED="")
        self.merge_refused("not an open PR into main", GH_PR_STATE="MERGED main")
        self.merge_refused("not an open PR into main", GH_PR_STATE="OPEN other")

    def test_a_skipped_job_does_not_stop_the_merge(self):
        _, log, _ = self.ship("src/x.txt", 0, GH_JOBS="pass SUCCESS check\\nskipping SKIPPED check-macos")
        self.assertIn("pr merge 7", log)

    def test_ship_stops_on_a_cancelled_job(self):
        out, log, _ = self.ship("src/x.txt", 1, GH_JOBS="pass SUCCESS check\\ncancel CANCELLED slow job")
        self.assertIn("CANCELLED slow job", out)
        self.assertNotIn("pr merge", log)

    def test_merge_refuses_a_pr_behind_the_trunk(self):
        self.ship("src/x.txt", 0, merge=False)
        project = self.ws / "projects/app"
        self.write("y", "y\n", project)
        self.commit("someone else merged first", project)
        self.git("push", "-q", cwd=project)
        self.merge_refused("does not contain the latest main")
        wt = self.ws / ".worktrees/app/s"
        self.git("fetch", "-q", cwd=wt)
        self.git("merge", "-q", "--no-edit", "origin/main", cwd=wt)
        self.git("push", "-q", "origin", "HEAD:refs/pull/7/head", cwd=wt)
        self.run_ws("merge", "app", "7")

    def test_task_resumes_kept_and_pushed_branches(self):
        self.new_project()
        self.run_ws("handoff")
        self.run_ws("task", "new", "app", "a")
        wt = self.ws / ".worktrees/app/a"
        self.write("work", "x\n", wt)
        self.commit("work", wt)
        self.git("push", "-q", "-u", "origin", "task/a", cwd=wt)
        self.run_ws("task", "done", "app", "a", "--keep-branch")
        self.assertIn("Resumed existing branch task/a", self.run_ws("task", "new", "app", "a"))
        self.assertTrue((wt / "work").exists())
        other = self.tmp / "other"
        self.git("clone", "-q", str(self.origin), str(other))
        self.run_ws("sync", cwd=other)
        self.assertIn("Resumed", self.run_ws("task", "new", "app", "a", cwd=other))
        self.assertTrue((other / ".worktrees/app/a/work").exists())
        # Once merged, the leftover remote branch goes too, so the name cannot resume old work.
        (self.tmp / "merged").write_text(self.git("rev-parse", "HEAD", cwd=wt) + "\n")
        self.run_ws("task", "done", "app", "a")
        self.assertEqual(self.git("ls-remote", "--heads", "origin", "task/a", cwd=self.ws / "projects/app"), "")
        self.assertIn("Created", self.run_ws("task", "new", "app", "a"))

    def test_new_uses_the_workspace_owner_by_default(self):
        self.git("remote", "set-url", "origin", "git@github.com:acme/demo.git")
        self.run_ws("new", "app")
        self.assertTrue((self.tmp / "github/acme/app.git").exists())
        self.git("remote", "set-url", "origin", str(self.origin))
        self.run_ws("new", "lib")
        self.assertTrue((self.tmp / "github/me/lib.git").exists())

    def test_ship_stops_on_red_ci(self):
        self.assertNotIn("pr merge", self.ship("docs/x.md", 1, GH_CHECKS="1")[1])

    def test_ship_stops_on_failed_local_check(self):
        out, log, _ = self.ship("docs/x.md", 1, check="exit 1")
        self.assertIn("local checks failed", out)
        self.assertNotIn("pr create", log)

    def test_handoff(self):
        self.run_ws("plan", "new", "topic", "A & B / C")
        self.assertIn("# A & B / C", (self.ws / "plans/topic-plan.md").read_text(encoding="utf-8"))
        self.run_ws("handoff", "note")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.git("rev-parse", "main", cwd=self.origin))
        self.write("AGENTS.md", (self.ws / "AGENTS.md").read_text(encoding="utf-8") + "x\n")
        self.assertIn("outside the handoff files", self.run_ws("handoff", code=1))

    def test_commit_hooks(self):
        self.write("docs/a.md", "a\n")
        self.git("add", "-A")
        with self.assertRaises(GitError):
            self.git("commit", "-m", "x\n\nCo-Authored-By: Claude <a@example.com>")
        self.git("commit", "-m", "x\n\nCo-Authored-By: A Person <a@example.com>")

    def test_adr_numbers_continue_after_archive(self):
        self.write(".agent/archive/old.md", "## ADR-008: old\n")
        self.assertIn("ADR-009", self.run_ws("adr", "New decision"))
        self.write(".agent/archive/old.md", "")
        self.write(".agent/DECISIONS.md", "## ADR-001: a\n## ADR-001: b\n")
        self.assertIn("is used twice", self.errors())

    def test_plan_rules(self):
        def plan(status, *items):
            rows = "".join(f"| {i} | x | {s} |\n" for i, s in enumerate(items))
            body = f"\n## Checklist\n\n| ID | Item | Status |\n|---|---|---|\n{rows}" if items else ""
            self.write("plans/a-plan.md", f"# a\n\n**Status: {status}**\n{body}")
            return self.errors()
        self.assertEqual(plan("Draft (awaiting confirmation)"), "")
        self.assertEqual(plan("Confirmed (in progress)", "Done", "Blocked (waiting for an account)"), "")
        self.assertEqual(plan("Done", "Done"), "")
        self.assertIn("status line", plan("Almost there"))
        self.assertIn("no checklist", plan("Confirmed (not started)"))
        self.assertIn("unfinished", plan("Done", "Done", "In progress"))
        self.assertIn("update the status line", plan("Confirmed (in progress)", "Done"))
        self.assertIn("invalid", plan("Confirmed (in progress)", "Soon"))

    def test_size_limits(self):
        self.write(".agent/handoff/me.md", "## Progress card\n" + "- x\n" * 9 + "## Other\n")
        self.assertIn("exceeds 8 lines", self.errors())
        self.write(".agent/HANDOFF.md", "x\n" * 81)
        self.assertIn("exceeds 80 lines", self.errors())

    def test_content_rules(self):
        token = "ghp_" + "a" * 36
        self.write("docs/a.md", f"{token}\nhttps://old.example.com\n")
        self.write(".agent/banned-literals.txt", "# c\nold.example.com => moved to a new domain\n")
        self.write("sub/.env.local", "x\n")
        self.git("add", "-f", "sub/.env.local")
        out = self.errors()
        self.assertIn("possible credential", out)
        self.assertNotIn(token, out)
        self.assertIn("moved to a new domain", out)
        self.assertIn("credentials file", out)

    def test_template_files_are_english(self):
        """Template-owned files stay ASCII. That also avoids a macOS bash 3.2 bug with `$var` before multibyte text."""
        managed = [x for x in (ROOT / "tools/workspace/managed.txt").read_text(encoding="utf-8").splitlines() if x and x[0] != "#"]
        in_template = "{{PROJECT}}" in (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        for rel in lint.tracked(ROOT):
            if in_template or any(rel == m or rel.startswith(m + "/") for m in managed):
                self.assertTrue((ROOT / rel).read_bytes().isascii(), f"{rel} has non-ASCII text")

    def test_upgrade_keeps_project_content(self):
        template = self.tmp / "template"
        self.git("clone", "-q", str(self.origin), str(template))
        self.write("docs/workflow.md", "new docs\n", template)
        self.write("ws", (template / "ws").read_text(encoding="utf-8") + "# new\n", template)
        agents = (template / "AGENTS.md").read_text(encoding="utf-8")
        self.write("AGENTS.md", re.sub(r"## 1\. Starting work", "## 1. New rule", agents), template)
        self.commit("new version", template)
        self.write(".agent/TEMPLATE_SOURCE", f"{template}\n")
        self.write("AGENTS.md", (self.ws / "AGENTS.md").read_text(encoding="utf-8").replace("## This workspace", "## This workspace\n\nmy content"))
        self.write(".agents/skills/mine/SKILL.md", "mine\n")
        self.commit("local")
        self.run_ws("upgrade")
        text = (self.ws / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("my content", text)
        self.assertIn("## 1. New rule", text)
        self.assertTrue((self.ws / ".agents/skills/mine/SKILL.md").exists())
        self.assertTrue((self.ws / "ws").read_text(encoding="utf-8").endswith("# new\n"))
        self.assertTrue(os.access(self.ws / "ws", os.X_OK))

    def test_managed_paths_exist(self):
        for line in (ROOT / "tools/workspace/managed.txt").read_text(encoding="utf-8").splitlines():
            if line and not line.startswith("#"):
                self.assertTrue((ROOT / line).exists(), line)


if __name__ == "__main__":
    unittest.main()
