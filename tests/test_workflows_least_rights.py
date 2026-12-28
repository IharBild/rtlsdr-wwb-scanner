"""Audit S-4: the jobs that install and build have no right to write, and every action is pinned to a commit."""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = os.path.join(ROOT, '.github', 'workflows')


def _jobs(name):
    with open(os.path.join(WORKFLOWS, name), encoding='utf-8') as fh:
        body = fh.read().split('\njobs:\n', 1)[1]
    parts = re.split(r'^  ([\w-]+):\n', body, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def test_every_action_is_pinned_to_a_commit():
    for path in glob.glob(os.path.join(WORKFLOWS, '*.yml')):
        with open(path, encoding='utf-8') as fh:
            for used in re.findall(r'uses:\s*(\S+)', fh.read()):
                assert re.fullmatch(r'[\w./-]+@[0-9a-f]{40}', used), (os.path.basename(path), used)


def test_only_the_jobs_that_attach_the_files_write():
    jobs = _jobs('portable.yml')
    assert sorted(n for n, text in jobs.items() if 'contents: write' in text) == ['attach-mac', 'attach-windows']
    for name in ('attach-windows', 'attach-mac'):
        for line in ('actions/checkout', 'pip ', 'install-macos.sh'):
            assert line not in jobs[name], (name, line)
        assert 'gh release upload' in jobs[name]
    assert 'SHA-256' in jobs['attach-windows']
    for name in ('build', 'macos'):
        assert 'gh release' not in jobs[name]
