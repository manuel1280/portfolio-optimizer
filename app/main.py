from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel

from app.errors import PortfolioError
from app.optimizer import optimize_portfolio
from app.returns import parse_returns

MAX_FILE_BYTES = 10 * 1024 * 1024

app = FastAPI(
    title="Portfolio optimizer",
    description="Maximizes historical return under a limit on tail risk (95% CVaR).",
    version="1.0.0",
)


class PortfolioResponse(BaseModel):
    optimal_portfolio: dict[str, float]


@app.exception_handler(PortfolioError)
def portfolio_error(_: Request, error: PortfolioError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(error)})


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/docs")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# A plain `def` runs in a worker thread, so a long solve does not block other requests.
@app.post("/optimize-portfolio")
def optimize(
    file: Annotated[UploadFile, File(description="CSV: dates in rows, tickers in columns")],
    risk_level: Annotated[
        float,
        Form(
            gt=0,
            allow_inf_nan=False,
            description="Maximum CVaR relative to equal weights: 1.0 allows the same, 0.8 allows 20% less",
        ),
    ],
    max_weight: Annotated[
        float,
        Form(gt=0, le=1, allow_inf_nan=False, description="Maximum weight per asset, 0 to 1"),
    ],
) -> PortfolioResponse:
    content = file.file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="The file must be 10 MB or smaller.")

    returns = parse_returns(content)
    return PortfolioResponse(optimal_portfolio=optimize_portfolio(returns, risk_level, max_weight))
