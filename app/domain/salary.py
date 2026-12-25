"""解析明确的人民币月薪，保留无法参与统计的原文和原因。"""

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class SalaryParseResult:
    raw_text: str
    status: str
    reason: str
    currency: str | None = None
    currency_basis: str | None = None
    period: str | None = None
    lower_yuan: float | None = None
    upper_yuan: float | None = None
    period_basis: str | None = None
    salary_months: int | None = None


NUMBER = r"\d{1,8}(?:\.\d{1,2})?"

AMOUNT_PATTERN = re.compile(
    rf"(?P<low>{NUMBER})"
    r"(?P<low_unit>k|千|万|元)?"
    rf"(?:-(?P<high>{NUMBER})"
    r"(?P<high_unit>k|千|万|元)?)?"
)

CURRENCY_PREFIX = re.compile(r"^(?:人民币|rmb|cny|¥)")
CURRENCY_SUFFIX = re.compile(r"(?:人民币|rmb|cny)$")

FACTORS = {
    "": Decimal("1"),
    "元": Decimal("1"),
    "k": Decimal("1000"),
    "千": Decimal("1000"),
    "万": Decimal("10000"),
}


def excluded(raw_text: str, reason: str) -> SalaryParseResult:
    return SalaryParseResult(
        raw_text=raw_text,
        status="excluded",
        reason=reason,
    )


def parse_monthly_salary(
    text: str,
    *,
    assume_cny: bool = False,
    assume_monthly: bool = False,
) -> SalaryParseResult:
    """解析单值或区间月薪。

    只有确认数据集未标币种的薪资采用人民币口径时，
    才允许设置 assume_cny=True。

    不将年薪、日薪或“13薪”等结构换算为月薪。
    """
    raw_text = text

    value = unicodedata.normalize("NFKC", text).lower()
    value = re.sub(r"\s+", "", value)

    for separator in ("—", "–", "－", "~", "至"):
        value = value.replace(separator, "-")

    if not value:
        return excluded(raw_text, "empty")

    if value in {"面议", "薪资面议", "保密", "薪资保密"}:
        return excluded(raw_text, "negotiable")

    if re.search(
        r"美元|美金|usd|\$|欧元|eur|€|港币|港元|hkd|"
        r"日元|jpy|英镑|gbp|£|澳元|aud|加元|cad",
        value,
    ):
        return excluded(raw_text, "unsupported_currency")

    if re.search(r"年薪|/年|每年|年收入", value):
        return excluded(raw_text, "annual_salary")

    if re.search(r"日薪|/天|/日|每天|每日", value):
        return excluded(raw_text, "daily_salary")

    if re.search(r"时薪|/小时|/时|每小时", value):
        return excluded(raw_text, "hourly_salary")

    # 单独保留“13薪”等信息，不用于换算月薪。
    salary_months = None
    months_match = re.search(r"[·•.](\d{1,2})薪$", value)

    if months_match:
        salary_months = int(months_match.group(1))

        if salary_months < 1:
            return excluded(raw_text, "invalid_salary_months")

        value = value[:months_match.start()]

    # 其他复杂发薪结构暂不猜测。
    if "薪" in value.replace("月薪", ""):
        return excluded(raw_text, "salary_structure_not_supported")

    if "面议" in value or "保密" in value:
        return excluded(raw_text, "ambiguous_text")

    explicit_cny = bool(
        CURRENCY_PREFIX.search(value)
        or CURRENCY_SUFFIX.search(value)
        or "元" in value
    )

    # 支持“人民币月薪10000”和“月薪人民币10000”。
    value = CURRENCY_PREFIX.sub("", value)

    period_basis = "explicit"

    if value.startswith("月薪"):
        amount_text = value[2:]
    elif value.endswith("/月"):
        amount_text = value[:-2]
    elif value.endswith("每月"):
        amount_text = value[:-2]
    elif assume_monthly:
        # 仅接受有金额倍率单位的完整写法，如10-15K。
        # 单独的“10000”仍不猜测。
        candidate = CURRENCY_SUFFIX.sub("", value)
        amount_match = AMOUNT_PATTERN.fullmatch(candidate)

        if not amount_match or not (
            amount_match["low_unit"]
            or amount_match["high_unit"]
        ):
            return excluded(raw_text, "missing_monthly_unit")

        amount_text = candidate
        period_basis = "dataset_default"
    else:
        return excluded(raw_text, "missing_monthly_unit")

    amount_text = CURRENCY_PREFIX.sub("", amount_text)
    amount_text = CURRENCY_SUFFIX.sub("", amount_text)

    if not explicit_cny and not assume_cny:
        return excluded(raw_text, "currency_unspecified")

    match = AMOUNT_PATTERN.fullmatch(amount_text)

    if match is None:
        return excluded(raw_text, "unsupported_format")

    low = Decimal(match["low"])
    high_text = match["high"]

    low_unit = match["low_unit"] or ""
    high_unit = match["high_unit"] or ""

    if high_text is None:
        lower = low * FACTORS[low_unit]
        upper = lower
    else:
        # “10-15K”中的左侧10，沿用右侧K单位。
        if not low_unit:
            low_unit = high_unit

        # “10K-15”右侧单位不明确，不猜测为15K。
        if low_unit in {"k", "千", "万"} and not high_unit:
            return excluded(raw_text, "ambiguous_amount_unit")

        lower = low * FACTORS[low_unit]
        upper = Decimal(high_text) * FACTORS[high_unit]

    if lower <= 0 or upper <= 0:
        return excluded(raw_text, "non_positive_amount")

    if lower > upper:
        return excluded(raw_text, "reversed_range")

    return SalaryParseResult(
        raw_text=raw_text,
        status="parsed",
        reason=(
            "explicit_monthly_amount"
            if period_basis == "explicit"
            else "dataset_default_monthly_amount"
        ),
        currency="CNY",
        currency_basis=(
            "explicit" if explicit_cny else "dataset_default"
        ),
        period="month",
        lower_yuan=float(lower),
        upper_yuan=float(upper),
        period_basis=period_basis,
        salary_months=salary_months,
    )