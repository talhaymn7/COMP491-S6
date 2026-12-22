"""Method P: change-aware data generation (the proposed approach).

1. Digest manifest: for V1 and V2, SHA-256 digests of the data-defining artifacts
   (models, services, views and migration files, hashed in a normalized form: the
   Python syntax tree, so formatting and comments do not change a digest) and of a
   normalized descriptor of every model field (data contract).
2. Diff + classification: fields whose digest changed are mapped to change types
   (value range, null/absent, format, structural); changed code artifacts without a
   field change are classified as code changes (possible semantic change).
3. Targeted generation: small inputs only for the changed elements, built on one
   typical record (the first fixed input of method B).
4. Execution: the same V1 -> V2 -> V1 cycle and the same V1 probe as B and R.

P2 (after the error analysis of the extended testbed) adds two rules and changes nothing else:
- numeric range: min/max validators are part of the field descriptor; a widened range
  produces inputs just outside the V1 range and at the V2 limit (missed case E1);
- code rules: for changed service/view functions, numeric constants of comparisons that
  differ between V1 and V2 are extracted from the syntax tree, together with the model
  fields used in the same condition; boundary values around the old and new constants are
  generated, with the other fields of the condition set to a typical non-empty value
  (missed case E4).

P_VERSION=1 runs the original rules (P1, frozen before the extended testbed); P_VERSION=2
(default) runs P2. Both manifests are protected with a Merkle tree and an Ed25519
signature before any test is generated (manifest_crypto.protect).
"""
import ast
import hashlib
import json
import os
import re

from hypothesis import HealthCheck, find, settings
from hypothesis import strategies as st

from common import RESULTS, V1_DIR, Timer, build_v2, manage, save
from manifest_crypto import new_key, protect
from run_fixed import FIXED_INPUTS, rollback_cycle
from run_random import first_detecting_input
from suite import SCENARIOS

# Hand-written part of the contract: how model fields map to the create API.
# (Method R uses the same knowledge in gen_random.py.)
API_SKIP = {"id", "created_at", "note", "customer_note"}
API_NAME = {"total_amount": "total_tl"}
# One typical, valid record per resource: the first fixed input of that resource.
# (Base testbed: a single resource "order", so this is FIXED_INPUTS[0] as before.)
BASES = {}
for _item in FIXED_INPUTS:
    BASES.setdefault(_item.get("_resource", "order"), dict(_item))
CODE_ARTIFACTS = ["orders/models.py", "orders/services.py", "orders/views.py"]
# Ablation switch: P_TRACK_CODE=0 ignores changes of service/view code (contract fields only).
TRACK_CODE = os.environ.get("P_TRACK_CODE", "1") != "0"
# P_VERSION=1: original rules (P1); 2 (default): P2 with the numeric-range and code-rule rules.
P_VERSION = int(os.environ.get("P_VERSION", "2"))
assert P_VERSION in (1, 2)
TAG = f"P{P_VERSION}" + ("" if TRACK_CODE else "_nocode")
P2_ONLY_KEYS = ("min_value", "max_value")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalized(path):
    text = path.read_text(encoding="utf-8")
    try:
        return ast.dump(ast.parse(text), include_attributes=False).encode()
    except SyntaxError:
        return text.encode()


def manifest(app_dir, work, tag):
    out = work / f"contract_{tag}.json"
    manage(app_dir, "describe_contract", "--out", str(out), check=True)
    fields = json.loads(out.read_text(encoding="utf-8"))["fields"]
    if P_VERSION == 1:  # P1's field descriptor had no numeric range: same digests as the original P1
        fields = {k: {a: v for a, v in d.items() if a not in P2_ONLY_KEYS} for k, d in fields.items()}
    migrations = sorted(f"orders/migrations/{p.name}" for p in (app_dir / "orders" / "migrations").glob("0*.py"))
    m = {
        "artifacts": {f: sha256(normalized(app_dir / f)) for f in CODE_ARTIFACTS + migrations},
        "fields": {name: sha256(json.dumps(d, sort_keys=True).encode()) for name, d in fields.items()},
    }
    m["manifest_sha256"] = sha256(json.dumps(m, sort_keys=True).encode())
    (work / f"manifest_{tag}.json").write_text(json.dumps(m, indent=1, sort_keys=True), encoding="utf-8")
    return m, fields


