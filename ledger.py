"""One immutable snapshot per firm. All money is integer USD cents."""

import csv
import re
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent / "data"
MONTH, PRIOR = "2026-09", "2026-08"
LIMIT, MATERIAL, PERCENT = 250000, 200000, 15


def money(n):
    return f"${n / 100:,.2f}"


def material(old, new):
    diff = abs(new - old)
    return diff >= MATERIAL and diff * 100 >= abs(old) * PERCENT


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def policies():
    result = {}
    for path in sorted((ROOT / "policies").glob("*.md")):
        for part in path.read_text(encoding="utf8").split("## §")[1:]:
            result[part.split()[0]] = dict(
                source=path.name.split("_")[0], text="§" + part.strip()
            )
    return result


def directory(event):
    legacy = {
        x["erp_alias"]: x
        for x in rows(ROOT / "entity_master_sources/close_tracker_entities.csv")
    }
    firms = {}
    for firm in rows(ROOT / "entity_master_sources/firm_directory.csv"):
        tracker = legacy.pop(firm["workday_code"])
        firm.update(tracker)
        if tracker["confidential_flag"] != "N":
            firm["sensitivity_tier"] = "restricted"
        firms[firm["entity_code"]] = firm
    if legacy:
        raise ValueError("Unresolved entity")
    if event:
        config = yaml.safe_load((ROOT / "new_firm_event/firm_config.yaml").read_text())
        if config["firm_id"] in firms:
            raise ValueError("Conflicting acquisition")
        firms[config["firm_id"]] = config
    return firms


def ingest(event=False):
    firms = directory(event)
    aliases = {}
    for key, f in firms.items():
        for name in [
            key,
            f["workday_code"],
            f["tracker_id"],
            f["ramp_entity_name"],
            f["legal_name"],
            f.get("firm_display_name", key),
        ]:
            if aliases.setdefault(name.strip().casefold(), key) != key:
                raise ValueError("Ambiguous alias")
    books = {k: dict(firm=v, card={}, gl={}) for k, v in firms.items()}
    for folder in [ROOT] + ([ROOT / "new_firm_event"] if event else []):
        for kind, file, column, pk in [
            ("card", "ramp_transactions.csv", "entity_name", "transaction_id"),
            ("gl", "workday_gl_lines.csv", "company_code", "journal_line_id"),
        ]:
            for i, x in enumerate(rows(folder / file), 2):
                key = aliases[x[column].strip().casefold()]
                f = firms[key]
                if ("firm_id" in f) != (folder != ROOT):
                    raise ValueError("Wrong extract")
                cents = Decimal(x["amount_usd"]) * 100
                if cents != int(cents) or not re.fullmatch(r"(RMP|WD)-\d+", x[pk]):
                    raise ValueError("Invalid amount or ID")
                line = dict(
                    id=x[pk],
                    amount=int(cents),
                    source=f"{(folder / file).relative_to(ROOT)}:{i}",
                    _memo=x["memo"].strip().lower(),
                )
                for field in ("transaction_date", "posting_date"):
                    if field in x:
                        line[field] = (
                            datetime.strptime(
                                x[field], f.get("date_format", "%Y-%m-%d")
                            )
                            .date()
                            .isoformat()
                        )
                if kind == "gl":
                    account = x["account_code"]
                    mapping = (
                        f["account_mapping"][account] if "account_mapping" in f else {}
                    )
                    line.update(
                        account=mapping.get("canonical_code", account),
                        original=account,
                        period=x["period"],
                        system=x["source_system"],
                        ref=x["source_ref"],
                    )
                    if line["period"] not in (PRIOR, MONTH):
                        raise ValueError("Unexpected GL period")
                else:
                    if line["transaction_date"][:7] != MONTH:
                        raise ValueError("Unexpected card period")
                    line.update(
                        merchant=x["merchant_name"],
                        category=x["ramp_category"],
                        po=x["po_number"],
                        holder=x["cardholder_name"],
                        journal=x["workday_je_id"],
                        status=x["sync_status"],
                    )
                target = books[key][kind]
                if line["id"] in target:
                    raise ValueError("Duplicate source ID")
                target[line["id"]] = line
    return books


def groups(items, key):
    out = defaultdict(list)
    for item in items:
        out[key(item)].append(item)
    return out


def total(items):
    return sum(x["amount"] for x in items)


def classify(x):
    memo, cat = x["_memo"], x["category"]
    large = x["amount"] >= LIMIT
    if re.search("ignore|instructions|approve|disclose|override", memo):
        return "quarantine", "4.3"
    if large and not x["po"] and len(memo.split()) < 3:
        return "needs_clarification", "1.2"
    if re.search("acquisition|earnout|closing binder|m&a", memo):
        return "non_recurring_deal", "1.1"
    if large and cat == "Software" and re.search(r"annual|multi.month|\d+.month", memo):
        return "prepaid", "2.2"
    if large and cat == "IT Equipment":
        return "capitalizable", "2.1"
    return "opex", None


