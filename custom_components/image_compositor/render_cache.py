"""Worker-owned, bounded LRU storage; cache keys never appear in HA state."""

from collections import OrderedDict
from hashlib import sha256

DEFAULT_CACHE_BYTES = 32 * 1024 * 1024
DEFAULT_CACHE_ENTRIES = 256
DEFAULT_REUSE_CACHE_BYTES = 16 * 1024 * 1024
REUSE_KINDS = (
    "frame",
    "group_frame",
    "layer_frame",
    "encoded",
    "clip",
    "dirty_base",
    "prefix",
)
KINDS = ("asset", "layer", "group", "transform", "font", "bounds")


def fingerprint(value):
    """Bound retained key size even for large text, templates and asset paths."""
    return sha256(repr(value).encode()).digest()


class RenderCache:
    """Charge every retained value, with entry and font-count limits as well."""

    def __init__(
        self,
        max_bytes=DEFAULT_CACHE_BYTES,
        max_entries=DEFAULT_CACHE_ENTRIES,
        *,
        kinds=KINDS,
    ):
        self.max_bytes = max(0, int(max_bytes))
        self.max_entries = max(0, int(max_entries))
        self.kinds = tuple(kinds)
        self.entries = OrderedDict()
        self.bytes = 0
        self.reset_counters()

    def reset_counters(self):
        self.hits = dict.fromkeys(self.kinds, 0)
        self.misses = dict.fromkeys(self.kinds, 0)
        self.evictions = 0

    def clear(self):
        self.entries.clear()
        self.bytes = 0

    def get(self, kind, key):
        entry = self.entries.get((kind, key))
        if entry is None:
            self.misses[kind] += 1
            return None
        self.entries.move_to_end((kind, key))
        self.hits[kind] += 1
        return entry[0]

    def _remove(self, key):
        _, cost = self.entries.pop(key)
        self.bytes -= cost
        self.evictions += 1

    def put(self, kind, key, value, cost):
        """Large values render normally but are not retained; never close borrowers."""
        if cost > self.max_bytes or self.max_entries == 0 or self.max_bytes == 0:
            return
        entry_key = (kind, key)
        if entry_key in self.entries:
            _, previous = self.entries.pop(entry_key)
            self.bytes -= previous
        if kind in {"font", "bounds"}:
            siblings = [k for k in self.entries if k[0] == kind]
            if len(siblings) >= (16 if kind == "font" else 64):
                self._remove(siblings[0])
        while self.entries and (
            self.bytes + cost > self.max_bytes or len(self.entries) >= self.max_entries
        ):
            self._remove(next(iter(self.entries)))
        self.entries[entry_key] = (value, cost)
        self.bytes += cost

    def discard_kind(self, kind):
        """Drop explicit replacement slots without treating it as LRU pressure."""
        for key in list(self.entries):
            if key[0] == kind:
                _, cost = self.entries.pop(key)
                self.bytes -= cost

    def metrics(self):
        return {
            "cache_hits": dict(self.hits),
            "cache_misses": dict(self.misses),
            "cache_evictions": self.evictions,
            "cache_bytes": self.bytes,
            "cache_entries": len(self.entries),
            "cache_limit_bytes": self.max_bytes,
            "cache_entry_limit": self.max_entries,
        }


def pixel_fingerprint(image):
    """Hash final output pixels with bounded row-copy scratch space."""
    digest = sha256(repr((image.mode, image.size)).encode())
    for row in range(0, image.height, 128):
        digest.update(
            image.crop((0, row, image.width, min(row + 128, image.height))).tobytes()
        )
    return digest.digest()
