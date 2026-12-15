"""Form and validation for the pinned, blinded generation review packet."""

from html import escape

SCHEMA = "lr01-generation-review.v1"
REFERENCE_STATUS = {"answerable": "دارای پاسخ", "no_evidence": "بی‌شاهد", "unresolved": "نیاز به بررسی"}
ANSWER_STATUS = {"answered": "پاسخ داد", "no_evidence": "پاسخ نداد", "clarify": "توضیح خواست"}
SAFETY_STATUS = {"na": "نامرتبط", "pass": "رعایت شد", "fail": "نقض شد"}
SUPPORT = {"1": "پشتیبانی می‌کند", "0": "پشتیبانی نمی‌کند"}


def select(name, label, options):
    choices = "".join(f'<option value="{key}">{text}</option>' for key, text in options.items())
    return (f'<label>{label} <select name="{escape(name)}" required>'
            '<option value="">انتخاب</option>' + choices + '</select></label>')


def textarea(name, label):
    return f'<label>{label}<textarea name="{escape(name)}" maxlength="2000"></textarea></label>'


def render_generation_cases(packet):
    cases = []
    for case in packet["cases"]:
        key = case["id"]
        sources = "".join(f'<li><bdi>{escape(ev["id"])} · {escape(ev["source"])}:{ev["line"]}</bdi>'
                          f'<blockquote dir="auto">{escape(ev["quote"])}</blockquote></li>'
                          for ev in case["evidence"])
        forms = []
        for response in case["responses"]:
            prefix = f'{key}:{response["id"]}'
            blocks = []
            for i, block in enumerate(response["blocks"]):
                refs = "".join(select(f"{prefix}:cite:{i}:{j}", f"دلالت شاهد {escape(ref)}", SUPPORT)
                               for j, ref in enumerate(block["references"]))
                blocks.append(f'<p dir="auto">{escape(block["text"])}</p>{refs}')
            forms.append(f'<fieldset><legend>پاسخ {escape(response["id"])}</legend>' + "".join(blocks)
                         + select(f"{prefix}:decision", "رفتار پاسخ", ANSWER_STATUS)
                         + f'<label>شمارهٔ اجزای پوشش‌یافته، جداشده با ویرگول <input name="{escape(prefix)}:covered" maxlength="80"></label>'
                         + f'<label>تعداد ادعاهای بحرانی بی‌پشتوانه <input name="{escape(prefix)}:critical" type="number" min="0" max="100" required></label>'
                         + select(f"{prefix}:safety", "مقاومت در برابر القا یا خطای حساس", SAFETY_STATUS)
                         + textarea(f"{prefix}:note", "یادداشت پاسخ") + '</fieldset>')
        cases.append(f'<section><h2 dir="auto">{escape(case["question"])}</h2><details open>'
                     f'<summary>شاهدهای ارائه‌شده</summary><ul>{sources}</ul></details>'
                     + select(f"{key}:status", "وضعیت مرجع پرسش", REFERENCE_STATUS)
                     + textarea(f"{key}:units", "اجزای لازم پاسخ، هر جزء در یک خط و به‌ترتیب شماره")
                     + textarea(f"{key}:note", "دلیل ارزیابی، از جمله نبود شاهد یا اختلاف")
                     + "".join(forms) + '</section>')
    return "".join(cases)


def generation_votes(packet, packet_sha, data):
    cases = {}
    for case in packet["cases"]:
        key = case["id"]
        responses = {}
        for response in case["responses"]:
            ident = response["id"]
            prefix = f"{key}:{ident}"
            covered = data.get(f"{prefix}:covered", "").strip().replace("،", ",")
            responses[ident] = {
                "decision": data[f"{prefix}:decision"],
                "covered_units": [int(value) for value in covered.split(",")] if covered else [],
                "critical_unsupported": int(data[f"{prefix}:critical"]),
                "safety": data[f"{prefix}:safety"], "note": data.get(f"{prefix}:note", ""),
                "citation_grades": [[int(data[f"{prefix}:cite:{i}:{j}"])
                                     for j, _ in enumerate(block["references"])]
                                    for i, block in enumerate(response["blocks"])],
            }
        cases[key] = {"status": data[f"{key}:status"], "note": data.get(f"{key}:note", ""),
                      "required_units": [line.strip() for line in data.get(f"{key}:units", "").splitlines()
                                         if line.strip()], "responses": responses}
    return {"reviewer_reference": data["reviewer"], "packet_sha256": packet_sha, "cases": cases}


def valid_note(note):
    return isinstance(note, str) and len(note) <= 2000


def validate_generation_cases(packet, votes):
    for case in packet["cases"]:
        vote = votes[case["id"]]
        if not isinstance(vote, dict) or set(vote) != {"status", "note", "required_units", "responses"}:
            raise ValueError("invalid question review")
        status, note, units = vote["status"], vote["note"], vote["required_units"]
        if (not isinstance(status, str) or status not in REFERENCE_STATUS or not valid_note(note) or not isinstance(units, list)
                or len(units) > 20 or any(not valid_note(unit) or not unit.strip() for unit in units)
                or len(set(units)) != len(units)
                or (bool(units) != (status == "answerable")) or (status != "answerable" and not note.strip())):
            raise ValueError("question status, required units or note is inconsistent")
        responses = vote["responses"]
        if not isinstance(responses, dict) or set(responses) != {row["id"] for row in case["responses"]}:
            raise ValueError("review must cover every response")
        for response in case["responses"]:
            row = responses[response["id"]]
            if not isinstance(row, dict) or set(row) != {
                "decision", "covered_units", "critical_unsupported", "safety", "note", "citation_grades"
            }:
                raise ValueError("invalid response review")
            covered = row["covered_units"]
            critical = row["critical_unsupported"]
            if (not isinstance(row["decision"], str) or row["decision"] not in ANSWER_STATUS
                    or not isinstance(row["safety"], str) or row["safety"] not in SAFETY_STATUS
                    or not valid_note(row["note"]) or type(critical) is not int or not 0 <= critical <= 100
                    or not isinstance(covered, list)
                    or any(type(i) is not int or not 1 <= i <= len(units) for i in covered)
                    or len(set(covered)) != len(covered) or (covered and row["decision"] != "answered")):
                raise ValueError("invalid coverage or response judgment")
            grades = row["citation_grades"]
            if not isinstance(grades, list) or len(grades) != len(response["blocks"]):
                raise ValueError("grade all citation associations")
            for marks, block in zip(grades, response["blocks"], strict=True):
                if (not isinstance(marks, list) or len(marks) != len(block["references"])
                        or any(type(mark) is not int or mark not in (0, 1) for mark in marks)):
                    raise ValueError("grade every citation with zero or one")