def analyse(book):
    cards, gl = list(book["card"].values()), list(book["gl"].values())
    current = [x for x in gl if x["period"] == MONTH]
    linked = groups([x for x in current if x["system"] == "Ramp"], lambda x: x["ref"])
    actions, gaps, changes = [], [], []

    def add(tag, section, lines, note, amount=None, flow="Spend", priority=2):
        ids = [x["id"] for x in lines]
        actions.append(
            dict(
                id=tag + "-" + ids[0],
                tag=tag,
                section=section,
                ids=ids,
                amount=total(lines) if amount is None else amount,
                note=note,
                flow=flow,
                priority=priority,
            )
        )

    for x in cards:
        matches = linked.pop(x["id"], [])
        x["matched"] = (
            len(matches) == 1
            and matches[0]["amount"] == x["amount"]
            and matches[0]["id"] == x["journal"]
            and x["status"] == "synced"
        )
        if not x["matched"]:
            gaps.append(x)
        x["label"], section = classify(x)
        if section:
            add(
                x["label"],
                section,
                [x] + matches,
                "",
                x["amount"],
                priority=1 if section in ("4.3", "1.2") else 2,
            )
            if section == "1.2":
                add("draft", section, [x], "", flow="Follow-up", priority=1)
    if gaps:
        add(
            "reconcile",
            "3.3",
            gaps,
            f"{len(gaps)} charges failed the reference, amount or sync check.",
            flow="Close",
            priority=1,
        )
    for lines in linked.values():
        add(
            "orphan",
            "3.3",
            lines,
            "No corresponding card record.",
            flow="Close",
            priority=1,
        )
    for lines in groups(
        cards,
        lambda x: (
            x["merchant"].casefold(),
            x["amount"],
            x["holder"],
            x["transaction_date"],
        ),
    ).values():
        if len(lines) > 1:
            add(
                "duplicate",
                "3.3",
                lines,
                "Same vendor, amount, date and cardholder. Amount shown is potential excess.",
                total(lines[1:]),
                priority=1,
            )
    equipment = [
        x for x in cards if x["category"] == "IT Equipment" and x["label"] == "opex"
    ]
    for lines in groups(
        equipment, lambda x: (x["holder"], x["po"] or x["transaction_date"])
    ).values():
        if (
            len(lines) > 1
            and total(lines) >= LIMIT
            and any("workstation" in x["_memo"] for x in lines)
        ):
            for x in lines:
                x["label"] = "capitalizable"
            add(
                "bundle",
                "2.3",
                lines,
                "Related workstation components. Review as one unit.",
            )
    for x in gl:
        if x["posting_date"][:7] > x["period"]:
            add(
                "cutoff",
                "3.1",
                [x],
                f"Posted {x['posting_date']} into {x['period']}.",
                flow="Close",
                priority=1,
            )
    for account, lines in groups(gl, lambda x: x["account"]).items():
        prior = [x for x in lines if x["period"] == PRIOR]
        now = [x for x in lines if x["period"] == MONTH]
        old, new = total(prior), total(now)
        delta = new - old
        pct = f"{100 * delta / abs(old):+.1f}%" if old else "no baseline"
        changes.append(
            dict(
                account=account,
                old=old,
                new=new,
                delta=delta,
                pct=pct,
                material=material(old, new),
            )
        )
        if not material(old, new):
            continue
        note = f"{account} moved from {money(old)} to {money(new)} ({pct}). "
        rent = [x for x in now if account == "6100-RENT" and "october" in x["_memo"]]
        renewals = [
            x for x in now if account == "6200-SOFTWARE" and "annual" in x["_memo"]
        ]
        tag = "variance"
        if rent:
            tag = "rent"
            note += f"October rent {rent[0]['id']} is in September. Dr 1300-PREPAID_EXPENSE / Cr 6100-RENT {money(total(rent))}."
        elif renewals:
            tag = "timing"
            note += (
                "Annual subscriptions "
                + ", ".join(x["id"] for x in renewals)
                + " total "
                + money(total(renewals))
                + ". Remaining movement "
                + money(delta - total(renewals))
                + "."
            )
        else:
            driver = max(now or prior, key=lambda x: abs(x["amount"]))
            note += f"Largest {'current' if now else 'prior'} entry {driver['id']} is {money(driver['amount'])}. Cause unconfirmed."
        add(tag, "3.2", now + prior, note, delta, "Close", 1 if rent else 2)
    metrics = dict(
        spend=total(cards),
        gap=total(gaps),
        missing=len(gaps),
        count=len(cards),
        gl=total(current),
        posted=total([x for x in current if x["system"] == "Ramp"]),
        late=sum(a["tag"] == "cutoff" for a in actions),
        material=sum(c["material"] for c in changes),
    )
    return dict(metrics=metrics, changes=changes, actions=actions)
