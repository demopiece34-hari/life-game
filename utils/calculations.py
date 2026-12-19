def safe_percent(numerator, denominator):
    return round(100*numerator/denominator,1) if denominator else None

def sum_numeric(records, key):
    values=[]
    for row in records:
        try:
            if row.get(key) not in (None,""): values.append(float(row[key]))
        except (TypeError,ValueError): pass
    return sum(values) if values else None
