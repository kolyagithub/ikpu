import re

import pandas as pd

COLUMN_MAP = {
    # uz_cyrl
    "ГУРУҲ НОМИ": "Группа",
    "СИНФ НОМИ": "Класс",
    "ПОЗИЦИЯ НОМИ": "Позиция",
    "СУБПОЗИЦИЯ НОМИ": "Субпозиция",
    "БРЕНД НОМИ": "Бренд",
    "AТРИБУТ НОМИ": "Атрибут",
    "МХИК КОДИ": "ИКПУ",
    "МХИК НОМИ": "Название ИКПУ",
    "ШТРИХ КОДИ": "Штрих код",
    # uz_latn
    "GURUH NOMI": "Группа",
    "SINF NOMI": "Класс",
    "POZITSIYA NOMI": "Позиция",
    "SUBPOZITSIYA NOMI": "Субпозиция",
    "BREND NOMI": "Бренд",
    "ATRIBUT NOMI": "Атрибут",
    "MXIK KODI": "ИКПУ",
    "MXIK NOMI": "Название ИКПУ",
    "SHTRIX KODI": "Штрих код",
}


def load_ikpu_data(path):
    df = pd.read_excel(path)
    df.columns = df.columns.str.strip()
    df.rename(columns=COLUMN_MAP, inplace=True)
    if "ИКПУ" in df.columns:
        df["ИКПУ"] = df["ИКПУ"].apply(_normalize_ikpu)
    return df


def _normalize_ikpu(val):
    if pd.isna(val):
        return ""
    try:
        return str(int(float(val))).zfill(17)
    except (ValueError, OverflowError):
        return str(val).strip()


def preprocess_text(text):
    text = str(text).lower()
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def build_ikpu_text(df):
    fields = []
    for col in ["Класс", "Позиция", "Субпозиция", "Название ИКПУ", "brand", "Единица измерения"]:
        if col in df.columns:
            fields.append(df[col].fillna("").astype(str))
    combined = fields[0]
    for f in fields[1:]:
        combined += " " + f
    return combined.apply(preprocess_text)
