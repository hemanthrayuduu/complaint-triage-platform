"""Nine product names that stay the same while CFPB's own names change.

CFPB split, merged and renamed products in August 2023. Newer names go back to where the same complaints were filed in
2019 to 2021, the training years.
"""

PRODUCTS = (
    "card",
    "checking_savings",
    "credit_reporting",
    "debt_collection",
    "money_transfer",
    "mortgage",
    "personal_loan",
    "student_loan",
    "vehicle_loan",
)

_BY_PRODUCT = {
    "Checking or savings account": "checking_savings",
    "Credit card": "card",
    "Credit card or prepaid card": "card",
    "Credit reporting or other personal consumer reports": "credit_reporting",
    "Credit reporting, credit repair services, or other personal consumer reports": "credit_reporting",
    "Debt collection": "debt_collection",
    "Money transfer, virtual currency, or money service": "money_transfer",
    "Mortgage": "mortgage",
    "Payday loan, title loan, or personal loan": "personal_loan",
    "Payday loan, title loan, personal loan, or advance loan": "personal_loan",
    "Prepaid card": "card",
    "Student loan": "student_loan",
    "Vehicle loan or lease": "vehicle_loan",
}
# New in 2023. Credit repair and debt settlement were filed under these products before. The other two (289 complaints)
# had no name of their own, so they go by topic.
_DEBT_OR_CREDIT_MANAGEMENT = {
    "Credit repair services": "credit_reporting",
    "Debt settlement": "money_transfer",
    "Mortgage modification or foreclosure avoidance": "mortgage",
    "Student loan debt relief": "student_loan",
}

# Renamed in 2023 with the same meaning. Issues that are really new, such as "Repossession", keep their own name.
_RENAMED_ISSUES = {
    "Problem with a credit reporting company's investigation into an existing problem": (
        "Problem with a company's investigation into an existing problem"
    ),
}


class UnknownProduct(Exception):
    """CFPB used a name that is not mapped yet."""


def stable(product: str, sub_product: str) -> str:
    if product == "Debt or credit management":
        found = _DEBT_OR_CREDIT_MANAGEMENT.get(sub_product)
    else:
        found = _BY_PRODUCT.get(product)
    if found is None:
        raise UnknownProduct(f"{product!r}, {sub_product!r}")
    return found


def stable_issue(issue: str) -> str:
    return _RENAMED_ISSUES.get(issue, issue)
