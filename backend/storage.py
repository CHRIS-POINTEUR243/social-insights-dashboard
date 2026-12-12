"""Validação e persistência das publicações."""
import csv
import io
import os
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
METRICS = ("alcance", "visualizacoes", "curtidas", "comentarios", "compartilhamentos", "salvamentos")
REQUIRED = ("id", "plataforma", "data", "tema", "formato")
OPTIONAL = ("perfil", "legenda", "url", "origem_dados")
COLUMNS = (*REQUIRED, *OPTIONAL, *METRICS)


@contextmanager
def database():
    path = Path(os.environ.get("SOCIAL_INSIGHTS_DB", ROOT / "data" / "social_insights.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=15)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize():
    text_fields = ", ".join(f"{field} TEXT NOT NULL" for field in (*REQUIRED, *OPTIONAL))
    number_fields = ", ".join(f"{field} INTEGER" for field in METRICS)
    with database() as connection:
        connection.execute(f"""
            CREATE TABLE IF NOT EXISTS publicacoes (
                {text_fields}, {number_fields}, PRIMARY KEY (plataforma, perfil, id)
            )
        """)


def parse_csv(raw):
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        header = reader.fieldnames or []
        missing = [field for field in REQUIRED if field not in header]
        if missing:
            raise ValueError("Colunas obrigatórias ausentes: " + ", ".join(missing))
        if len(header) != len(set(header)):
            raise ValueError("O cabeçalho contém colunas repetidas.")
        rows = []
        seen = set()
        duplicates = 0
        for record in reader:
            number = reader.line_num
            if None in record or any(value is None for value in record.values()):
                raise ValueError(f"Linha {number}: quantidade de campos diferente do cabeçalho.")
            row = {field: record.get(field, "").strip() for field in COLUMNS}
            for field in REQUIRED:
                if not row[field]:
                    raise ValueError(f"Linha {number}: preencha {field}.")
            try:
                parsed = date.fromisoformat(row["data"])
                if parsed.isoformat() != row["data"]:
                    raise ValueError
            except ValueError:
                raise ValueError(f"Linha {number}: use AAAA-MM-DD em data.") from None
            row["plataforma"] = row["plataforma"].casefold()
            row["perfil"] = row["perfil"] or "Perfil não informado"
            row["origem_dados"] = row["origem_dados"] or "nao_informado"
            if row["url"]:
                try:
                    url = urlsplit(row["url"])
                    valid_url = url.scheme in ("http", "https") and bool(url.hostname)
                except ValueError:
                    valid_url = False
                if not valid_url:
                    raise ValueError(f"Linha {number}: use uma URL HTTP ou HTTPS válida.")
            for field in METRICS:
                value = row[field]
                if value and (not value.isascii() or not value.isdecimal() or len(value) > 15):
                    raise ValueError(f"Linha {number}: {field} precisa ser um inteiro não negativo.")
                row[field] = int(value) if value else None
            key = (row["plataforma"], row["perfil"], row["id"])
            if key in seen:
                duplicates += 1
            else:
                rows.append(row)
                seen.add(key)
    except UnicodeDecodeError:
        raise ValueError("Salve o CSV em UTF-8.") from None
    except csv.Error as error:
        raise ValueError(f"CSV inválido: {error}.") from error
    if not rows:
        raise ValueError("O CSV não contém publicações.")
    return rows, duplicates


def insert_csv(raw):
    rows, repeated = parse_csv(raw)
    with database() as connection:
        placeholders = ", ".join(f":{field}" for field in COLUMNS)
        result = connection.executemany(
            f"INSERT INTO publicacoes ({', '.join(COLUMNS)}) VALUES ({placeholders}) "
            "ON CONFLICT (plataforma, perfil, id) DO NOTHING",
            rows,
        )
        return {"inseridas": result.rowcount, "duplicadas": repeated + len(rows) - result.rowcount}


def load_posts():
    with database() as connection:
        return [dict(row) for row in connection.execute(
            "SELECT * FROM publicacoes ORDER BY data DESC, plataforma, perfil, id"
        )]
