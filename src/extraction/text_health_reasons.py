import pandas as pd


df = pd.read_csv("reports/text_health_v1.csv")
bad = df[df.status == "bad"].copy()


def why(r):
    if r["mixed"] > 0.03 and r["known"] >= 0.6:
        return "mixed_case_only"
    if r["known"] < 0.6 and r["mixed"] <= 0.03:
        return "low_known_only"
    return "both"


bad["reason"] = bad.apply(why, axis=1)
print(bad.pivot_table(index="source", columns="reason", values="page",
                      aggfunc="count", fill_value=0))

shuffled = bad.sample(frac=1, random_state=42)
parts = [shuffled[shuffled.reason == k].head(7)
         for k in ("mixed_case_only", "low_known_only", "both")]
out = pd.concat(parts)[["source", "page", "words", "known", "mixed", "reason"]]
out["human_label"] = ""
out.to_csv("reports/text_health_bad_check.csv", index=False)
print(out.to_string(index=False))
