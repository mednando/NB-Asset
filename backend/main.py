import os, math, random
from datetime import datetime, timezone
from typing import Optional
import numpy as np
import pandas as pd
import yfinance as yf
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(title="B3 PRO API", version="1.0.0")

origins = os.getenv("CORS_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

class AnalysisRequest(BaseModel):
    ticker: str = Field(min_length=4, max_length=12)
    wacc: float = Field(default=0.14, gt=0.01, lt=1.0)
    perpetual_growth: float = Field(default=0.04, ge=0, lt=0.20)
    inflation: float = Field(default=0.045, ge=0, lt=1.0)
    margin_of_safety: float = Field(default=0.25, ge=0, lt=0.90)
    revenue_growth_y1: float = Field(default=0.08, ge=-0.80, le=2.0)
    revenue_growth_y5: float = Field(default=0.04, ge=-0.80, le=2.0)
    simulations: int = Field(default=5000, ge=500, le=20000)

def clean_num(x, default=None):
    try:
        v = float(x)
        return v if np.isfinite(v) else default
    except Exception:
        return default

def row_series(df, candidates):
    if df is None or df.empty:
        return pd.Series(dtype=float)
    idx = {str(i).lower(): i for i in df.index}
    for candidate in candidates:
        for key, original in idx.items():
            if candidate.lower() == key or candidate.lower() in key:
                s = pd.to_numeric(df.loc[original], errors="coerce").dropna()
                return s.sort_index()
    return pd.Series(dtype=float)

def latest_value(df, candidates, default=0.0):
    s = row_series(df, candidates)
    return clean_num(s.iloc[0], default) if len(s) else default

def annual_values(df, candidates):
    s = row_series(df, candidates)
    if s.empty:
        return []
    return [clean_num(v) for v in s.iloc[:5].tolist() if clean_num(v) is not None]

def calculate_dcf(revenue, ebit_margin, da_pct, capex_pct, nwc_pct,
                  tax_rate, growth1, growth5, wacc, terminal_g):
    if wacc <= terminal_g:
        raise ValueError("WACC deve ser maior que o crescimento perpétuo.")
    years = list(range(datetime.now().year + 1, datetime.now().year + 6))
    rows, prev_rev = [], revenue
    prev_nwc = revenue * nwc_pct
    pv_fcff = 0.0
    for i, year in enumerate(years):
        weight = (i + 1) / 5
        growth = growth1 + (growth5 - growth1) * weight
        rev = prev_rev * (1 + growth)
        ebit = rev * ebit_margin
        tax = max(0, ebit * tax_rate)
        nopat = ebit - tax
        da = rev * da_pct
        capex = rev * capex_pct
        nwc = rev * nwc_pct
        delta_nwc = nwc - prev_nwc
        fcff = nopat + da - capex - delta_nwc
        discount = 1 / ((1 + wacc) ** (i + 1))
        pv = fcff * discount
        pv_fcff += pv
        rows.append({
            "year": year, "revenue": rev, "growth": growth,
            "ebit": ebit, "nopat": nopat, "da": da,
            "capex": capex, "nwc_change": delta_nwc,
            "fcff": fcff, "discounted_fcff": pv
        })
        prev_rev, prev_nwc = rev, nwc
    fcff6 = rows[-1]["fcff"] * (1 + terminal_g)
    terminal_value = fcff6 / (wacc - terminal_g)
    pv_terminal = terminal_value / ((1 + wacc) ** 5)
    return rows, pv_fcff + pv_terminal, pv_fcff, terminal_value, pv_terminal

@app.get("/health")
def health():
    return {"status": "ok", "service": "B3 PRO API"}

@app.get("/api/quote/{ticker}")
def quote(ticker: str):
    symbol = ticker.upper().replace(".SA", "") + ".SA"
    try:
        obj = yf.Ticker(symbol)
        hist = obj.history(period="5d", auto_adjust=True)
        info = obj.get_info()
        if hist.empty:
            raise ValueError("Sem cotação disponível para esse ticker.")
        price = clean_num(info.get("currentPrice"), clean_num(hist["Close"].dropna().iloc[-1]))
        return {
            "ticker": symbol.replace(".SA", ""),
            "name": info.get("longName") or info.get("shortName") or ticker.upper(),
            "price": price,
            "currency": info.get("currency", "BRL"),
            "market_cap": clean_num(info.get("marketCap")),
            "updated_at": datetime.now(timezone.utc).isoformat()
        }
    except Exception as e:
        raise HTTPException(502, f"Falha ao consultar cotação: {str(e)}")

@app.post("/api/analyze")
def analyze(req: AnalysisRequest):
    ticker = req.ticker.upper().replace(".SA", "").strip()
    if not ticker.endswith(("3", "4", "5", "6", "11")):
        # Não bloqueia tickers fora do padrão; apenas normaliza.
        pass
    try:
        obj = yf.Ticker(ticker + ".SA")
        info = obj.get_info()
        hist = obj.history(period="5y", auto_adjust=True)
        income = obj.income_stmt
        cashflow = obj.cashflow
        balance = obj.balance_sheet
        q_income = obj.quarterly_income_stmt

        if hist.empty:
            raise ValueError("Não foi possível obter cotações.")
        price = clean_num(info.get("currentPrice"), clean_num(hist["Close"].dropna().iloc[-1]))
        shares = clean_num(info.get("sharesOutstanding"))
        market_cap = clean_num(info.get("marketCap"))
        if not shares and market_cap and price:
            shares = market_cap / price
        if not shares or shares <= 0:
            raise ValueError("Número de ações indisponível; valuation por ação não calculável.")

        revenue_s = row_series(income, ["Total Revenue", "Operating Revenue", "Revenue"])
        ebit_s = row_series(income, ["Operating Income", "EBIT"])
        net_s = row_series(income, ["Net Income", "Net Income Common Stockholders"])
        da_s = row_series(cashflow, ["Depreciation And Amortization", "Depreciation"])
        capex_s = row_series(cashflow, ["Capital Expenditure", "Capital Expenditures"])

        revenue = clean_num(revenue_s.iloc[0]) if len(revenue_s) else None
        ebit = clean_num(ebit_s.iloc[0]) if len(ebit_s) else None
        net_income = clean_num(net_s.iloc[0]) if len(net_s) else None
        da = abs(clean_num(da_s.iloc[0], 0)) if len(da_s) else 0
        capex = abs(clean_num(capex_s.iloc[0], 0)) if len(capex_s) else 0

        # Fallback de receita/lucro TTM: soma dos quatro trimestres quando disponível.
        if q_income is not None and not q_income.empty:
            qrev = row_series(q_income, ["Total Revenue", "Operating Revenue", "Revenue"])
            qebit = row_series(q_income, ["Operating Income", "EBIT"])
            if len(qrev) >= 4:
                revenue = float(qrev.iloc[:4].sum())
            if len(qebit) >= 4:
                ebit = float(qebit.iloc[:4].sum())

        if not revenue or revenue <= 0 or ebit is None:
            raise ValueError("Receita ou EBIT não encontrados nos demonstrativos públicos.")

        margin = ebit / revenue
        if abs(margin) > 1.5:
            margin = max(-0.5, min(0.8, margin))
        da_pct = da / revenue if revenue else 0.04
        capex_pct = capex / revenue if revenue else 0.05

        cash = latest_value(balance, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments", "Cash"], 0)
        debt_long = latest_value(balance, ["Long Term Debt", "Long Term Debt And Capital Lease Obligation"], 0)
        debt_short = latest_value(balance, ["Current Debt", "Current Debt And Capital Lease Obligation", "Short Term Debt"], 0)
        debt = max(0, debt_long) + max(0, debt_short)
        net_debt = debt - cash
        current_assets = latest_value(balance, ["Current Assets"], 0)
        current_liabilities = latest_value(balance, ["Current Liabilities"], 0)
        nwc = max(0, current_assets - cash - current_liabilities + debt_short)
        nwc_pct = nwc / revenue if revenue else 0.0
        nwc_pct = float(np.clip(nwc_pct, -0.3, 0.5))

        pretax = latest_value(income, ["Pretax Income", "Income Before Tax"], 0)
        taxes = abs(latest_value(income, ["Tax Provision", "Income Tax Expense"], 0))
        tax_rate = taxes / pretax if pretax > 0 else 0.34
        tax_rate = float(np.clip(tax_rate, 0, 0.34))

        rows, ev, pv_fcff, tv, pv_tv = calculate_dcf(
            revenue, margin, da_pct, capex_pct, nwc_pct, tax_rate,
            req.revenue_growth_y1, req.revenue_growth_y5,
            req.wacc, req.perpetual_growth
        )
        equity = ev - debt + cash
        fair_value = equity / shares
        entry_price = fair_value * (1 - req.margin_of_safety)
        upside = fair_value / price - 1 if price else None

        # TIR implícita do EV: taxa que iguala PV dos FCFF + TV ao EV de mercado.
        market_ev = (market_cap if market_cap else price * shares) + net_debt
        def ev_at_rate(rate):
            flows = [r["fcff"] for r in rows]
            pv = sum(cf / ((1 + rate) ** (i + 1)) for i, cf in enumerate(flows))
            terminal = flows[-1] * (1 + req.perpetual_growth) / (rate - req.perpetual_growth)
            return pv + terminal / ((1 + rate) ** 5)
        tir = None
        if market_ev > 0:
            grid = np.linspace(req.perpetual_growth + 0.001, 3.0, 600)
            prev_x, prev_y = None, None
            for x in grid:
                y = ev_at_rate(x) - market_ev
                if prev_y is not None and y * prev_y < 0:
                    lo, hi = prev_x, x
                    for _ in range(80):
                        mid = (lo + hi) / 2
                        ym = ev_at_rate(mid) - market_ev
                        if (ev_at_rate(lo) - market_ev) * ym <= 0:
                            hi = mid
                        else:
                            lo = mid
                    tir = (lo + hi) / 2
                    break
                prev_x, prev_y = x, y
        real_tir = ((1 + tir) / (1 + req.inflation) - 1) if tir is not None else None

        # Monte Carlo: perturba crescimento, margem, WACC e g terminal.
        rng = np.random.default_rng(42)
        sims = []
        for _ in range(req.simulations):
            g1 = rng.normal(req.revenue_growth_y1, 0.035)
            g5 = rng.normal(req.revenue_growth_y5, 0.015)
            m = rng.normal(margin, 0.025)
            w = max(0.07, rng.normal(req.wacc, 0.015))
            g = min(max(0.0, rng.normal(req.perpetual_growth, 0.007)), w - 0.01)
            try:
                _, sim_ev, *_ = calculate_dcf(
                    revenue, m, da_pct, capex_pct, nwc_pct, tax_rate,
                    g1, g5, w, g
                )
                sim_equity = sim_ev - debt + cash
                v = sim_equity / shares
                if np.isfinite(v):
                    sims.append(float(v))
            except Exception:
                continue
        if not sims:
            raise ValueError("Monte Carlo não gerou simulações válidas.")
        sim_arr = np.array(sims)
        quantiles = {
            "p10": float(np.percentile(sim_arr, 10)),
            "median": float(np.percentile(sim_arr, 50)),
            "p90": float(np.percentile(sim_arr, 90)),
            "mean": float(np.mean(sim_arr)),
            "values": sim_arr[::max(1, len(sim_arr)//1500)].tolist()
        }

        # Histórico de preço mensal para gráfico.
        price_hist = hist["Close"].dropna().resample("ME").last().dropna()
        price_history = [{"date": d.strftime("%Y-%m-%d"), "price": float(v)} for d, v in price_hist.items()]

        hist_fin = []
        for label, series in [("Receita", revenue_s), ("EBIT", ebit_s), ("Lucro líquido", net_s)]:
            for date, value in series.items():
                hist_fin.append({"year": str(date.year), "metric": label, "value": clean_num(value)})

        return {
            "ticker": ticker,
            "name": info.get("longName") or info.get("shortName") or ticker,
            "sector": info.get("sector") or "Não informado",
            "price": price,
            "market_cap": market_cap,
            "shares": shares,
            "revenue_ttm": revenue,
            "ebit_ttm": ebit,
            "net_income": net_income,
            "ebit_margin": margin,
            "cash": cash,
            "debt": debt,
            "net_debt": net_debt,
            "tax_rate": tax_rate,
            "wacc": req.wacc,
            "perpetual_growth": req.perpetual_growth,
            "inflation": req.inflation,
            "margin_of_safety": req.margin_of_safety,
            "projection": rows,
            "valuation": {
                "enterprise_value": ev, "equity_value": equity,
                "fair_value": fair_value, "entry_price": entry_price,
                "upside": upside, "pv_fcff": pv_fcff,
                "terminal_value": tv, "pv_terminal": pv_tv
            },
            "scenarios": {
                "bear": calculate_dcf(revenue, margin*0.90, da_pct, capex_pct, nwc_pct, tax_rate,
                    max(-0.05, req.revenue_growth_y1-0.04), max(-0.02, req.revenue_growth_y5-0.02),
                    req.wacc+0.02, max(0, req.perpetual_growth-0.01))[1] - debt + cash,
                "base": equity,
                "bull": calculate_dcf(revenue, margin*1.10, da_pct, capex_pct, nwc_pct, tax_rate,
                    req.revenue_growth_y1+0.04, req.revenue_growth_y5+0.01,
                    max(req.wacc-0.01, req.perpetual_growth+0.02), req.perpetual_growth+0.01)[1] - debt + cash
            },
            "monte_carlo": quantiles,
            "tir_nominal": tir,
            "tir_real": real_tir,
            "price_history": price_history,
            "financial_history": hist_fin,
            "source_note": "Dados via Yahoo Finance/yfinance. Confirme contas e períodos nos documentos oficiais da CVM.",
            "updated_at": datetime.now(timezone.utc).isoformat()
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(502, f"Não foi possível analisar {ticker}: {str(e)}")
