"""Commit message and PR description checks: each one fails on the violation and passes without it."""
import importlib.util
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('check_commit_message', ROOT / 'scripts' / 'check_commit_message.py')
ccm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ccm)

GOOD = 'fix(spans): Keep the last attempt of a retake\n\nThe edge landed inside the next word.\n'


class Message(unittest.TestCase):
    def test_good_passes(self):
        self.assertEqual(ccm.message_problems(GOOD), [])
        with_trailer = 'docs: Demo steps\n\nThe HDR step was missing.\n\nCo-Authored-By: A <a@b>'
        self.assertEqual(ccm.message_problems(with_trailer), [])

    def test_title_without_type(self):
        self.assertTrue(any('type(scope)' in e for e in ccm.message_problems('Keep the last attempt\n\nBecause.')))

    def test_unknown_type(self):
        self.assertTrue(any('does not exist' in e for e in ccm.message_problems('feature: Thing\n\nWhy.')))

    def test_long_title_and_period(self):
        errors = ccm.message_problems('fix: ' + 'a' * 80 + '.\n\nWhy.')
        self.assertTrue(any('characters' in e for e in errors))
        self.assertTrue(any('period' in e for e in errors))

    def test_missing_body_or_only_trailer(self):
        self.assertTrue(any('missing body' in e for e in ccm.message_problems('fix: Thing')))
        self.assertTrue(any('missing body' in e for e in ccm.message_problems('fix: Thing\n\nCo-Authored-By: A <a@b>')))

    def test_body_glued_to_title(self):
        self.assertTrue(any('blank line' in e for e in ccm.message_problems('fix: Thing\nWhy.')))

    def test_merge_and_revert_exempt(self):
        self.assertEqual(ccm.message_problems('Merge pull request #2 from padilhAI/x'), [])
        self.assertEqual(ccm.message_problems('Revert "fix: Thing"'), [])

    def test_editor_comments_ignored(self):
        self.assertEqual(ccm.message_problems('# Please enter the commit message\n' + GOOD + '# On branch main\n'), [])


class PullRequestBody(unittest.TestCase):
    GOOD = '## Why\nThe cut shook.\n## What changed\n- spans.py\n## Verification\nunittest -> 31 OK\n'

    def test_good_passes(self):
        self.assertEqual(ccm.pr_problems(self.GOOD), [])

    def test_missing_section(self):
        self.assertTrue(any('Verification' in e for e in ccm.pr_problems('## Why\nx\n## What changed\ny\n')))

    def test_unfilled_template(self):
        template = (ROOT / '.github' / 'pull_request_template.md').read_text(encoding='utf-8')
        self.assertTrue(any('empty' in e for e in ccm.pr_problems(template)))

    def test_verification_without_number(self):
        errors = ccm.pr_problems('## Why\nx\n## What changed\ny\n## Verification\nTested, works.\n')
        self.assertTrue(any('number' in e for e in errors))


@unittest.skipUnless(shutil.which('git') and os.name != 'nt', 'needs git and a POSIX shell')
class RealHook(unittest.TestCase):
    """.githooks/commit-msg blocks a bad commit and lets a good one through, in a throwaway repository."""

    def test_hook_blocks_and_allows(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            env = {**os.environ, 'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@t', 'GIT_COMMITTER_NAME': 't',
                   'GIT_COMMITTER_EMAIL': 't@t', 'GIT_CONFIG_GLOBAL': os.devnull}

            def run(*a):
                return subprocess.run(['git', *a], cwd=repo, env=env, capture_output=True, text=True)

            run('init', '-q')
            (repo / 'scripts').mkdir()
            shutil.copy(ROOT / 'scripts' / 'check_commit_message.py', repo / 'scripts')
            shutil.copytree(ROOT / '.githooks', repo / '.githooks')
            run('config', 'core.hooksPath', '.githooks')
            run('add', '.')
            bad = run('commit', '-q', '-m', 'misc changes')
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn('type(scope)', bad.stdout + bad.stderr)
            good = run('commit', '-q', '-m', 'chore: Commit message hook\n\nSo the history reads as context.')
            self.assertEqual(good.returncode, 0, good.stdout + good.stderr)


if __name__ == '__main__':
    unittest.main()