def classify(m1, f1, m2, f2):
    changes = []
    for name in sorted(set(f1) | set(f2)):
        a, b = f1.get(name), f2.get(name)
        if a is None:
            not_null = not b["null"] and not b["db_default"]
            changes.append({"field": name, "type": "structural_add_not_null" if not_null else "structural_add_nullable",
                            "descriptor": b})
            continue
        if b is None:
            changes.append({"field": name, "type": "structural_remove"})
            continue
        if m1["fields"][name] == m2["fields"][name]:
            continue
        found = False
        new_choices = sorted(set(b["choices"] or []) - set(a["choices"] or []))
        if new_choices:
            changes.append({"field": name, "type": "value_range_choices", "values": new_choices}); found = True
        if (a["max_length"] or 0) < (b["max_length"] or 0):
            changes.append({"field": name, "type": "value_range_length",
                            "v1_max": a["max_length"], "v2_max": b["max_length"]}); found = True
        if not a["null"] and b["null"]:
            changes.append({"field": name, "type": "null_absent"}); found = True
        if a["regex"] != b["regex"]:
            changes.append({"field": name, "type": "format", "v1": a["regex"], "v2": b["regex"]}); found = True
        # P2: widened numeric range (MinValueValidator / MaxValueValidator)
        if P_VERSION >= 2 and a.get("max_value") is not None and (b.get("max_value") is None or b["max_value"] > a["max_value"]):
            changes.append({"field": name, "type": "value_range_numeric", "side": "max",
                            "v1": a["max_value"], "v2": b.get("max_value")}); found = True
        if P_VERSION >= 2 and a.get("min_value") is not None and (b.get("min_value") is None or b["min_value"] < a["min_value"]):
            changes.append({"field": name, "type": "value_range_numeric", "side": "min",
                            "v1": a["min_value"], "v2": b.get("min_value")}); found = True
        if a["type"] != b["type"] or a["column"] != b["column"]:
            changes.append({"field": name, "type": "structural_type"}); found = True
        if not found:
            changes.append({"field": name, "type": "other_field_change"})
    code = [f for f in ("orders/services.py", "orders/views.py") if m1["artifacts"].get(f) != m2["artifacts"].get(f)]
    if code and TRACK_CODE:
        changes.append({"field": None, "type": "code_change", "files": code})
    new_migrations = sorted(set(m2["artifacts"]) - set(m1["artifacts"]))
    return changes, new_migrations


