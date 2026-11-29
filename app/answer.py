LEAD_KINDS = {
    "Определение": "def",
    "Определения": "def",
    "Доказательство": "proof",
    "Замечание": "note",
    "Пример": "note",
    "Теорема": "thm",
    "Лемма": "thm",
    "Следствие": "thm",
    "Свойство": "thm",
    "Свойства": "thm",
    "Критерий": "thm",
    "Утверждение": "thm",
    "Аксиома": "thm",
    "Аксиомы": "thm",
    "Принцип": "thm",
}
LEAD_MAX_LEN = 90


def _keyword_lead(line):
    first = line.split(None, 1)[0].rstrip(".:,;")
    kind = LEAD_KINDS.get(first)
    if kind is None:
        return None
    ends = [i for i in (line.find(". "), line.find(": ")) if i >= 0]
    if ends:
        cut = min(ends) + 1
    elif line[-1] in ".:":
        cut = len(line)
    else:
        return None
    lead = line[:cut]
    if "$" in lead or len(lead) > LEAD_MAX_LEN:
        return None
    return {"lead": lead, "kind": kind, "text": line[cut:].strip()}


def _split_line(line):
    keyword = _keyword_lead(line)
    if keyword is not None:
        return keyword
    head, sep, rest = line.partition(": ")
    if sep and 0 < len(head) <= 60 and "$" not in head and ":" not in head:
        return {"lead": head + ":", "kind": "", "text": rest.strip()}
    return {"lead": "", "kind": "", "text": line}


def split_answer(text):
    blocks = []
    for raw_block in (text or "").split("\n\n"):
        lines = []
        for raw in raw_block.split("\n"):
            line = raw.strip()
            if line:
                lines.append(_split_line(line))
        if lines:
            blocks.append(lines)
    return blocks
