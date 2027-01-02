"""Daftar proyek tersimpan (satu file JSON per proyek)."""
from __future__ import annotations

import os
import shutil
import time

from .project import Project


class Library(object):
    def __init__(self, data_dir):
        self.dir = os.path.join(data_dir, "projects")
        os.makedirs(self.dir, exist_ok=True)
        old = os.path.join(data_dir, "last_project.json")     # dari versi 0.1.0
        if os.path.isfile(old):
            shutil.move(old, self.new_path())

    def new_path(self):
        base = os.path.join(self.dir, time.strftime("proyek_%Y%m%d_%H%M%S"))
        path, n = base + ".json", 1
        while os.path.exists(path):
            n += 1
            path = "%s_%d.json" % (base, n)
        return path

    def list(self):
        """[(path, Project, mtime)], terbaru dulu. File rusak dilewati."""
        out = []
        for name in os.listdir(self.dir):
            if name.endswith(".json"):
                path = os.path.join(self.dir, name)
                try:
                    out.append((path, Project.load(path), os.path.getmtime(path)))
                except Exception:
                    pass
        return sorted(out, key=lambda e: e[2], reverse=True)

    def delete(self, path):
        if os.path.isfile(path):
            os.remove(path)
