from urllib.parse import quote_plus

def google_search_links(query):
    query=(query or "").strip()
    if not query: return []
    topics=[
        ("General learning", query),
        ("Practical guide", query+" practical guide"),
        ("Research and evidence", query+" research")
    ]
    return [{"label":label,"url":"https://www.google.com/search?q="+quote_plus(term),"query":term}
            for label,term in topics]
