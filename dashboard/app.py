import os
from datetime import date
from pathlib import Path

import httpx
import pandas as pd
import plotly.express as px
import streamlit as st

API = os.getenv("SOCIAL_INSIGHTS_API", "http://127.0.0.1:8000")
ROOT = Path(__file__).resolve().parents[1]
LABELS = {
    "alcance": "Alcance", "visualizacoes": "Visualizações", "interacoes": "Interações",
    "curtidas": "Curtidas ou reações", "comentarios": "Comentários",
    "compartilhamentos": "Compartilhamentos", "salvamentos": "Salvamentos",
}
PLATFORMS = {"instagram": "Instagram", "facebook": "Facebook"}
ORIGINS = {"sintetico": "Sintéticos", "publico": "Públicos", "autorizado": "Autorizados",
           "nao_informado": "Origem não informada"}
COLORS = ["#6DE5BB", "#8DAAFF", "#FFBA83", "#C3A5FF"]

st.set_page_config(page_title="Social Insights", page_icon="📊", layout="wide")
st.markdown("""
<style>
.block-container {max-width: 1380px; padding-top: 2.2rem;}
.hero {padding: 1.45rem 1.75rem; border: 1px solid #293b55; border-radius: 18px;
       background: linear-gradient(105deg,#182a45,#122e34); margin-bottom: 1.25rem;}
.hero h1 {font-size: clamp(2rem,5vw,3.25rem); margin: 0; padding: 0; letter-spacing: -.04em;}
.hero p {color: #bacce3; margin: .4rem 0 0;}
[data-testid="stMetric"] {background:#151f32; border:1px solid #293b55;
    border-radius:14px; padding:.8rem 1rem;}
[data-testid="stMetricLabel"] {color:#afc3dd;}
</style>
<div class="hero"><h1>Social Insights</h1>
<p>Análise de publicações e desempenho nas redes sociais</p></div>
""", unsafe_allow_html=True)


def request(method, path, **kwargs):
    headers = {}
    token = st.session_state.get("auth_token")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = httpx.request(method, f"{API}{path}", headers=headers,
                             timeout=20, trust_env=False, **kwargs)
    if response.status_code == 401 and token and path != "/auth/login":
        clear_session()
        st.session_state["login_notice"] = "A sessão expirou. Entre novamente."
        st.rerun()
    response.raise_for_status()
    return response.json() if response.content else None


def clear_session():
    st.session_state.pop("auth_token", None)
    st.session_state.pop("auth_email", None)


def authenticate():
    if "auth_token" in st.session_state:
        return
    _, login_column, _ = st.columns([1, 2, 1])
    with login_column:
        notice = st.session_state.pop("login_notice", None)
        if notice:
            st.info(notice)
        with st.form("login", clear_on_submit=True):
            st.subheader("Entrar")
            email = st.text_input("E-mail", autocomplete="username")
            password = st.text_input("Senha", type="password", autocomplete="current-password")
            submitted = st.form_submit_button("Entrar", type="primary", width="stretch")
        if submitted:
            try:
                session = request("POST", "/auth/login", json={"email": email, "senha": password})
            except httpx.HTTPStatusError as error:
                if error.response.status_code in (401, 422):
                    st.error("E-mail ou senha inválidos.")
                elif error.response.status_code == 429:
                    st.error("Muitas tentativas. Aguarde um minuto.")
                else:
                    st.error("A API não conseguiu concluir o login.")
            except httpx.RequestError:
                st.error("Não foi possível acessar a API. Rode `python iniciar.py`.")
            else:
                st.session_state["auth_token"] = session["token"]
                st.session_state["auth_email"] = session["email"]
                st.rerun()
    st.stop()


def number(value):
    if value is None:
        return "—"
    return f"{value:,.2f}".rstrip("0").rstrip(".").replace(",", "_").replace(".", ",").replace("_", ".")


