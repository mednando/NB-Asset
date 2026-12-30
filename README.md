# B3 PRO — PWA para iPhone

Aplicativo web instalável (PWA), com dashboard escuro, análise online, DCF de cinco anos, cenários, Monte Carlo, TIR nominal/real e exportação CSV/impressão em PDF.

## Estrutura
- `frontend/`: aplicativo instalável, interface e gráficos.
- `backend/`: API Python/FastAPI que consulta Yahoo Finance via yfinance e calcula os indicadores.

## 1. Publicar a API
A API precisa estar hospedada na internet para o iPhone consultar dados. Uma opção simples é Render:

1. Crie um repositório GitHub e envie a pasta `backend`.
2. No Render, crie um novo **Web Service** conectado ao repositório.
3. Configure Root Directory `backend`, Build Command `pip install -r requirements.txt` e Start Command `uvicorn main:app --host 0.0.0.0 --port $PORT`.
4. Depois da publicação, teste `https://SEU-ENDERECO/health`.
5. Copie o endereço público da API.

O arquivo `backend/render.yaml` pode ajudar na configuração. Para produção, restrinja `CORS_ORIGINS` ao domínio do frontend.

## 2. Configurar a URL da API
No arquivo `frontend/app.js`, substitua:
`https://SEU-BACKEND.onrender.com`
pela URL real publicada da API.

## 3. Publicar o PWA
Hospede o conteúdo da pasta `frontend` em um serviço de hospedagem estática com HTTPS, por exemplo GitHub Pages, Netlify ou Cloudflare Pages.

## 4. Instalar no iPhone
1. Abra o endereço HTTPS do PWA no Safari.
2. Toque em Compartilhar.
3. Escolha **Adicionar à Tela de Início**.
4. Confirme o nome B3 PRO e toque em Adicionar.

## 5. Rodar localmente para desenvolvimento
Backend:
```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```
Frontend: sirva a pasta `frontend` em um servidor HTTP local e ajuste `apiBase` em `app.js` para `http://localhost:8000`.

## Notas importantes
- Este projeto é um ponto de partida funcional, mas ainda precisa ser publicado e testado com tickers específicos.
- O Yahoo Finance/yfinance é uma fonte não oficial; pode ter atraso, indisponibilidade, lacunas ou classificação contábil inconsistente.
- O DCF usa aproximações para D&A, CAPEX, capital de giro, dívida e número de ações. Confira as demonstrações oficiais da CVM antes de usar os resultados.
- TIR é retorno implícito do Enterprise Value, não retorno garantido do acionista.
- Bancos, seguradoras e instituições financeiras exigem modelos de valuation específicos.
- Não inclua chaves privadas no frontend. Se futuramente integrar provedores pagos, mantenha credenciais no backend.
