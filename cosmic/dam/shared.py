"""Only reuse digests within one check, and only for unchanged files."""
import hashlib
import os
from pathlib import Path


def stamp(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


class Digest:
    def __init__(self):
        self.cache = {}

    def __call__(self, path):
        with Path(path).open('rb') as f:
            key = stamp(os.fstat(f.fileno()))
            value = self.cache.get(key)
            if value is None:
                value = hashlib.file_digest(f, 'sha256').hexdigest()
            if key != stamp(os.fstat(f.fileno())) or key != stamp(os.stat(path)):
                raise RuntimeError(f'校验期间文件发生变化 {path}')
            self.cache[key] = value
            return value
