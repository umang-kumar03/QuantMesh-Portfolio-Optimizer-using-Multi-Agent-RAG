"""Only explicitly validated, unadjusted uploads can use raw close for returns."""


def price_field(frame):
    if "Price_Basis" in frame and frame["Price_Basis"].eq("Unadjusted").all():
        return "Close"
    return "Adj_Close"