def chart(figure):
    figure.update_layout(
        height=330, margin=dict(l=10, r=18, t=15, b=10),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font_color="#dae6f6", separators=",.",
    )
    figure.update_xaxes(gridcolor="#28364c")
    figure.update_yaxes(gridcolor="#28364c")
    st.plotly_chart(figure, width="stretch", config={"displaylogo": False})


def safe_csv(frame):
    def safe_value(value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    return frame.map(safe_value).to_csv(index=False).encode("utf-8-sig")


authenticate()

try:
    options = request("GET", "/opcoes")
except httpx.HTTPError:
    st.error("Não foi possível acessar a API. Rode `python iniciar.py` na pasta do projeto e abra o endereço informado.")
    st.stop()

with st.sidebar:
    st.text(st.session_state["auth_email"])
    if st.button("Sair", width="stretch"):
        try:
            request("POST", "/auth/logout")
        except httpx.HTTPError:
            st.error("Não foi possível encerrar a sessão. Tente novamente.")
        else:
            clear_session()
            st.rerun()
    st.header("Filtros")
    params = {}
    fields = (
        ("plataforma", "Rede social", PLATFORMS), ("perfil", "Perfil", {}),
        ("tema", "Tema", {}), ("formato", "Formato", {}), ("origem_dados", "Origem", ORIGINS),
    )
    for field, label, display in fields:
        selection = st.selectbox(
            label, ["", *options[field]],
            format_func=lambda value, labels=display: labels.get(value, value) if value else "Todos",
        )
        if selection:
            params[field] = selection
    if options["primeira_data"]:
        first = date.fromisoformat(options["primeira_data"])
        last = date.fromisoformat(options["ultima_data"])
        dates = st.date_input("Período", (first, last), min_value=first, max_value=last,
                              format="DD/MM/YYYY", key=f"periodo-{first}-{last}")
        if len(dates) == 2:
            params["inicio"], params["fim"] = [value.isoformat() for value in dates]
        else:
            st.info("Selecione a data final para aplicar o período.")
    st.divider()
    st.download_button("Baixar CSV de exemplo", (ROOT / "data" / "exemplo_sintetico.csv").read_bytes(),
                       "exemplo_sintetico.csv", mime="text/csv")

try:
    result = request("GET", "/analise", params=params)
except httpx.HTTPError:
    st.error("A API não conseguiu carregar esse recorte. Tente novamente.")
    st.stop()

summary = result["indicadores"]
if any(post["origem_dados"] == "sintetico" for post in result["publicacoes"]):
    st.info("Este recorte inclui publicações e métricas fictícias inspiradas na cobertura do Diário Gaúcho.")

overview, posts_tab, data_tab = st.tabs(["Visão geral", "Publicações", "Importar dados"])
with overview:
    if summary["publicacoes"] == 0:
        st.info("Nenhuma publicação corresponde aos filtros.")
    else:
        cards = st.columns(4)
        cards[0].metric("Publicações", number(summary["publicacoes"]))
        for card, metric in zip(cards[1:], ("alcance", "visualizacoes", "interacoes")):
            value = summary[metric]
            card.metric("Soma do alcance por post" if metric == "alcance" else LABELS[metric], number(value["total"]))
            card.caption(f"{value['cobertura']} de {summary['publicacoes']} posts com dados")
        st.caption("Interações = curtidas ou reações + comentários + compartilhamentos. "
                   "A soma do alcance pode contar a mesma pessoa em vários posts.")
        selected = st.selectbox("Métrica dos gráficos", list(LABELS), index=2, format_func=LABELS.get)

        left, right = st.columns(2)
        for column, title, series, color in (
            (left, "Evolução mensal", result["mensal"], COLORS[0]),
            (right, "Desempenho por formato", result["por_formato"], COLORS[1]),
        ):
            with column:
                st.subheader(title)
                plot_data = pd.DataFrame([
                    {"Grupo": item["grupo"], "Média por post": item[selected]["media"],
                     "Posts medidos": item[selected]["cobertura"]}
                    for item in series if item[selected]["cobertura"]
                ])
                if plot_data.empty:
                    st.info("Essa métrica não está disponível no recorte.")
                else:
                    figure = px.bar(plot_data, x="Grupo", y="Média por post",
                                    hover_data=["Posts medidos"], color_discrete_sequence=[color])
                    figure.update_xaxes(title=None, type="category")
                    chart(figure)

        st.subheader("Comparação por mês e tema")
        month_tab, theme_tab = st.tabs(["Por mês", "Por tema"])
        for tab, series in ((month_tab, result["mensal"]), (theme_tab, result["por_tema"])):
            with tab:
                table = pd.DataFrame([
                    {"Grupo": item["grupo"], "Publicações": item["publicacoes"],
                     "Posts medidos": item[selected]["cobertura"], "Total": item[selected]["total"],
                     "Média por post": item[selected]["media"]}
                    for item in series
                ])
                st.dataframe(table, width="stretch", hide_index=True)

        st.subheader("Insights do recorte")
        for insight in result["insights"]:
            with st.container(border=True):
                st.text(insight)
        st.caption("As comparações descrevem as publicações selecionadas.")

with posts_tab:
    st.subheader("Ranking de publicações")
    rank_metric = st.selectbox("Ordenar por", list(LABELS), index=2, format_func=LABELS.get)
    posts = result["publicacoes"]
    if not posts:
        st.info("Nenhuma publicação corresponde aos filtros.")
    else:
        ranked = sorted(posts, key=lambda post: (
            post[rank_metric] is not None, post[rank_metric] or 0, post["data"]
        ), reverse=True)
        frame = pd.DataFrame(ranked)
        frame["plataforma"] = frame["plataforma"].map(lambda value: PLATFORMS.get(value, value))
        st.dataframe(
            frame[["data", "plataforma", "legenda", "tema", "formato", rank_metric, "perfil", "url"]],
            column_config={"url": st.column_config.LinkColumn("Publicação"), rank_metric: LABELS[rank_metric]},
            width="stretch", hide_index=True,
        )
        st.download_button("Exportar publicações do recorte", safe_csv(frame),
                           "social_insights_publicacoes.csv", mime="text/csv")
        report = pd.DataFrame([
            {"mes": item["grupo"], "publicacoes": item["publicacoes"], "metrica": LABELS[metric],
             **item[metric]} for item in result["mensal"] for metric in LABELS
        ])
        st.download_button("Exportar relatório mensal", safe_csv(report),
                           "social_insights_relatorio.csv", mime="text/csv")

with data_tab:
    st.subheader("Importar publicações de um CSV")
    st.caption("Campos obrigatórios: id, plataforma, data, tema e formato. Use datas AAAA-MM-DD. "
               "Deixe métricas indisponíveis em branco.")
    if "import_status" in st.session_state:
        st.success(st.session_state.pop("import_status"))
    with st.form("importar", clear_on_submit=False):
        uploaded = st.file_uploader("Arquivo CSV", type=["csv"])
        submitted = st.form_submit_button("Importar publicações", type="primary")
    if submitted:
        if uploaded is None:
            st.warning("Selecione um arquivo CSV.")
        else:
            try:
                counts = request("POST", "/importacoes", files={
                    "arquivo": (uploaded.name, uploaded.getvalue(), "text/csv")
                })
            except httpx.HTTPStatusError as error:
                if error.response.status_code in (413, 422):
                    st.error(error.response.json()["detail"])
                else:
                    st.error("A API não conseguiu concluir a importação.")
            except httpx.RequestError:
                st.error("Não foi possível acessar a API para importar.")
            else:
                st.session_state["import_status"] = (
                    f"{counts['inseridas']} publicações inseridas. {counts['duplicadas']} duplicadas ignoradas."
                )
                st.rerun()
