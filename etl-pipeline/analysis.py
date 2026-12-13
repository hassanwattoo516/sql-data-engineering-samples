import subprocess, io, json, os
import pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
out = subprocess.run(["psql","-h",os.getenv("PGHOST","/tmp"),"-p",os.getenv("PGPORT","5433"),"-U",os.getenv("PGUSER","postgres"),"-d",os.getenv("PGDATABASE","etldemo"),"-X","-q","-c",
 "COPY (select order_date, country, amount, qty, customer_email from orders_clean) TO STDOUT WITH CSV HEADER"],capture_output=True,text=True,check=True).stdout
df = pd.read_csv(io.StringIO(out), parse_dates=["order_date"])
df["month"] = df.order_date.dt.to_period("M").dt.to_timestamp()
m = df.groupby("month").agg(revenue=("amount","sum"), orders=("amount","size"))
c = df.groupby("country").agg(revenue=("amount","sum"), orders=("amount","size"), aov=("amount","mean")).sort_values("revenue", ascending=False)
cust = df.groupby("customer_email").amount.sum().sort_values(ascending=False)
top10_share = cust.head(int(len(cust)*0.1)).sum()/cust.sum()
res = {"orders": int(len(df)), "revenue": round(df.amount.sum(),2), "aov": round(df.amount.mean(),2),
 "best_month": str(m.revenue.idxmax().date())[:7], "best_month_rev": round(m.revenue.max(),2),
 "worst_month": str(m.revenue.idxmin().date())[:7], "worst_month_rev": round(m.revenue.min(),2),
 "customers": int(len(cust)), "top10pct_customers_share": round(top10_share*100,1),
 "by_country": c.round(2).reset_index().to_dict("records")}
print(json.dumps(res, indent=1))
json.dump(res, open("analysis.json","w"), indent=1)
fig, ax = plt.subplots(1,2, figsize=(13,5.2), facecolor="#0b1f3a")
for a in ax:
    a.set_facecolor("#0b1f3a"); a.tick_params(colors="white"); [s.set_color("#456") for s in a.spines.values()]
    a.title.set_color("white"); a.yaxis.label.set_color("white")
ax[0].plot(m.index, m.revenue/1000, color="#37c47a", lw=2.5, marker="o"); ax[0].set_title("Monthly revenue ($K)")
ax[0].set_ylim(0)
ax[1].bar(c.index, c.revenue/1000, color="#4ea1ff"); ax[1].set_title("Revenue by country ($K)")
plt.setp(ax[0].get_xticklabels(), rotation=45); plt.setp(ax[1].get_xticklabels(), rotation=20)
fig.suptitle("Sales Analysis Sample (synthetic data, 191,629 clean orders)", color="white", fontsize=15)
plt.tight_layout(); plt.savefig("sales_report.png", dpi=100, facecolor=fig.get_facecolor())