def _functions(path):
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return {}
    return {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _conditions(func):
    """(numeric constants, attribute names) of every if/while/assert/ternary condition in a function."""
    out = []
    for node in ast.walk(func):
        test = getattr(node, "test", None)
        if test is None:
            continue
        consts = {c.value for cmp in ast.walk(test) if isinstance(cmp, ast.Compare)
                  for c in ast.walk(cmp) if isinstance(c, ast.Constant)
                  and isinstance(c.value, (int, float)) and not isinstance(c.value, bool)}
        attrs = {a.attr for a in ast.walk(test) if isinstance(a, ast.Attribute)}
        if consts:
            out.append((consts, attrs))
    return out


def _resource(key):
    return key.split(".", 1)[0] if "." in key else "order"


def code_rules(v1_dir, v2_dir, fields):
    """P2: changed comparison constants in changed service/view functions, mapped to model fields."""
    changes = []
    for rel in ("orders/services.py", "orders/views.py"):
        fn1, fn2 = _functions(v1_dir / rel), _functions(v2_dir / rel)
        for name in sorted(set(fn1) & set(fn2)):
            if ast.dump(fn1[name]) == ast.dump(fn2[name]):
                continue
            c1, c2 = _conditions(fn1[name]), _conditions(fn2[name])
            k1 = set().union(*[c for c, _ in c1]) if c1 else set()
            k2 = set().union(*[c for c, _ in c2]) if c2 else set()
            changed = (k1 ^ k2)
            if not changed:
                continue
            for consts, attrs in c1 + c2:
                if not consts & changed:
                    continue
                keys = [k for k in fields if k.split(".")[-1] in attrs]
                numeric = [k for k in keys if fields[k]["type"] in ("IntegerField", "PositiveIntegerField",
                                                                    "BigIntegerField", "FloatField", "DecimalField")]
                if not numeric:
                    continue
                changes.append({"field": numeric[0], "type": "code_rule_constant", "where": f"{rel}:{name}",
                                "constants": sorted(consts & changed),
                                "other_fields": sorted(k for k in keys if k != numeric[0]
                                                       and _resource(k) == _resource(numeric[0]))})
    seen, unique = set(), []
    for c in changes:
        k = json.dumps(c, sort_keys=True)
        if k not in seen:
            seen.add(k)
            unique.append(c)
    return unique


def typical_value(resource, field_name):
    """A non-empty value of the field taken from the fixed inputs of the resource."""
    for item in FIXED_INPUTS:
        if item.get("_resource", "order") == resource and item.get(field_name):
            return item[field_name]
    return "P"


def fill(n):
    return "P" * n


def format_example(v1_patterns, v2_patterns):
    """Smallest value valid for the V2 format but rejected by the V1 format."""
    if not v2_patterns:
        return "x"
    for pat in v2_patterns:
        try:
            return find(st.from_regex(pat, fullmatch=True),
                        lambda s: not any(re.search(p, s) for p in v1_patterns),
                        settings=settings(database=None, max_examples=2000,
                                          suppress_health_check=list(HealthCheck)))
        except Exception:
            continue
    return None


def generate(changes):
    out = []

    def add(resource, why, override=None, drop=None):
        item = dict(BASES[resource])
        item.update(override or {})
        if drop:
            item.pop(drop, None)
        out.append({"why": why, "input": item})

    for c in changes:
        key, t = c["field"], c["type"]
        # Field keys are "<resource>.<field>" in the extended testbed and "<field>" in the base one.
        r, f = key.split(".", 1) if key and "." in key else ("order", key)
        name = API_NAME.get(f, f) if f else None
        in_api = f is not None and f not in API_SKIP
        if t == "value_range_choices":
            for v in c["values"]:
                add(r, f"{key}: value {v!r} unknown to V1", {name: v})
        elif t == "value_range_length":
            add(r, f"{key}: length {c['v1_max'] + 1} > V1 limit {c['v1_max']}", {name: fill(c["v1_max"] + 1)})
            add(r, f"{key}: maximum V2 length {c['v2_max']}", {name: fill(c["v2_max"])})
        elif t == "value_range_numeric":
            step = 1 if c["side"] == "max" else -1
            add(r, f"{key}: {c['v1'] + step} outside V1 {c['side']} {c['v1']}", {name: c["v1"] + step})
            if c["v2"] is not None:
                add(r, f"{key}: V2 {c['side']} limit {c['v2']}", {name: c["v2"]})
        elif t == "code_rule_constant":
            others = {}
            for k in c["other_fields"]:
                of = k.split(".")[-1]
                if of not in API_SKIP:
                    others[API_NAME.get(of, of)] = typical_value(r, API_NAME.get(of, of))
            for const in c["constants"]:
                for v in (const - 1, const + 1):
                    add(r, f"{key}: {v} next to the changed constant {const} in {c['where']}", {**others, name: v})
        elif t == "null_absent":
            add(r, f"{key}: null", {name: None})
            add(r, f"{key}: absent", drop=name)
        elif t == "format":
            value = format_example(c["v1"], c["v2"])
            if value is not None:
                add(r, f"{key}: V2 format {value!r} rejected by V1 format", {name: value})
        elif t in ("structural_add_not_null", "structural_add_nullable"):
            if in_api:
                d = c["descriptor"]
                add(r, f"{key}: new field with a value", {name: fill(min(d["max_length"] or 8, 8))})
                add(r, f"{key}: new field absent", drop=name)
            else:
                add(r, f"{key}: new field (not in API), typical record")
        elif t == "code_change":
            # A code change cannot be mapped to a field: one typical record per resource
            # (the base testbed has one resource, so this is one record as before).
            for res in BASES:
                add(res, f"code_change ({', '.join(c['files'])}): typical record with non-zero values")
        else:  # structural_remove, structural_type, other_field_change
            add(r, f"{t} ({key}): typical record with non-zero values")

    seen, unique = set(), []
    for g in out:
        k = json.dumps(g["input"], sort_keys=True)
        if k not in seen:
            seen.add(k)
            unique.append(g)
    return unique


def main():
    rows = []
    key_dir = RESULTS / "work" / TAG
    key_dir.mkdir(parents=True, exist_ok=True)
    key, pub = new_key(key_dir)
    for s in SCENARIOS:
        work = RESULTS / "work" / TAG / s["id"]
        work.mkdir(parents=True, exist_ok=True)
        with Timer() as total:
            with Timer() as analysis:
                app_v2 = build_v2(s)
                m1, f1 = manifest(V1_DIR, work, "v1")
                m2, f2 = manifest(app_v2, work, "v2")
                # sign both manifests and verify them before any test is generated
                integrity = protect(m1, m2, s["id"], key, pub, work)
                changes, new_migrations = classify(m1, f1, m2, f2)
                if TRACK_CODE and P_VERSION >= 2:
                    changes += code_rules(V1_DIR, app_v2, {**f1, **f2})
                generated = generate(changes)
            (work / "generated.json").write_text(json.dumps(generated, ensure_ascii=False, indent=1), encoding="utf-8")
            probe, rejected, timings = rollback_cycle(s, FIXED_INPUTS, [g["input"] for g in generated], TAG)
        written_v2 = json.loads((work / "out_v2.json").read_text(encoding="utf-8"))
        row = {
            "scenario": s["id"], "category": s["category"], "truth": s["rollback_incompatible"],
            "p_version": P_VERSION, "P_detected": bool(probe["findings"]),
            "changes": changes, "change_types": sorted({c["type"] for c in changes}),
            "new_migrations": new_migrations,
            "manifest_v1": m1["manifest_sha256"], "manifest_v2": m2["manifest_sha256"],
            "integrity": integrity,
            "inputs_generated": len(generated), "why": [g["why"] for g in generated],
            "first_detecting_input": first_detecting_input(probe, written_v2),
            "finding_steps": sorted({x["step"] for x in probe["findings"]}),
            "findings": probe["findings"][:10], "rejected_by_v2": len(rejected),
            "seconds_analysis": round(analysis.seconds, 2), "seconds": round(total.seconds, 2),
        }
        rows.append(row)
        print(f"{s['id']:<24} truth={s['rollback_incompatible']!s:<5} detected={row['P_detected']!s:<5} "
              f"changes={row['change_types']} inputs={len(generated)} first={row['first_detecting_input']} "
              f"rejected={len(rejected)} ({total.seconds:.1f}s, analysis {analysis.seconds:.1f}s) "
              f"leaves={integrity['leaves_v2']} changed_leaves={len(integrity['changed_leaves'])} "
              f"proofs_ok={integrity['proofs_verified']} tamper={integrity['tamper']} "
              f"sign={integrity['ms_sign']}ms verify={integrity['ms_verify']}ms")
    save(f"P{P_VERSION}_change_aware" + ("" if TRACK_CODE else "_nocode") + ".json", rows)


if __name__ == "__main__":
    main()
