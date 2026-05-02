import hashlib
import os
import pickle
import time

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ikpu.config import DATA_DIR, CACHE_DIR, LANGUAGES, DEFAULT_LANG
from ikpu.utils import preprocess_text, load_ikpu_data, build_ikpu_text


def ikpu_file_path(lang):
    return os.path.join(DATA_DIR, f"ikpu_codes_{lang}.xlsx")


def cache_file_path(lang):
    return os.path.join(CACHE_DIR, f"tfidf_index_{lang}.pkl")


def file_checksum(path):
    if not os.path.exists(path):
        return None
    h = hashlib.md5()
    h.update(str(os.path.getmtime(path)).encode())
    h.update(str(os.path.getsize(path)).encode())
    return h.hexdigest()


def is_cache_valid(lang):
    cache_path = cache_file_path(lang)
    ikpu_path = ikpu_file_path(lang)
    if not os.path.exists(cache_path):
        return False
    try:
        with open(cache_path, "rb") as f:
            cache = pickle.load(f)
        return cache.get("checksum") == file_checksum(ikpu_path)
    except Exception:
        return False


def save_cache(lang, vectorizer, tfidf_matrix, ikpu_df):
    os.makedirs(CACHE_DIR, exist_ok=True)
    keep_cols = ["ИКПУ", "Название ИКПУ", "Штрих код"]
    ikpu_slim = ikpu_df[[c for c in keep_cols if c in ikpu_df.columns]].reset_index(drop=True)
    if "Штрих код" in ikpu_slim.columns:
        ikpu_slim["Штрих код"] = (
            ikpu_slim["Штрих код"]
            .astype(str)
            .str.replace(r"\.0$", "", regex=True)
            .str.strip()
            .replace("nan", "")
        )
    cache = {
        "vectorizer": vectorizer,
        "tfidf_matrix": tfidf_matrix,
        "ikpu_df": ikpu_slim,
        "checksum": file_checksum(ikpu_file_path(lang)),
    }
    path = cache_file_path(lang)
    with open(path, "wb") as f:
        pickle.dump(cache, f, protocol=pickle.HIGHEST_PROTOCOL)
    size_mb = os.path.getsize(path) / 1024 / 1024
    print(f"Cache [{lang}] saved: {path} ({size_mb:.1f} MB)")


def load_cache(lang):
    with open(cache_file_path(lang), "rb") as f:
        cache = pickle.load(f)
    return cache["vectorizer"], cache["tfidf_matrix"], cache["ikpu_df"]


def prepare_catalog(ikpu):
    ikpu["brand"] = ikpu.get("brand", ikpu.iloc[:, 4])
    ikpu["Группа"] = ikpu["Класс"]
    ikpu["text"] = build_ikpu_text(ikpu)
    return ikpu


def find_by_barcode(barcode, ikpu_df):
    barcode = str(barcode).strip().replace(".0", "")
    if "Штрих код" not in ikpu_df.columns:
        return None
    matches = ikpu_df[ikpu_df["Штрих код"] == barcode]
    if matches.empty:
        return None
    return [
        {
            "ikpu": r["ИКПУ"],
            "name": r["Название ИКПУ"],
            "similarity": 1.0,
        }
        for _, r in matches.iterrows()
    ]


def find_top_matches(query_text, vectorizer, tfidf_matrix, ikpu_df, top_k=1):
    processed = preprocess_text(query_text)
    query_vec = vectorizer.transform([processed])
    sims = cosine_similarity(query_vec, tfidf_matrix)[0]
    top_indices = np.argsort(sims)[::-1][:top_k]
    results = []
    for idx in top_indices:
        row = ikpu_df.iloc[idx]
        results.append(
            {
                "ikpu": row["ИКПУ"],
                "name": row["Название ИКПУ"],
                "similarity": round(float(sims[idx]), 4),
            }
        )
    return results


def load_catalog(lang):
    path = ikpu_file_path(lang)
    if not os.path.exists(path):
        print(f"File {path} not found")
        return None
    print(f"Loading IKPU catalog [{lang}]...")
    ikpu = load_ikpu_data(path)
    ikpu.columns = ikpu.columns.str.strip()
    ikpu = prepare_catalog(ikpu)
    print(f"Loaded [{lang}]: {len(ikpu)} IKPU entries")
    return ikpu


def get_index(lang=DEFAULT_LANG, force_rebuild=False):
    t0 = time.time()

    if not force_rebuild and is_cache_valid(lang):
        print(f"Loading [{lang}] from cache...")
        vectorizer, tfidf_matrix, ikpu_df = load_cache(lang)
        bc_count = (ikpu_df["Штрих код"] != "").sum() if "Штрих код" in ikpu_df.columns else 0
        print(f"Cache [{lang}] loaded in {time.time() - t0:.2f}s: {len(ikpu_df)} entries, {bc_count} barcodes")
        return vectorizer, tfidf_matrix, ikpu_df

    if force_rebuild:
        print(f"Force rebuilding [{lang}]...")
    else:
        print(f"Cache [{lang}] stale or missing — building...")

    ikpu = load_catalog(lang)
    if ikpu is None:
        return None, None, None

    print(f"Building TF-IDF index [{lang}]...")
    corpus = ikpu["text"].tolist()
    vectorizer = TfidfVectorizer(max_features=50000)
    tfidf_matrix = vectorizer.fit_transform(corpus)

    save_cache(lang, vectorizer, tfidf_matrix, ikpu)
    print(f"Index [{lang}] ready in {time.time() - t0:.2f}s: {tfidf_matrix.shape[0]} entries")

    keep_cols = ["ИКПУ", "Название ИКПУ", "Штрих код"]
    ikpu_slim = ikpu[[c for c in keep_cols if c in ikpu.columns]].reset_index(drop=True)
    if "Штрих код" in ikpu_slim.columns:
        ikpu_slim["Штрих код"] = (
            ikpu_slim["Штрих код"]
            .astype(str)
            .str.replace(r"\.0$", "", regex=True)
            .str.strip()
            .replace("nan", "")
        )

    return vectorizer, tfidf_matrix, ikpu_slim


def get_all_indexes(force_rebuild=False):
    indexes = {}
    for lang in LANGUAGES:
        path = ikpu_file_path(lang)
        if not os.path.exists(path):
            print(f"[{lang}] file not found, skipping")
            continue
        vectorizer, tfidf_matrix, ikpu_df = get_index(lang, force_rebuild=force_rebuild)
        if vectorizer is not None:
            indexes[lang] = {
                "vectorizer": vectorizer,
                "tfidf_matrix": tfidf_matrix,
                "ikpu_df": ikpu_df,
            }
    return indexes
