"""Trip-local overrides keyed by path relative to the source directory."""
from dataclasses import replace
from pathlib import Path


class PhotoEdits:
    def __init__(self, photos, folder: Path | None, entries=None):
        self.originals = list(photos)
        self.keys = [p.path.absolute().relative_to(folder).as_posix() if folder else str(p.path)
                     for p in photos]
        self.entries = dict(entries or {})

    def get(self, index):
        return self.entries.get(self.keys[index], {})

    def update(self, index, **changes):
        entry = {**self.get(index), **changes}
        entry = {k: v for k, v in entry.items() if v}
        if entry:
            self.entries[self.keys[index]] = entry
        else:
            self.entries.pop(self.keys[index], None)

    def photo(self, index):
        original = self.originals[index]
        gps = self.get(index).get("gps")
        if gps:
            return replace(original, latitude=gps[0], longitude=gps[1], altitude=None)
        return original

    def search(self, index, query, favorites):
        edit = self.get(index)
        if favorites and not edit.get("favorite"):
            return False
        return not query or query in " ".join(
            [self.originals[index].filename, *edit.get("tags", []), edit.get("note", "")]
        ).casefold()
