"""IKPU/MXIK product classifier for Uzbekistan tax codes."""

from ikpu.config import LANGUAGES, DEFAULT_LANG
from ikpu.indexer import get_all_indexes, get_index, find_top_matches, find_by_barcode
from ikpu.updater import check_and_update

__version__ = "0.1.0"


class IKPUMatcher:
    """High-level interface for IKPU product matching."""

    def __init__(self, languages=None):
        self.languages = languages or LANGUAGES
        self._indexes = {}

    @property
    def loaded_languages(self):
        return list(self._indexes.keys())

    @property
    def total_entries(self):
        return sum(len(v["ikpu_df"]) for v in self._indexes.values())

    def load(self, force_rebuild=False):
        self._indexes = get_all_indexes(force_rebuild=force_rebuild)
        return self

    def load_language(self, lang, force_rebuild=False):
        vectorizer, tfidf_matrix, ikpu_df = get_index(lang, force_rebuild=force_rebuild)
        if vectorizer is not None:
            self._indexes[lang] = {
                "vectorizer": vectorizer,
                "tfidf_matrix": tfidf_matrix,
                "ikpu_df": ikpu_df,
            }
        return self

    def search(self, query, language=DEFAULT_LANG, top_k=5):
        if language not in self._indexes:
            raise ValueError(f"Language '{language}' not loaded. Loaded: {self.loaded_languages}")
        idx = self._indexes[language]
        return find_top_matches(query, idx["vectorizer"], idx["tfidf_matrix"], idx["ikpu_df"], top_k=top_k)

    def search_barcode(self, barcode, language=DEFAULT_LANG):
        if language not in self._indexes:
            raise ValueError(f"Language '{language}' not loaded. Loaded: {self.loaded_languages}")
        return find_by_barcode(barcode, self._indexes[language]["ikpu_df"])

    def update(self):
        return check_and_update()


__all__ = [
    "IKPUMatcher",
    "LANGUAGES",
    "DEFAULT_LANG",
    "__version__",
]
