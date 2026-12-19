"""Reads and validates the CSV of daily returns."""

import csv
import io

import numpy as np
import pandas as pd

from app.errors import PortfolioError

# With a 95% CVaR, 20 days is the point where the tail holds one full observation.
MIN_OBSERVATIONS = 20


def parse_returns(content: bytes) -> pd.DataFrame:
    """Return a frame with one row per date and one float column per ticker."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise PortfolioError("The file must be a UTF-8 CSV.") from error

    tickers = _read_tickers(text)

    try:
        frame = pd.read_csv(io.StringIO(text), index_col=0, skip_blank_lines=True)
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as error:
        raise PortfolioError("The file could not be read as a CSV.") from error

    if frame.shape[1] != len(tickers):
        raise PortfolioError("Every row must have one value per ticker.")
    frame.columns = tickers

    dates = pd.to_datetime(frame.index, errors="coerce", format="ISO8601")
    if dates.isna().any():
        raise PortfolioError("The first column must contain dates (YYYY-MM-DD).")
    if dates.has_duplicates:
        raise PortfolioError("The file contains repeated dates.")
    frame.index = dates

    try:
        frame = frame.astype(float)
    except ValueError as error:
        raise PortfolioError("Every return must be a number.") from error

    empty = [ticker for ticker in tickers if frame[ticker].isna().all()]
    if empty:
        raise PortfolioError(f"These tickers have no data: {', '.join(empty)}.")

    # Days are only comparable if every asset has a return, so incomplete ones go.
    frame = frame.dropna()
    if len(frame) < MIN_OBSERVATIONS:
        raise PortfolioError(
            f"At least {MIN_OBSERVATIONS} days with data for every ticker are needed; "
            f"the file has {len(frame)}."
        )

    values = frame.to_numpy()
    if not np.isfinite(values).all() or (values < -1).any():
        raise PortfolioError("Returns must be decimals no lower than -1 (0.01 means 1%).")

    return frame.sort_index()


def _read_tickers(text: str) -> list[str]:
    # pandas silently renames repeated columns, so the header is checked first.
    header = next(csv.reader(io.StringIO(text)), [])
    tickers = [name.strip() for name in header[1:]]
    if not tickers or not all(tickers):
        raise PortfolioError("The header must have a date column followed by the tickers.")
    if len(set(tickers)) != len(tickers):
        raise PortfolioError("The header contains repeated tickers.")
    return tickers
