#!/usr/bin/env python3
"""Check commit messages and pull request descriptions. Every error says how to fix it.

Commit format:
    type(scope): Short summary of the change
    <blank line>
    Body saying WHY it changed (the diff already shows what).
    <blank line>
    Co-Authored-By: ...           (when an agent wrote it)

Usage:
    check_commit_message.py FILE              # commit-msg hook (.githooks/commit-msg)
    check_commit_message.py --range A..B      # CI: every commit of a pull request (merges skipped)
    check_commit_message.py --pr-body         # CI: pull request description, read from PR_BODY
"""
import os
import re
import subprocess
import sys

TYPES = ('feat', 'fix', 'refactor', 'perf', 'test', 'docs', 'chore', 'ci', 'build', 'deps', 'revert', 'style')
TITLE = re.compile(r'^(?P<type>[a-z]+)(\((?P<scope>[a-z0-9][a-z0-9._/-]*)\))?(?P<breaking>!)?: (?P<summary>\S.*)$')
MAX_TITLE = 72
EXEMPT = re.compile(r'^(Merge |Revert "|fixup! |squash! |amend! )')
TRAILER = re.compile(r'^[A-Za-z][A-Za-z-]*: .+')
EXAMPLE = ('Example:\n'
           '    fix(spans): Keep the last attempt when a retake ends on a pause\n'
           '\n'
           '    The cut edge landed inside the next word when the pause was shorter\n'
           '    than one frame. Now the edge snaps to the frame before the word.')
PR_SECTIONS = ('## Why', '## What changed', '## Verification')


def message_problems(msg):
    """List of problems (empty means fine). Ignores the comment lines git adds in the editor."""
    lines = [line.rstrip() for line in msg.splitlines() if not line.startswith('#')]
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines:
        return ['empty message.']
    title = lines[0]
    if EXEMPT.match(title):
        return []
    errors = []
    m = TITLE.match(title)
    if not m:
        errors.append(f'the title must start with "type(scope): " or "type: ". Types: {", ".join(TYPES)}. '
                      f'Got: "{title}".')
    elif m.group('type') not in TYPES:
        errors.append(f'type "{m.group("type")}" does not exist. Use one of: {", ".join(TYPES)}.')
    if len(title) > MAX_TITLE:
        errors.append(f'title has {len(title)} characters; the limit is {MAX_TITLE}. Move the detail to the body.')
    if title.endswith('.'):
        errors.append('drop the period at the end of the title.')
    rest = lines[1:]
    if rest and rest[0].strip():
        errors.append('leave a blank line between the title and the body.')
    body = [line for line in rest if line.strip() and not TRAILER.match(line.strip())]
    if not body:
        errors.append('missing body: one or two lines saying WHY it changed (the diff already shows what).')
    return errors


def pr_problems(body):
    body = body or ''
    errors = []
    for section in PR_SECTIONS:
        if section not in body:
            errors.append(f'missing section "{section}" (template in .github/pull_request_template.md).')
            continue
        after = body.split(section, 1)[1]
        following = re.search(r'^## ', after, re.M)
        text = after[:following.start()] if following else after
        if not re.sub(r'<!--.*?-->', '', text, flags=re.S).strip():
            errors.append(f'section "{section}" is empty.')
    if not errors:
        verification = re.sub(r'<!--.*?-->', '', body.split('## Verification', 1)[1], flags=re.S)
        if not re.search(r'\d', verification):
            errors.append('Verification has no number: quote the command you ran and its result '
                          '(e.g. "python -m unittest -> 31 OK") or the time/frame you checked.')
    return errors


def commits_in_range(rev_range):
    out = subprocess.run(['git', 'log', '--no-merges', '--format=%H%x00%B%x01', rev_range],
                         capture_output=True, text=True, check=True).stdout
    for block in out.split('\x01'):
        if '\x00' in block:
            sha, msg = block.strip('\n').split('\x00', 1)
            yield sha.strip(), msg


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ['--pr-body']:
        errors = pr_problems(os.environ.get('PR_BODY', ''))
        for e in errors:
            print('PR: ' + e)
        return 1 if errors else 0
    if args[:1] == ['--range'] and len(args) == 2:
        failed = False
        for sha, msg in commits_in_range(args[1]):
            errors = message_problems(msg)
            if errors:
                failed = True
                first = msg.splitlines()[0] if msg.strip() else ''
                print(f'Commit {sha[:8]} ("{first}"):')
                for e in errors:
                    print('  - ' + e)
        if failed:
            print('\nFix with "git rebase -i" (reword) or amend the commit.\n' + EXAMPLE)
        return 1 if failed else 0
    if len(args) == 1:
        with open(args[0], encoding='utf-8') as fh:
            errors = message_problems(fh.read())
        if errors:
            print('Commit message does not follow the format:')
            for e in errors:
                print('  - ' + e)
            print(EXAMPLE)
        return 1 if errors else 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main())
