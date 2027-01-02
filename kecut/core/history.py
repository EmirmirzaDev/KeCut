"""Urungkan / ulangi berbasis salinan proyek."""
from __future__ import annotations

import json

from .project import Project


class History(object):
    def __init__(self, project, limit=50):
        self.limit = limit
        self.reset(project)

    def reset(self, project):
        self.items = [json.dumps(project.to_dict(), sort_keys=True)]
        self.pos = 0

    def push(self, project):
        s = json.dumps(project.to_dict(), sort_keys=True)
        if s == self.items[self.pos]:
            return
        self.items = (self.items[:self.pos + 1] + [s])[-self.limit:]
        self.pos = len(self.items) - 1

    def _at(self, pos):
        if not 0 <= pos < len(self.items):
            return None
        self.pos = pos
        return Project.from_dict(json.loads(self.items[pos]))

    def undo(self):
        return self._at(self.pos - 1)

    def redo(self):
        return self._at(self.pos + 1)
