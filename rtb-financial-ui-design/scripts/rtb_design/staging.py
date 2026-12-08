"""Pin a design dependency to a verified temporary checkout."""
import os
import re
import shutil
import stat
import tempfile
import warnings
from contextlib import contextmanager
from pathlib import Path
from . import backup, core


@contextmanager
def stage(dep, sha):
    if not isinstance(sha, str) or not re.fullmatch(r'[0-9a-f]{40}', sha):
        raise ValueError('invalid full commit SHA')
    ident = dep['id']
    if not re.fullmatch(r'[A-Za-z0-9._-]+', ident):
        raise ValueError('invalid dependency id')
    relative = Path(dep['skill_path'])
    if relative.is_absolute() or '..' in relative.parts or not relative.parts:
        raise ValueError('invalid skill path')
    parent = core.STATE / 'staging'
    parent.mkdir(parents=True, exist_ok=True)
    repo = Path(tempfile.mkdtemp(prefix=ident + '-' + sha[:7] + '-', dir=parent))
    git = core.command('RTB_UI_DESIGN_GIT_CMD', 'git')
    try:
        for args in (['clone', '--no-checkout', '--filter=blob:none', 'https://github.com/' + dep['source'], str(repo)],
                     ['-C', str(repo), 'checkout', '--quiet', sha]):
            result = core.run(git + args, timeout=180)
            if not result or result.returncode:
                raise ValueError('staged checkout failed')
        result = core.run(git + ['-C', str(repo), 'rev-parse', 'HEAD'], timeout=180)
        if not result or result.returncode or result.stdout.strip() != sha:
            raise ValueError('staged revision mismatch')
        skill = repo / relative
        if not skill.resolve().is_relative_to(repo.resolve()):
            raise ValueError('invalid skill path')
        if backup.is_link(skill) or (skill.is_dir() and backup.contains_nested_links(skill)):
            raise ValueError('staged skill contains a link')
        from .mutate import verify
        if not skill.is_dir() or not verify(skill, dep['skill']):
            raise ValueError('staged skill verification failed')
        yield repo, skill, core.folder_hash(skill)
    finally:
        def retry_writable(function, path, _error):
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
            function(path)

        try:
            shutil.rmtree(repo, onerror=retry_writable)
        except OSError as error:
            warnings.warn(f'Could not remove staging checkout {repo}: {error}', RuntimeWarning)
