# Social Insights

Painel acadêmico para analisar métricas de publicações em redes sociais. A demonstração inclui 200 publicações fictícias de Instagram e Facebook em outubro e novembro de 2026. O cenário é inspirado na cobertura do Diário Gaúcho. Todas as legendas e métricas da demonstração são fictícias.

## Executar localmente

Requer Python 3.10 ou superior. No Ubuntu, extraia o ZIP, abra o terminal na pasta `social-insights-dashboard` e execute:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m backend.auth
python iniciar.py
```

O comando `python -m backend.auth` cria uma conta local no SQLite. Informe teu e-mail e uma senha de pelo menos 12 caracteres. Crie a conta na primeira execução e use os mesmos dados na tela de login. A sessão dura até 8 horas e é encerrada ao clicar em **Sair**.

Acesse o painel em <http://127.0.0.1:8501> e a documentação da API em <http://127.0.0.1:8000/docs>. Use Ctrl+C para encerrar. Se as portas estiverem ocupadas, use `python iniciar.py --porta-api 8001 --porta-painel 8502`.

A API requer um token Bearer nas rotas de dados. Para consultar essas rotas pela documentação interativa, use `POST /auth/login` para obter o token e cole-o no campo **Authorize**. O projeto está configurado para execução local.

## Usar o painel

- **Visão geral** tem indicadores, gráficos por mês e por formato, comparação por tema e insights.
- **Publicações** tem ranking e exportação CSV do recorte ou do relatório mensal.
- **Importar dados** recebe um CSV de até 5 MB. A base de demonstração é carregada no primeiro uso. Use o filtro **Origem** para selecionar a origem declarada no arquivo.

O Streamlit consulta a API FastAPI por HTTP. A API valida arquivos, grava no SQLite e centraliza os cálculos. O SQLite é criado em `data/social_insights.sqlite3`, onde as importações persistem após reiniciar. A interface usa Pandas e Plotly para apresentar os resultados.

## Formato do CSV

Use UTF-8, separador vírgula e datas `AAAA-MM-DD`. Campos obrigatórios incluem `id`, `plataforma`, `data`, `tema` e `formato`. São opcionais `perfil`, `legenda`, `url`, `origem_dados`, `alcance`, `visualizacoes`, `curtidas`, `comentarios`, `compartilhamentos` e `salvamentos`. Em `curtidas`, use o contador de reações quando aplicável. Em `origem_dados`, pode-se usar `sintetico`, `publico` ou `autorizado`.

Métricas aceitam valores inteiros não negativos. Campos vazios são gravados como NULL. Quando uma linha é inválida, a importação inteira é rejeitada. Duplicatas são identificadas por plataforma, perfil e ID. A primeira ocorrência prevalece.

## Como os indicadores são calculados

- O total de cada métrica considera os posts que têm esse dado. A média divide o total pelo número de posts medidos. O painel mostra a cobertura junto dos totais.
- Interações somam curtidas ou reações, comentários e compartilhamentos quando os três valores estão presentes. Salvamentos são acompanhados separadamente.
- Somar o alcance de vários posts pode contar uma mesma pessoa mais de uma vez. Compare métricas entre redes quando as definições forem equivalentes.
- Os insights usam regras em Python e descrevem o recorte selecionado. Ao filtrar parte de um mês, a comparação mensal usa somente os dias do recorte.
