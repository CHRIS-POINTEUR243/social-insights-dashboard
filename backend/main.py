from contextlib import asynccontextmanager
from datetime import date

from fastapi import Depends, FastAPI, HTTPException, UploadFile
from pydantic import BaseModel, Field

from backend.auth import initialize_auth, initialize_demo_account, require_session, sign_in, sign_out

from backend.analytics import analyze
from backend.storage import ROOT, initialize, insert_csv, load_posts

MAX_CSV_SIZE = 5 * 1024 * 1024
FILTERS = ("plataforma", "perfil", "tema", "formato", "origem_dados")


@asynccontextmanager
async def lifespan(app):
    initialize()
    initialize_auth()
    initialize_demo_account()
    if not load_posts():
        insert_csv((ROOT / "data" / "exemplo_sintetico.csv").read_bytes())
    yield


app = FastAPI(title="Social Insights API", lifespan=lifespan)


@app.get("/saude")
def health():
    return {"status": "ok"}


class Login(BaseModel):
    email: str = Field(max_length=254)
    senha: str = Field(max_length=256)


@app.post("/auth/login")
def login(credentials: Login):
    return sign_in(credentials.email, credentials.senha)


@app.post("/auth/logout", status_code=204)
def logout(digest: str = Depends(require_session)):
    sign_out(digest)


@app.get("/opcoes", dependencies=[Depends(require_session)])
def options():
    posts = load_posts()
    dates = [post["data"] for post in posts]
    return {
        **{field: sorted({post[field] for post in posts}) for field in FILTERS},
        "primeira_data": min(dates, default=None),
        "ultima_data": max(dates, default=None),
    }


@app.post("/importacoes", status_code=201, dependencies=[Depends(require_session)])
def import_posts(arquivo: UploadFile):
    raw = arquivo.file.read(MAX_CSV_SIZE + 1)
    if len(raw) > MAX_CSV_SIZE:
        raise HTTPException(413, "O CSV deve ter no máximo 5 MB.")
    try:
        return insert_csv(raw)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.get("/analise", dependencies=[Depends(require_session)])
def analysis(
    plataforma: str | None = None,
    perfil: str | None = None,
    tema: str | None = None,
    formato: str | None = None,
    origem_dados: str | None = None,
    inicio: date | None = None,
    fim: date | None = None,
):
    if inicio and fim and inicio > fim:
        raise HTTPException(422, "A data inicial deve preceder a data final.")
    selected = dict(zip(FILTERS, (plataforma, perfil, tema, formato, origem_dados)))
    start = inicio.isoformat() if inicio else ""
    end = fim.isoformat() if fim else "9999-12-31"
    posts = [
        post for post in load_posts()
        if start <= post["data"] <= end
        and all(value is None or post[field] == value for field, value in selected.items())
    ]
    return analyze(posts)
