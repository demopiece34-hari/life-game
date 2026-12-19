def display_metric(value, suffix=""):
    return "Not recorded" if value is None else f"{value:g}{suffix}"
